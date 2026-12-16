"""Keep a Cloudflare Quick Tunnel connected to the Wispbyte dashboard API.

The public workers.dev gateway is stable; only its HTTPS trycloudflare origin
changes when this process restarts. The deployed Worker accepts authenticated
origin updates and stores the current origin in its KV namespace.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import platform
import re
import shutil
import tempfile
import urllib.request
from pathlib import Path

import aiohttp

log = logging.getLogger("ashen.dashboard_tunnel")

WORKER_URL = "https://ashenai-dashboard-api-proxy.master-russel159.workers.dev"
DASHBOARD_ORIGIN = "https://ashenai-website.pages.dev"
TUNNEL_URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com", re.IGNORECASE)
RELEASE_API = "https://api.github.com/repos/cloudflare/cloudflared/releases/latest"


def _api_port() -> int:
    """Use the same port precedence as bot.api.start_api."""
    raw = os.getenv("PORT") or os.getenv("API_PORT") or "9002"
    try:
        port = int(raw)
    except ValueError as exc:
        raise RuntimeError("PORT/API_PORT must be a valid TCP port") from exc
    if not 1 <= port <= 65535:
        raise RuntimeError("PORT/API_PORT must be between 1 and 65535")
    return port


def _download_cloudflared() -> str:
    """Download the official latest cloudflared binary and verify GitHub's SHA-256 digest."""
    installed = shutil.which("cloudflared")
    if installed:
        return installed

    machine = platform.machine().lower()
    asset_name = {
        "x86_64": "cloudflared-linux-amd64",
        "amd64": "cloudflared-linux-amd64",
        "aarch64": "cloudflared-linux-arm64",
        "arm64": "cloudflared-linux-arm64",
    }.get(machine)
    if not asset_name:
        raise RuntimeError(f"Unsupported cloudflared architecture: {machine}")

    request = urllib.request.Request(
        RELEASE_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "AshenAI-Dashboard-Tunnel",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        release = json.loads(response.read().decode("utf-8"))

    asset = next((item for item in release.get("assets", []) if item.get("name") == asset_name), None)
    if not asset or not asset.get("browser_download_url"):
        raise RuntimeError(f"Official cloudflared release asset not found: {asset_name}")
    digest = str(asset.get("digest") or "")
    if not digest.startswith("sha256:"):
        raise RuntimeError("GitHub release did not provide a SHA-256 asset digest")

    target_dir = Path(".local") / "bin"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "cloudflared"
    with tempfile.NamedTemporaryFile(dir=target_dir, prefix="cloudflared-", delete=False) as tmp:
        temp_path = Path(tmp.name)
        download_request = urllib.request.Request(
            asset["browser_download_url"],
            headers={"User-Agent": "AshenAI-Dashboard-Tunnel"},
        )
        with urllib.request.urlopen(download_request, timeout=90) as response:
            shutil.copyfileobj(response, tmp)

    actual = hashlib.sha256(temp_path.read_bytes()).hexdigest()
    expected = digest.split(":", 1)[1].lower()
    if actual != expected:
        temp_path.unlink(missing_ok=True)
        raise RuntimeError("cloudflared download failed SHA-256 verification")
    temp_path.replace(target)
    target.chmod(0o755)
    return str(target.resolve())


class DashboardTunnel:
    """Manage one quick-tunnel process and keep the stable Worker origin fresh."""

    def __init__(self, session: aiohttp.ClientSession):
        self.session = session
        self.secret = os.getenv("TUNNEL_UPDATE_SECRET", "").strip()
        self.process: asyncio.subprocess.Process | None = None
        self.task: asyncio.Task | None = None

    async def start(self) -> None:
        if not self.secret:
            log.warning("dashboard tunnel disabled: TUNNEL_UPDATE_SECRET is not configured")
            return
        # The API stays behind the stable Worker URL, but Discord must return
        # through the Pages hostname so the browser keeps the same site origin
        # and the Pages Function can proxy the callback to this backend.
        os.environ["DASHBOARD_API_BASE_URL"] = WORKER_URL
        os.environ["DISCORD_OAUTH_REDIRECT_URI"] = DASHBOARD_ORIGIN + "/auth/discord/callback"
        os.environ["DASHBOARD_WEB_ORIGIN"] = DASHBOARD_ORIGIN
        os.environ["DASHBOARD_ORIGINS"] = DASHBOARD_ORIGIN
        self.task = asyncio.create_task(self._run(), name="ashen-dashboard-tunnel")

    async def _wait_for_worker(self) -> bool:
        """Verify the public gateway after publishing; avoid relying on container DNS for trycloudflare."""
        health_url = WORKER_URL + "/healthz"
        for attempt in range(1, 25):
            try:
                async with self.session.get(
                    health_url,
                    timeout=aiohttp.ClientTimeout(total=8),
                    allow_redirects=False,
                ) as response:
                    if response.status == 200:
                        payload = await response.json(content_type=None)
                        if isinstance(payload, dict) and payload.get("service") == "ashenai-api" and payload.get("status") == "ok":
                            log.info("dashboard Worker health check passed attempt=%s", attempt)
                            return True
                    log.warning("dashboard Worker health check pending status=%s attempt=%s", response.status, attempt)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as exc:
                log.warning(
                    "dashboard Worker health check error attempt=%s type=%s detail=%s",
                    attempt, type(exc).__name__, str(exc)[:160],
                )
            await asyncio.sleep(5)
        return False

    async def _publish_origin(self, origin: str) -> bool:
        try:
            async with self.session.post(
                WORKER_URL + "/_internal/tunnel-origin",
                headers={"Authorization": f"Bearer {self.secret}"},
                json={"origin": origin},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as response:
                if response.status != 200:
                    log.warning("dashboard tunnel origin update rejected status=%s", response.status)
                    return False
                payload = await response.json(content_type=None)
                if not isinstance(payload, dict) or payload.get("ok") is not True:
                    log.warning("dashboard tunnel origin update returned an unexpected response")
                    return False
                return True
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            log.warning("dashboard tunnel origin update failed; will retry")
            return False

    async def _run(self) -> None:
        try:
            binary = await asyncio.to_thread(_download_cloudflared)
            api_port = _api_port()
        except Exception as exc:
            log.error("dashboard tunnel unavailable: setup failed (%s: %s)", type(exc).__name__, str(exc)[:180])
            return

        upstream = f"http://127.0.0.1:{api_port}"
        log.info("dashboard tunnel targeting local API upstream=%s", upstream)
        retry_delay = 30

        while True:
            rate_limited = False
            try:
                self.process = await asyncio.create_subprocess_exec(
                    binary,
                    "tunnel",
                    "--no-autoupdate",
                    "--protocol",
                    "http2",
                    "--url",
                    upstream,
                    "--loglevel",
                    "info",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.STDOUT,
                )
                log.info("Cloudflare Quick Tunnel process started")
                published = False
                assert self.process.stdout is not None
                while line := await self.process.stdout.readline():
                    message = line.decode("utf-8", errors="replace").strip()
                    match = TUNNEL_URL_RE.search(message)
                    if match and not published:
                        origin = match.group(0).lower()
                        log.info("Cloudflare Quick Tunnel URL discovered; publishing origin before public health verification")
                        published = await self._publish_origin(origin)
                        if published:
                            log.info("dashboard tunnel origin published to Worker")
                            if await self._wait_for_worker():
                                log.info("dashboard HTTPS tunnel connected and public Worker health verified")
                            else:
                                log.error("dashboard origin is published but Worker health did not pass; keeping tunnel alive for diagnosis")
                        else:
                            log.warning("dashboard tunnel origin update is pending; keeping tunnel alive")
                    lowered = message.lower()
                    if "429" in lowered or "too many requests" in lowered or "rate limit" in lowered:
                        rate_limited = True
                    if "error" in lowered or "failed" in lowered:
                        log.warning("cloudflared: %s", message[:240])
                code = await self.process.wait()
                if rate_limited:
                    retry_delay = 900
                elif code == 0:
                    retry_delay = 30
                else:
                    retry_delay = min(max(retry_delay * 2, 60), 900)
                log.warning(
                    "Cloudflare Quick Tunnel exited code=%s; retrying in %s seconds",
                    code, retry_delay,
                )
                await asyncio.sleep(retry_delay)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.warning(
                    "dashboard tunnel process failed type=%s; retrying in %s seconds",
                    type(exc).__name__, retry_delay,
                )
                await asyncio.sleep(retry_delay)
                retry_delay = min(max(retry_delay * 2, 60), 900)
            finally:
                self.process = None

    async def close(self) -> None:
        process = self.process
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            self.task = None
        if process and process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), timeout=5)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
        self.process = None
