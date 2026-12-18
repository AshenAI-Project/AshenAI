"""Discord OAuth and opaque dashboard sessions for AshenAI.

Requires HTTPS at the public edge. Session tokens are opaque, stored hashed in
SQLite, and never exposed to browser JavaScript.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import os
import secrets
import time
from urllib.parse import urlencode, urlsplit

import aiohttp
from aiohttp import web

from core import config, db, vault

log = logging.getLogger("ashen.dashboard_auth")
COOKIE_NAME = "__Host-ashen_session"
STATE_COOKIE = "__Host-ashen_oauth_state"
SESSION_TTL = 60 * 60 * 24 * 7
STATE_TTL = 600
DISCORD_AUTHORIZE = "https://discord.com/oauth2/authorize"
DISCORD_TOKEN = "https://discord.com/api/oauth2/token"
DISCORD_ME = "https://discord.com/api/users/@me"
# Discord may rotate refresh tokens. Serialize refreshes and re-read the session
# after acquiring the lock so concurrent requests reuse the newly rotated token.
_OAUTH_REFRESH_LOCK = asyncio.Lock()


def _public_base() -> str:
    return (os.getenv("DASHBOARD_API_BASE_URL") or os.getenv("PUBLIC_BASE_URL", "")).strip().rstrip("/")


def _redirect_uri() -> str:
    explicit = os.getenv("DISCORD_OAUTH_REDIRECT_URI", "").strip()
    return explicit or f"{_public_base()}/auth/discord/callback"


def _require_config() -> None:
    if not config.DISCORD_CLIENT_ID or not config.DISCORD_CLIENT_SECRET:
        raise web.HTTPServiceUnavailable(text="Discord OAuth is not configured.")
    base, callback = _public_base(), _redirect_uri()
    if not base.startswith("https://") or not callback.startswith("https://"):
        raise web.HTTPServiceUnavailable(
            text="Dashboard OAuth requires a configured HTTPS API URL and callback."
        )


def _cookie_kwargs(max_age: int) -> dict:
    return {
        "httponly": True,
        "secure": True,
        "samesite": "None",
        "path": "/",
        "max_age": max_age,
    }


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


async def oauth_start(request: web.Request) -> web.Response:
    _require_config()
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    now = int(time.time())
    # Bound storage growth from abandoned login attempts and expired sessions.
    await db.execute("DELETE FROM dashboard_oauth_states WHERE expires_at < ?", (now,))
    await db.execute("DELETE FROM dashboard_sessions WHERE expires_at < ?", (now,))
    await db.execute(
        "INSERT INTO dashboard_oauth_states(state_hash, verifier, expires_at) VALUES(?,?,?)",
        (_digest(state), verifier, now + STATE_TTL),
    )
    params = {
        "client_id": config.DISCORD_CLIENT_ID,
        "redirect_uri": _redirect_uri(),
        "response_type": "code",
        "scope": "identify guilds",
        "state": state,
        "code_challenge": _b64url(hashlib.sha256(verifier.encode()).digest()),
        "code_challenge_method": "S256",
    }
    response = web.HTTPFound(f"{DISCORD_AUTHORIZE}?{urlencode(params)}")
    response.set_cookie(STATE_COOKIE, state, **_cookie_kwargs(STATE_TTL))
    return response


def _b64url(raw: bytes) -> str:
    import base64
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


async def oauth_callback(request: web.Request) -> web.Response:
    _require_config()
    state = request.query.get("state", "")
    code = request.query.get("code", "")
    cookie_state = request.cookies.get(STATE_COOKIE, "")
    if not state or not code or not cookie_state or not hmac.compare_digest(state, cookie_state):
        raise web.HTTPBadRequest(text="Invalid OAuth state.")
    row = await db.fetchone(
        "SELECT verifier, expires_at FROM dashboard_oauth_states WHERE state_hash=?",
        (_digest(state),),
    )
    await db.execute("DELETE FROM dashboard_oauth_states WHERE state_hash=?", (_digest(state),))
    if not row or int(row["expires_at"]) < int(time.time()):
        raise web.HTTPBadRequest(text="OAuth state expired. Please try again.")
    timeout = aiohttp.ClientTimeout(total=15)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post(
            DISCORD_TOKEN,
            data={
                "client_id": config.DISCORD_CLIENT_ID,
                "client_secret": config.DISCORD_CLIENT_SECRET,
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": _redirect_uri(),
                "code_verifier": row["verifier"],
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        ) as token_response:
            if token_response.status != 200:
                log.warning("Discord OAuth token exchange rejected status=%s", token_response.status)
                raise web.HTTPBadGateway(text="Discord authorization could not be completed.")
            token_data = await token_response.json()
        access_token = token_data.get("access_token")
        if not access_token:
            raise web.HTTPBadGateway(text="Discord did not return an access token.")
        async with session.get(
            DISCORD_ME, headers={"Authorization": f"Bearer {access_token}"}
        ) as profile_response:
            if profile_response.status != 200:
                raise web.HTTPBadGateway(text="Could not retrieve your Discord account.")
            profile = await profile_response.json()

    user_id = str(profile.get("id", ""))
    if not user_id.isdigit():
        raise web.HTTPBadGateway(text="Discord returned an invalid account.")
    now = int(time.time())
    try:
        numeric_user_id = int(user_id)
        if numeric_user_id <= 0 or numeric_user_id > 9_223_372_036_854_775_807:
            raise ValueError
    except ValueError:
        raise web.HTTPBadGateway(text="Discord returned an unsupported account identifier.")
    await db.execute(
        "INSERT OR IGNORE INTO users(user_id, created_at) VALUES(?,?)",
        (numeric_user_id, now),
    )
    raw_session = secrets.token_urlsafe(48)
    oauth_ciphertext, oauth_nonce = vault.encrypt(access_token, numeric_user_id, "discord_oauth")
    refresh_token = token_data.get("refresh_token")
    refresh_ciphertext, refresh_nonce = (vault.encrypt(refresh_token, numeric_user_id, "discord_oauth_refresh") if isinstance(refresh_token, str) and refresh_token else (None, None))
    oauth_expires_at = now + max(60, int(token_data.get("expires_in", 3600)))
    await db.execute(
        """INSERT INTO dashboard_sessions(token_hash, discord_user_id, csrf_token, username, global_name, avatar_hash,
                  oauth_access_ciphertext, oauth_access_nonce, oauth_refresh_ciphertext, oauth_refresh_nonce, oauth_expires_at, created_at, expires_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            _digest(raw_session), user_id, secrets.token_urlsafe(32),
            str(profile.get("username", ""))[:80],
            str(profile.get("global_name") or "")[:80],
            str(profile.get("avatar") or "")[:128] or None,
            oauth_ciphertext, oauth_nonce, refresh_ciphertext, refresh_nonce, oauth_expires_at, now, now + SESSION_TTL,
        ),
    )
    dashboard_origin = os.getenv("DASHBOARD_WEB_ORIGIN") or os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if not dashboard_origin.startswith("https://"):
        raise web.HTTPServiceUnavailable(text="Dashboard web origin must use HTTPS.")
    response = web.HTTPFound(f"{dashboard_origin}/dashboard/")
    response.set_cookie(COOKIE_NAME, raw_session, **_cookie_kwargs(SESSION_TTL))
    response.del_cookie(STATE_COOKIE, path="/")
    return response


async def current_session(request: web.Request):
    raw = request.cookies.get(COOKIE_NAME, "")
    if not raw:
        return None
    row = await db.fetchone(
        """SELECT token_hash, discord_user_id, csrf_token, username, global_name, avatar_hash, oauth_access_ciphertext, oauth_access_nonce, oauth_refresh_ciphertext, oauth_refresh_nonce, oauth_expires_at, expires_at FROM dashboard_sessions
           WHERE token_hash=?""",
        (_digest(raw),),
    )
    if not row or int(row["expires_at"]) < int(time.time()):
        if row:
            await db.execute("DELETE FROM dashboard_sessions WHERE token_hash=?", (_digest(raw),))
        return None
    return row


async def me(request: web.Request) -> web.Response:
    session = await current_session(request)
    if not session:
        raise web.HTTPUnauthorized(text="Login required.")
    # Only public profile data is returned; no OAuth tokens or provider keys.
    return web.json_response({
        "authenticated": True,
        "user": {
            "id": str(session["discord_user_id"]),
            "username": str(session["username"]),
            "globalName": str(session["global_name"]),
            "avatarUrl": (
                "https://cdn.discordapp.com/avatars/"
                + str(session["discord_user_id"]) + "/"
                + str(session["avatar_hash"]) + ".png?size=128"
                if session["avatar_hash"] else None
            ),
        },
        "csrfToken": session["csrf_token"],
    })


async def logout(request: web.Request) -> web.Response:
    session = await current_session(request)
    if not session:
        response = web.json_response({"ok": True})
    else:
        supplied = request.headers.get("X-CSRF-Token", "")
        if not supplied or not hmac.compare_digest(supplied, session["csrf_token"]):
            raise web.HTTPForbidden(text="CSRF validation failed.")
        raw = request.cookies.get(COOKIE_NAME, "")
        await db.execute("DELETE FROM dashboard_sessions WHERE token_hash=?", (_digest(raw),))
        response = web.json_response({"ok": True})
    response.del_cookie(COOKIE_NAME, path="/")
    return response


async def dashboard_overview(request: web.Request) -> web.Response:
    session = await current_session(request)
    if not session:
        raise web.HTTPUnauthorized(text="Login required.")
    user_id = int(session["discord_user_id"])
    now = int(time.time())
    today_start = now - (now % 86400)
    seven_days = now - 7 * 86400
    settings = await db.fetchone(
        "SELECT provider, model, personality, retention_days, monthly_token_budget FROM users WHERE user_id=?",
        (user_id,),
    )
    today = await db.fetchone(
        """SELECT COUNT(*) AS requests,
                  COALESCE(SUM(COALESCE(input_tokens,0)+COALESCE(output_tokens,0)),0) AS tokens,
                  SUM(CASE WHEN status='success' THEN 1 ELSE 0 END) AS successes
           FROM usage WHERE user_id=? AND created_at>=?""",
        (user_id, today_start),
    )
    week = await db.fetchone(
        """SELECT COUNT(*) AS requests,
                  SUM(CASE WHEN status='success' THEN 1 ELSE 0 END) AS successes
           FROM usage WHERE user_id=? AND created_at>=?""",
        (user_id, seven_days),
    )
    keys = await db.fetchall(
        """SELECT provider, created_at, last_used, last_error FROM user_keys WHERE user_id=?
             AND NOT EXISTS (
                 SELECT 1 FROM provider_credentials p
                 WHERE p.user_id=user_keys.user_id AND p.provider=user_keys.provider
                   AND p.ciphertext=user_keys.ciphertext
             )
           UNION ALL
           SELECT provider, created_at, last_used, last_error FROM provider_credentials
           WHERE user_id=? AND enabled=1
           ORDER BY provider, created_at DESC""",
        (user_id, user_id),
    )
    total_week = int(week["requests"] or 0) if week else 0
    successful_week = int(week["successes"] or 0) if week else 0
    return web.json_response({
        "account": {
            "id": str(user_id),
            "username": str(session["username"]),
            "globalName": str(session["global_name"]),
        },
        "configuration": {
            "provider": settings["provider"] if settings else None,
            "model": settings["model"] if settings else None,
            "personality": settings["personality"] if settings else "friendly",
            "retentionDays": settings["retention_days"] if settings else 30,
            "monthlyTokenBudget": settings["monthly_token_budget"] if settings else None,
        },
        "usage": {
            "todayRequests": int(today["requests"] or 0) if today else 0,
            "todayTokens": int(today["tokens"] or 0) if today else 0,
            "sevenDayRequests": total_week,
            "sevenDaySuccessRate": round(successful_week / total_week * 100, 1) if total_week else None,
            "dailyRequestLimit": config.DAILY_REQUEST_CAP,
            "dailyTokenLimit": config.DAILY_TOKEN_CAP,
        },
        "keys": [
            {
                "provider": str(row["provider"]),
                "createdAt": int(row["created_at"] or 0),
                "lastUsed": int(row["last_used"] or 0) if row["last_used"] else None,
                "status": "error" if row["last_error"] else "saved",
            }
            for row in keys
        ],
    })


async def dashboard_keys(request: web.Request) -> web.Response:
    session = await current_session(request)
    if not session:
        raise web.HTTPUnauthorized(text="Login required.")
    user_id = int(session["discord_user_id"])
    rows = await db.fetchall(
        """SELECT provider, 'legacy' AS credential_id, created_at, last_used, last_error,
                  0 AS priority, 1 AS enabled
           FROM user_keys WHERE user_id=?
             AND NOT EXISTS (
                 SELECT 1 FROM provider_credentials p
                 WHERE p.user_id=user_keys.user_id AND p.provider=user_keys.provider
                   AND p.ciphertext=user_keys.ciphertext
             )
           UNION ALL
           SELECT provider, credential_id, created_at, last_used, last_error, priority, enabled
           FROM provider_credentials WHERE user_id=?
           ORDER BY provider, priority DESC, created_at DESC""",
        (user_id, user_id),
    )
    keys = [
        {
            "provider": str(row["provider"]),
            "credentialId": str(row["credential_id"]),
            "createdAt": int(row["created_at"] or 0),
            "lastUsed": int(row["last_used"] or 0) if row["last_used"] else None,
            "status": "error" if row["last_error"] else "saved",
            "lastError": bool(row["last_error"]),
            "priority": int(row["priority"] or 0),
            "enabled": bool(row["enabled"]),
            "authMethod": "api_key",
        }
        for row in rows
    ]

    # OpenRouter OAuth credentials are stored in the same encrypted SQLite database.
    oauth_status = "connected" if any(item["provider"] == "openrouter" for item in keys) else "not_connected"

    if oauth_status == "connected" and not any(item["provider"] == "openrouter" for item in keys):
        keys.append({
            "provider": "openrouter",
            "createdAt": 0,
            "lastUsed": None,
            "status": "saved",
            "authMethod": "oauth",
        })

    return web.json_response({
        "keys": keys,
        "oauth": {"provider": "openrouter", "status": oauth_status},
    })


def _openrouter_oauth_gateway_url() -> str:
    """Resolve only the same-host loopback gateway used by the active deployment."""
    configured = (
        os.getenv("OPENROUTER_OAUTH_GATEWAY_URL", "").strip()
        or str(getattr(config, "OPENROUTER_OAUTH_GATEWAY_URL", "") or "").strip()
    )
    if configured:
        parsed = urlsplit(configured)
        try:
            port = parsed.port
        except ValueError:
            port = None
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"127.0.0.1", "localhost"}
            or port is None
            or not 1 <= port <= 65535
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise web.HTTPServiceUnavailable(
                text="OpenRouter OAuth must use the local same-host gateway."
            )
        return f"http://{parsed.hostname}:{port}"
    raw_port = os.getenv("API_PORT") or os.getenv("PORT") or "9002"
    try:
        port = int(raw_port)
    except (TypeError, ValueError):
        port = 0
    if not 1 <= port <= 65535:
        raise web.HTTPServiceUnavailable(text="The local OpenRouter OAuth port is invalid.")
    return f"http://127.0.0.1:{port}"


async def dashboard_openrouter_oauth_start(request: web.Request) -> web.Response:
    """Create a per-user OpenRouter OAuth URL without exposing the gateway secret."""
    session = await current_session(request)
    if not session:
        raise web.HTTPUnauthorized(text="Login required.")
    supplied = request.headers.get("X-CSRF-Token", "")
    if not supplied or not hmac.compare_digest(supplied, session["csrf_token"]):
        raise web.HTTPForbidden(text="CSRF validation failed.")

    import os
    gateway_url = _openrouter_oauth_gateway_url()
    gateway_secret = config.GATEWAY_AUTH_SECRET
    if not gateway_secret:
        raise web.HTTPServiceUnavailable(text="OpenRouter OAuth is not configured.")
    user_id = str(int(session["discord_user_id"]))
    timeout = aiohttp.ClientTimeout(total=20)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as client:
            async with client.get(
                f"{gateway_url}/oauth/start",
                params={"userId": user_id},
                headers={"Authorization": f"Bearer {gateway_secret}"},
            ) as response:
                payload = await response.json(content_type=None)
                if response.status != 200:
                    log.warning("local OpenRouter OAuth start rejected status=%s", response.status)
                    raise web.HTTPBadGateway(text="OpenRouter authorization could not be started.")
    except web.HTTPException:
        raise
    except Exception as exc:
        log.warning("local OpenRouter OAuth start failed: %s", type(exc).__name__)
        raise web.HTTPBadGateway(text="OpenRouter authorization service is temporarily unavailable.")
    auth_url = payload.get("authUrl") if isinstance(payload, dict) else None
    if not isinstance(auth_url, str) or not auth_url.startswith("https://"):
        raise web.HTTPBadGateway(text="OpenRouter did not return a valid authorization URL.")
    return web.json_response({"authUrl": auth_url})


async def dashboard_settings(request: web.Request) -> web.Response:
    session = await current_session(request)
    if not session:
        raise web.HTTPUnauthorized(text="Login required.")
    row = await db.fetchone(
        """SELECT provider, model, personality, custom_prompt, reply_length,
                  reply_language, retention_days, monthly_token_budget
           FROM users WHERE user_id=?""",
        (int(session["discord_user_id"]),),
    )
    return web.json_response({
        "settings": {
            "provider": row["provider"] if row else None,
            "model": row["model"] if row else None,
            "personality": row["personality"] if row else "friendly",
            "customPrompt": row["custom_prompt"] if row else None,
            "replyLength": row["reply_length"] if row else None,
            "replyLanguage": row["reply_language"] if row else None,
            "retentionDays": row["retention_days"] if row else 30,
            "monthlyTokenBudget": row["monthly_token_budget"] if row else None,
        }
    })


def _can_manage_guild(permission_value: str | int) -> bool:
    """Discord permission bitfield: MANAGE_GUILD or ADMINISTRATOR."""
    try:
        bits = int(permission_value)
    except (TypeError, ValueError):
        return False
    return bool(bits & (1 << 5) or bits & (1 << 3))


async def oauth_access_token(session_row) -> str:
    """Return a valid Discord token, safely serializing rotating refresh-token use."""
    token_hash = session_row["token_hash"]
    async with _OAUTH_REFRESH_LOCK:
        # Another request may have refreshed the session while this request was
        # waiting. Always use the newest encrypted credentials from SQLite.
        latest = await db.fetchone(
            """SELECT token_hash, discord_user_id, oauth_access_ciphertext,
                      oauth_access_nonce, oauth_refresh_ciphertext,
                      oauth_refresh_nonce, oauth_expires_at, expires_at
               FROM dashboard_sessions WHERE token_hash=?""",
            (token_hash,),
        )
        if not latest or int(latest["expires_at"]) < int(time.time()):
            raise web.HTTPUnauthorized(text="Dashboard session expired. Please sign in again.")
        user_id = int(latest["discord_user_id"])
        access_ciphertext = latest["oauth_access_ciphertext"]
        access_nonce = latest["oauth_access_nonce"]
        expires = int(latest["oauth_expires_at"] or 0)
        if access_ciphertext and access_nonce and expires > int(time.time()) + 60:
            try:
                return vault.decrypt(access_ciphertext, access_nonce, user_id, "discord_oauth")
            except Exception:
                log.warning("dashboard OAuth access token could not be decrypted")
        refresh_ciphertext = latest["oauth_refresh_ciphertext"]
        refresh_nonce = latest["oauth_refresh_nonce"]
        if not refresh_ciphertext or not refresh_nonce:
            raise web.HTTPUnauthorized(text="Reconnect Discord to refresh your server permissions.")
        try:
            refresh_token = vault.decrypt(refresh_ciphertext, refresh_nonce, user_id, "discord_oauth_refresh")
        except Exception:
            raise web.HTTPServiceUnavailable(text="Discord session credentials need to be refreshed.")
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as client:
            async with client.post(
                DISCORD_TOKEN,
                data={
                    "client_id": config.DISCORD_CLIENT_ID,
                    "client_secret": config.DISCORD_CLIENT_SECRET,
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            ) as response:
                if response.status != 200:
                    log.warning("Discord OAuth refresh rejected status=%s", response.status)
                    raise web.HTTPUnauthorized(text="Reconnect Discord to refresh your server permissions.")
                data = await response.json()
        new_access = data.get("access_token")
        new_refresh = data.get("refresh_token") or refresh_token
        if not isinstance(new_access, str) or not new_access:
            raise web.HTTPBadGateway(text="Discord did not return a refreshed access token.")
        access_ct, access_n = vault.encrypt(new_access, user_id, "discord_oauth")
        refresh_ct, refresh_n = vault.encrypt(new_refresh, user_id, "discord_oauth_refresh")
        new_expiry = int(time.time()) + max(60, int(data.get("expires_in", 3600)))
        await db.execute(
            """UPDATE dashboard_sessions SET oauth_access_ciphertext=?, oauth_access_nonce=?,
                   oauth_refresh_ciphertext=?, oauth_refresh_nonce=?, oauth_expires_at=?
               WHERE token_hash=?""",
            (access_ct, access_n, refresh_ct, refresh_n, new_expiry, token_hash),
        )
        return new_access

async def authorize_manageable_guild(request: web.Request, guild_id: str):
    """Re-check current Discord Manage Server permission and bot membership."""
    session_row = await current_session(request)
    if not session_row:
        raise web.HTTPUnauthorized(text="Login required.")
    if not guild_id.isdigit():
        raise web.HTTPBadRequest(text="Invalid server ID.")
    access_token = await oauth_access_token(session_row)
    timeout = aiohttp.ClientTimeout(total=12)
    async with aiohttp.ClientSession(timeout=timeout) as client:
        async with client.get("https://discord.com/api/users/@me/guilds", headers={"Authorization": f"Bearer {access_token}"}) as response:
            if response.status in (401, 403):
                raise web.HTTPUnauthorized(text="Reconnect Discord to refresh your server permissions.")
            if response.status != 200:
                raise web.HTTPBadGateway(text="Discord server permissions could not be checked.")
            payload = await response.json()
    allowed = next((item for item in payload if isinstance(item, dict) and str(item.get("id")) == guild_id), None) if isinstance(payload, list) else None
    if not allowed or not _can_manage_guild(allowed.get("permissions", "0")):
        raise web.HTTPForbidden(text="Manage Server permission is required.")
    bot = request.app["bot"]
    guild = bot.get_guild(int(guild_id)) if hasattr(bot, "get_guild") else None
    if guild is None:
        raise web.HTTPNotFound(text="AshenAI is not installed in this server.")
    return session_row, guild


async def dashboard_guilds(request: web.Request) -> web.Response:
    """Return only current OAuth-visible servers managed by the user and hosting AshenAI."""
    session_row = await current_session(request)
    if not session_row:
        raise web.HTTPUnauthorized(text="Login required.")
    access_token = await oauth_access_token(session_row)
    timeout = aiohttp.ClientTimeout(total=12)
    async with aiohttp.ClientSession(timeout=timeout) as client:
        async with client.get(
            "https://discord.com/api/users/@me/guilds",
            headers={"Authorization": f"Bearer {access_token}"},
        ) as response:
            if response.status in (401, 403):
                raise web.HTTPUnauthorized(text="Reconnect Discord to refresh your server permissions.")
            if response.status != 200:
                raise web.HTTPBadGateway(text="Discord server permissions could not be checked.")
            payload = await response.json()
    bot = request.app["bot"]
    servers = []
    for item in payload if isinstance(payload, list) else []:
        if not isinstance(item, dict) or not _can_manage_guild(item.get("permissions", "0")):
            continue
        guild_id = str(item.get("id", ""))
        if not guild_id.isdigit():
            continue
        guild = bot.get_guild(int(guild_id)) if hasattr(bot, "get_guild") else None
        if guild is None:
            continue
        icon_hash = item.get("icon")
        servers.append({
            "id": guild_id,
            "name": str(item.get("name", ""))[:100],
            "iconUrl": (
                f"https://cdn.discordapp.com/icons/{guild_id}/{icon_hash}.png?size=128"
                if icon_hash else None
            ),
            "memberCount": getattr(guild, "member_count", None),
            "permissions": {"manageGuild": True, "administrator": bool(int(item.get("permissions", 0)) & (1 << 3))},
            "botInstalled": True,
        })
    return web.json_response({"servers": servers})
