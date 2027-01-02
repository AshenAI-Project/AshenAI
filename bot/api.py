"""HTTP API hosted alongside the AshenAI Discord bot."""
from __future__ import annotations

import logging
import os
from pathlib import Path
from collections.abc import Awaitable, Callable

import aiohttp
from aiohttp import web

from bot import dashboard_auth, openrouter_oauth, provider_api, server_api, template_api
from core import config, gateway, provider_intelligence, providers
from bot.command_registry import build_command_registry

log = logging.getLogger("ashen.api")
DEFAULT_ALLOWED_ORIGINS: set[str] = set()


def _allowed_origins() -> set[str]:
    configured = os.getenv("DASHBOARD_ORIGINS", "")
    return DEFAULT_ALLOWED_ORIGINS | ({os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")} if os.getenv("PUBLIC_BASE_URL", "").strip() else set()) | {
        origin.strip().rstrip("/")
        for origin in configured.split(",")
        if origin.strip()
    }


@web.middleware
async def _security_middleware(request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]) -> web.StreamResponse:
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
            response = web.json_response({"error": "internal_error", "message": "The API request failed."}, status=500)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    if origin and origin in allowed:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-CSRF-Token"
    return response


async def command_catalog(request: web.Request) -> web.Response:
    """Public metadata for commands currently registered by the live bot."""
    return web.json_response(build_command_registry(request.app["bot"]))


async def provider_catalog(request: web.Request) -> web.Response:
    """Public discovery metadata only; imported models are never billing-approved here."""
    snapshot = provider_intelligence.snapshot()
    snapshot["services"] = providers.intelligence.service_catalog(snapshot)
    return web.json_response(snapshot)


async def _gateway_ready() -> bool:
    """The in-process gateway is ready whenever this Python process is alive."""
    return bool(gateway.health_snapshot().get("ready"))

async def healthz(request: web.Request) -> web.Response:
    """Expose process readiness only; provider telemetry is private diagnostics."""
    bot = request.app["bot"]
    gateway_ready = await _gateway_ready()
    return web.json_response({
        "status": "ok",
        "service": "ashenai-api",
        "bot_ready": bool(bot.is_ready()),
        "gateway_ready": gateway_ready,
    })


async def readyz(request: web.Request) -> web.Response:
    """Expose readiness booleans without provider or credential telemetry."""
    bot = request.app["bot"]
    gateway_ready = await _gateway_ready()
    bot_ready = bool(bot.is_ready()) and not bot.is_closed()
    if not bot_ready or gateway_ready is not True:
        return web.json_response({
            "status": "not_ready",
            "service": "ashenai-api",
            "bot_ready": bot_ready,
            "gateway_ready": gateway_ready,
        }, status=503)
    return web.json_response({
        "status": "ready",
        "service": "ashenai-api",
        "bot_ready": True,
        "gateway_ready": True,
    })


async def api_info(request: web.Request) -> web.Response:
    return web.json_response({
        "name": "AshenAI API",
        "version": "v1",
        "status": "dashboard_api_v1",
        "templates": "curated_marketplace_and_personal_crud_v1",
        "authentication": "discord_oauth_pkce",
        "dashboard_data": "discord_servers_personal_byok_playground_templates_server_settings",
        "health": "/healthz",
        "readiness": "/readyz",
        "login": "/auth/discord",
    })


def _prepare_site(site_dir: Path) -> None:
    """Rebase canonical links from Cloudflare Pages to the active Wispbyte origin."""
    public_base = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if not public_base.startswith("https://"):
        return
    old_origin = "https://ashenai-website.pages.dev"
    for path in site_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".html", ".js", ".css", ".svg", ".xml", ".json"}:
            continue
        try:
            original = path.read_text("utf-8")
        except (OSError, UnicodeError):
            continue
        updated = original.replace(old_origin, public_base)
        if updated != original:
            path.write_text(updated, encoding="utf-8")


def create_app(bot: object) -> web.Application:
    app = web.Application(middlewares=[_security_middleware], client_max_size=128 * 1024)
    app["bot"] = bot
    app["allowed_origins"] = _allowed_origins()
    app.add_routes([
        web.get("/healthz", healthz),
        web.get("/readyz", readyz),
        web.get("/api/v1", api_info),
        web.get("/api/v1/provider-catalog", provider_catalog),
        web.get("/api/v1/commands", command_catalog),
        web.get("/auth/discord", dashboard_auth.oauth_start),
        web.get("/auth/discord/callback", dashboard_auth.oauth_callback),
        web.get("/oauth/start", openrouter_oauth.start),
        web.get("/oauth/callback", openrouter_oauth.callback),
        web.get("/oauth/webhook", openrouter_oauth.webhook),
        web.route("*", "/oauth/key", openrouter_oauth.key),
        web.get("/api/v1/me", dashboard_auth.me),
        web.get("/api/v1/dashboard/overview", dashboard_auth.dashboard_overview),
        web.get("/api/v1/dashboard/keys", dashboard_auth.dashboard_keys),
        web.get("/api/v1/dashboard/models", provider_api.get_model_catalog),
        web.get("/api/v1/dashboard/media-providers", provider_api.get_media_provider_settings),
        web.post("/api/v1/dashboard/media-providers/{service}/test", provider_api.test_media_provider_setup),
        web.put("/api/v1/dashboard/media-providers/{service}", provider_api.save_media_provider_setup),
        web.delete("/api/v1/dashboard/media-providers/{service}", provider_api.delete_media_provider_setup),
        web.get("/api/v1/dashboard/provider-health", provider_api.get_provider_health),
        web.get("/api/v1/dashboard/provider-attempt-history", provider_api.get_provider_attempt_history),
        web.get("/api/v1/dashboard/provider-quota-status", provider_api.get_provider_quota_status),
        web.get("/api/v1/dashboard/provider-usage", provider_api.get_provider_usage_analytics),
        web.get("/api/v1/dashboard/usage-limits", provider_api.get_usage_limits),
        web.put("/api/v1/dashboard/usage-limits", provider_api.save_usage_limits),
        web.get("/api/v1/dashboard/backup-key-settings", provider_api.get_backup_key_settings),
        web.put("/api/v1/dashboard/backup-key-settings", provider_api.save_backup_key_settings),
        web.post("/api/v1/dashboard/provider-fallback-recommendations", provider_api.recommend_provider_fallback),
        web.get("/api/v1/dashboard/model-preferences", provider_api.get_model_preferences),
        web.put("/api/v1/dashboard/model-preferences", provider_api.save_model_preferences),
        web.post("/api/v1/dashboard/openrouter/oauth/start", dashboard_auth.dashboard_openrouter_oauth_start),
        web.post("/api/v1/dashboard/keys", provider_api.save_key),
        web.post("/api/v1/dashboard/providers/models", provider_api.discover_models),
        web.delete("/api/v1/dashboard/keys/{provider}", provider_api.delete_key),
        web.delete("/api/v1/dashboard/keys/{provider}/{credential_id}", provider_api.delete_credential),
        web.put("/api/v1/dashboard/keys/{provider}/{credential_id}", provider_api.configure_credential),
        web.post("/api/v1/dashboard/keys/{provider}/{credential_id}/test", provider_api.test_saved_credential),
        web.post("/api/v1/dashboard/playground", provider_api.playground),
        web.post("/api/v1/dashboard/templates/suggest", provider_api.suggest_template),
        web.get("/api/v1/dashboard/settings", dashboard_auth.dashboard_settings),
        web.get("/api/v1/servers", dashboard_auth.dashboard_guilds),
        web.get("/api/v1/servers/{guild_id}/settings", server_api.get_settings),
        web.put("/api/v1/servers/{guild_id}/settings", server_api.update_settings),
        web.get("/api/v1/servers/{guild_id}/templates/installations", server_api.list_template_installations),
        web.post("/api/v1/servers/{guild_id}/templates/{template_id}/preview-ai", server_api.preview_template_ai),
        web.post("/api/v1/servers/{guild_id}/templates/{template_id}/apply-ai", server_api.apply_template_ai),
        web.post("/api/v1/servers/{guild_id}/templates/rollback/{installation_id}", server_api.rollback_template_ai),
        web.get("/api/v1/templates", template_api.list_templates),
        web.get("/api/v1/templates/notifications", template_api.list_template_notifications),
        web.post("/api/v1/templates/notifications/{notification_id}/read", template_api.mark_template_notification_read),
        web.get("/api/v1/templates/{template_id}/reviews", template_api.list_template_reviews),
        web.post("/api/v1/templates/{template_id}/reviews", template_api.save_template_review),
        web.post("/api/v1/templates/{template_id}/favorite", template_api.favorite_template),
        web.delete("/api/v1/templates/{template_id}/favorite", template_api.unfavorite_template),
        web.post("/api/v1/templates/{template_id}/report", template_api.report_template),
        web.get("/api/v1/owner/templates/reports", template_api.list_template_reports),
        web.post("/api/v1/owner/templates/reports/{report_id}/review", template_api.review_template_report),
        web.post("/api/v1/templates", template_api.create_template),
        web.post("/api/v1/templates/import-discord", template_api.import_discord_template),
        web.post("/api/v1/templates/{template_id}/submit", template_api.submit_template),
        web.get("/api/v1/templates/{template_id}/versions", template_api.list_template_versions),
        web.post("/api/v1/templates/{template_id}/versions/{version}/restore", template_api.restore_template_version),
        web.get("/api/v1/owner/templates/submissions", template_api.list_template_submissions),
        web.post("/api/v1/owner/templates/{template_id}/review", template_api.review_template_submission),
        web.get("/api/v1/templates/{template_id}", template_api.get_template),
        web.put("/api/v1/templates/{template_id}", template_api.update_template),
        web.delete("/api/v1/templates/{template_id}", template_api.delete_template),
        web.post("/api/v1/logout", dashboard_auth.logout),
        web.options("/{tail:.*}", lambda request: web.Response(status=204)),
    ])
    site_dir = Path(os.getenv("ASHENAI_SITE_DIR", str(Path(__file__).resolve().parent.parent / "website")))
    if site_dir.is_dir():
        _prepare_site(site_dir)
        index_file = site_dir / "index.html"

        async def homepage(request: web.Request) -> web.FileResponse:
            if not index_file.is_file():
                raise web.HTTPNotFound(text="AshenAI homepage is unavailable.")
            return web.FileResponse(index_file)

        async def dashboard_homepage(request: web.Request) -> web.FileResponse:
            dashboard_index = site_dir / "dashboard" / "index.html"
            if not dashboard_index.is_file():
                raise web.HTTPNotFound(text="AshenAI dashboard is unavailable.")
            return web.FileResponse(dashboard_index)

        async def dashboard_redirect(request: web.Request) -> web.HTTPPermanentRedirect:
            raise web.HTTPPermanentRedirect("/dashboard/")

        async def guides_homepage(request: web.Request) -> web.FileResponse:
            guides_index = site_dir / "guides" / "index.html"
            if not guides_index.is_file():
                raise web.HTTPNotFound(text="AshenAI provider guides are unavailable.")
            return web.FileResponse(guides_index)

        # Explicitly serve directory entry points. aiohttp's static handler
        # intentionally returns 403 for directories when show_index=False;
        # never expose a directory listing.
        app.router.add_get("/", homepage)
        app.router.add_get("/dashboard", dashboard_redirect)
        app.router.add_get("/dashboard/", dashboard_homepage)
        app.router.add_get("/guides/", guides_homepage)
        app.router.add_static("/", str(site_dir), show_index=False, append_version=False)
        log.info("AshenAI website mounted from %s", site_dir)
    else:
        log.warning("AshenAI static website directory is missing: %s", site_dir)
    return app


async def start_api(bot: object) -> web.AppRunner:
    """Start the API on Wispbyte's allocated port (9002 by default)."""
    single_host_mode = os.getenv("SINGLE_HOST_MODE", "").strip().lower() in {"1", "true", "yes"}
    configured_host = "0.0.0.0" if single_host_mode else os.getenv("API_HOST", "127.0.0.1")
    relay_enabled = (not single_host_mode) and bool(os.getenv("DASHBOARD_RELAY_SECRET") or os.getenv("TUNNEL_UPDATE_SECRET"))
    if relay_enabled and configured_host not in {"127.0.0.1", "localhost", "::1"}:
        log.warning("dashboard API bind forced to loopback because the authenticated relay is enabled")
    host = "127.0.0.1" if relay_enabled else configured_host
    raw_port = (os.getenv("API_PORT") or os.getenv("PORT") or "9002") if single_host_mode else (os.getenv("PORT") or os.getenv("API_PORT") or "9002")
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
