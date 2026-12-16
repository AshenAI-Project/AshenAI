"""Lightweight HTTP API hosted alongside the AshenAI Discord bot.

The first release intentionally exposes health/readiness only. Dashboard data
and credential routes remain unavailable until Discord OAuth sessions and
per-user authorization are configured; never expose the bot's SQLite database
or encrypted provider keys through unauthenticated endpoints.
"""
from __future__ import annotations

import logging
import os
from collections.abc import Awaitable, Callable

from aiohttp import web

log = logging.getLogger("ashen.api")
DEFAULT_ALLOWED_ORIGINS = {
    "https://resheeruu.github.io",
}


def _allowed_origins() -> set[str]:
    configured = os.getenv("DASHBOARD_ORIGINS", "")
    return DEFAULT_ALLOWED_ORIGINS | {
        origin.strip().rstrip("/")
        for origin in configured.split(",")
        if origin.strip()
    }


@web.middleware
async def _security_middleware(
    request: web.Request,
    handler: Callable[[web.Request], Awaitable[web.StreamResponse]],
) -> web.StreamResponse:
    origin = request.headers.get("Origin", "").rstrip("/")
    allowed = request.app["allowed_origins"]
    if request.method == "OPTIONS":
        response: web.StreamResponse = web.Response(status=204)
    else:
        try:
            response = await handler(request)
        except web.HTTPException as exc:
            response = exc
        except Exception:
            log.exception("API request failed path=%s", request.path)
            response = web.json_response(
                {"error": "internal_error", "message": "The API request failed."},
                status=500,
            )

    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    if origin and origin in allowed:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Allow-Methods"] = "GET, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
    return response


async def healthz(request: web.Request) -> web.Response:
    bot = request.app["bot"]
    return web.json_response(
        {
            "status": "ok",
            "service": "ashenai-api",
            "bot_ready": bool(bot.is_ready()),
        }
    )


async def readyz(request: web.Request) -> web.Response:
    bot = request.app["bot"]
    if bot.is_closed() or not bot.is_ready():
        return web.json_response(
            {"status": "not_ready", "service": "ashenai-api"},
            status=503,
        )
    return web.json_response(
        {"status": "ready", "service": "ashenai-api", "bot_ready": True}
    )


async def api_info(request: web.Request) -> web.Response:
    return web.json_response(
        {
            "name": "AshenAI API",
            "version": "v1",
            "status": "readiness_only",
            "authentication": "discord_oauth_not_configured",
            "dashboard_data": "disabled_until_authenticated_api_is_implemented",
            "health": "/healthz",
            "readiness": "/readyz",
        }
    )


async def dashboard_unavailable(request: web.Request) -> web.Response:
    return web.json_response(
        {
            "error": "dashboard_api_unavailable",
            "message": (
                "Dashboard account endpoints are disabled until Discord OAuth "
                "sessions and per-user authorization are configured."
            ),
        },
        status=503,
    )


def create_app(bot: object) -> web.Application:
    app = web.Application(
        middlewares=[_security_middleware],
        client_max_size=64 * 1024,
    )
    app["bot"] = bot
    app["allowed_origins"] = _allowed_origins()
    app.add_routes(
        [
            web.get("/healthz", healthz),
            web.get("/readyz", readyz),
            web.get("/api/v1", api_info),
            web.get("/api/v1/me", dashboard_unavailable),
            web.get("/api/v1/dashboard/{tail:.*}", dashboard_unavailable),
            web.options("/{tail:.*}", lambda request: web.Response(status=204)),
        ]
    )
    return app


async def start_api(bot: object) -> web.AppRunner:
    """Start the API on Wispbyte's allocated port (9002 by default)."""
    host = os.getenv("API_HOST", "0.0.0.0")
    raw_port = os.getenv("PORT") or os.getenv("API_PORT") or "9002"
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise RuntimeError("PORT/API_PORT must be a valid TCP port") from exc
    if not 1 <= port <= 65535:
        raise RuntimeError("PORT/API_PORT must be between 1 and 65535")

    runner = web.AppRunner(create_app(bot), access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, host, port)
    try:
        await site.start()
    except Exception:
        await runner.cleanup()
        raise
    log.info("AshenAI backend API listening on %s:%s", host, port)
    return runner
