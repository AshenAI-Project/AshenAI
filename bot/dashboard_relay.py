"""Persistent Cloudflare WebSocket relay for the AshenAI dashboard API.

The bot opens an authenticated outbound connection; no inbound Wispbyte port,
custom domain, or Quick Tunnel is required.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
from typing import Any

import aiohttp

log = logging.getLogger("ashen.dashboard_relay")

WORKER_URL = "https://ashenai-dashboard-api-proxy.master-russel159.workers.dev"
DASHBOARD_ORIGIN = "https://ashenai-website.pages.dev"
HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailer", "transfer-encoding", "upgrade", "host", "content-length",
}


def _api_port() -> int:
    raw = os.getenv("PORT") or os.getenv("API_PORT") or "9002"
    try:
        port = int(raw)
    except ValueError as exc:
        raise RuntimeError("PORT/API_PORT must be a valid TCP port") from exc
    if not 1 <= port <= 65535:
        raise RuntimeError("PORT/API_PORT must be between 1 and 65535")
    return port


class DashboardRelay:
    """Reconnect an authenticated bot-side WebSocket and proxy API requests."""

    def __init__(self, session: aiohttp.ClientSession):
        self.session = session
        self.secret = (os.getenv("DASHBOARD_RELAY_SECRET") or os.getenv("TUNNEL_UPDATE_SECRET", "")).strip()
        self.task: asyncio.Task | None = None
        self._request_tasks: set[asyncio.Task] = set()
        self._stopping = False

    async def start(self) -> None:
        if not self.secret:
            log.warning("dashboard relay disabled: TUNNEL_UPDATE_SECRET is not configured")
            return
        os.environ["DASHBOARD_API_BASE_URL"] = WORKER_URL
        os.environ["DISCORD_OAUTH_REDIRECT_URI"] = DASHBOARD_ORIGIN + "/auth/discord/callback"
        os.environ["DASHBOARD_WEB_ORIGIN"] = DASHBOARD_ORIGIN
        os.environ["DASHBOARD_ORIGINS"] = DASHBOARD_ORIGIN
        self.task = asyncio.create_task(self._run(), name="ashen-dashboard-relay")

    async def _run(self) -> None:
        delay = 3
        url = WORKER_URL.replace("https://", "wss://", 1) + "/_internal/agent"
        while not self._stopping:
            try:
                log.info("connecting authenticated dashboard relay")
                async with self.session.ws_connect(
                    url,
                    headers={"Authorization": f"Bearer {self.secret}"},
                    heartbeat=25,
                    receive_timeout=70,
                    timeout=aiohttp.ClientTimeout(total=20),
                    max_msg_size=1024 * 1024,
                ) as ws:
                    delay = 3
                    log.info("dashboard relay connected")
                    async for message in ws:
                        if message.type == aiohttp.WSMsgType.TEXT:
                            try:
                                payload = json.loads(message.data)
                            except (TypeError, ValueError):
                                log.warning("dashboard relay received invalid message")
                                continue
                            if payload.get("type") != "request" or not isinstance(payload.get("id"), str):
                                continue
                            task = asyncio.create_task(self._handle_request(ws, payload))
                            self._request_tasks.add(task)
                            task.add_done_callback(self._request_tasks.discard)
                        elif message.type in (aiohttp.WSMsgType.ERROR, aiohttp.WSMsgType.CLOSED):
                            break
            except asyncio.CancelledError:
                raise
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as exc:
                log.warning("dashboard relay disconnected (%s)", type(exc).__name__)
            if not self._stopping:
                log.info("dashboard relay reconnecting in %ss", delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60)

    async def _handle_request(self, ws: aiohttp.ClientWebSocketResponse, payload: dict[str, Any]) -> None:
        request_id = payload["id"]
        try:
            method = str(payload.get("method", "GET")).upper()
            path = str(payload.get("path", "/"))
            if not path.startswith("/") or path.startswith("//") or "\x00" in path:
                raise ValueError("invalid request path")
            raw_headers = payload.get("headers", [])
            headers = {
                str(key): str(value)
                for key, value in raw_headers
                if isinstance(key, str) and isinstance(value, str)
                and key.lower() not in HOP_BY_HOP
            }
            encoded_body = payload.get("body", "")
            body = base64.b64decode(encoded_body, validate=True) if encoded_body else b""
            if len(body) > 128 * 1024:
                raise ValueError("request body too large")

            async with self.session.request(
                method,
                f"http://127.0.0.1:{_api_port()}{path}",
                headers=headers,
                data=body if method not in {"GET", "HEAD"} else None,
                allow_redirects=False,
                auto_decompress=False,
                timeout=aiohttp.ClientTimeout(total=28, connect=5, sock_read=25),
            ) as response:
                response_body = await response.read()
                response_headers = [
                    [key.decode("latin-1"), value.decode("latin-1")]
                    for key, value in response.raw_headers
                    if key.decode("latin-1").lower() not in HOP_BY_HOP
                ]
                result = {
                    "type": "response",
                    "id": request_id,
                    "status": response.status,
                    "headers": response_headers,
                    "body": base64.b64encode(response_body).decode("ascii"),
                }
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("dashboard relay request failed id=%s type=%s", request_id, type(exc).__name__)
            result = {
                "type": "response",
                "id": request_id,
                "status": 502,
                "headers": [["content-type", "application/json"], ["cache-control", "no-store"]],
                "body": base64.b64encode(b'{"error":"upstream_request_failed"}').decode("ascii"),
            }
        try:
            await ws.send_str(json.dumps(result, separators=(",", ":")))
        except (aiohttp.ClientError, RuntimeError):
            log.debug("dashboard relay response could not be sent; socket is closing")

    async def close(self) -> None:
        self._stopping = True
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            self.task = None
        tasks = list(self._request_tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._request_tasks.clear()
