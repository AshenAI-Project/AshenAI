"""Discord OAuth and opaque dashboard sessions for AshenAI.

Requires HTTPS at the public edge. Session tokens are opaque, stored hashed in
SQLite, and never exposed to browser JavaScript.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import time
from urllib.parse import urlencode

import aiohttp
from aiohttp import web

from core import config, db

log = logging.getLogger("ashen.dashboard_auth")
COOKIE_NAME = "__Host-ashen_session"
STATE_COOKIE = "__Host-ashen_oauth_state"
SESSION_TTL = 60 * 60 * 24 * 7
STATE_TTL = 600
DISCORD_AUTHORIZE = "https://discord.com/oauth2/authorize"
DISCORD_TOKEN = "https://discord.com/api/oauth2/token"
DISCORD_ME = "https://discord.com/api/users/@me"


def _public_base() -> str:
    return os.getenv("DASHBOARD_API_BASE_URL", "").strip().rstrip("/")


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
        "scope": "identify",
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
    await db.execute(
        """INSERT INTO dashboard_sessions(token_hash, discord_user_id, csrf_token, username, global_name, avatar_hash, created_at, expires_at)
           VALUES(?,?,?,?,?,?,?,?)""",
        (
            _digest(raw_session), user_id, secrets.token_urlsafe(32),
            str(profile.get("username", ""))[:80],
            str(profile.get("global_name") or "")[:80],
            str(profile.get("avatar") or "")[:128] or None,
            now, now + SESSION_TTL,
        ),
    )
    dashboard_origin = os.getenv("DASHBOARD_WEB_ORIGIN", "https://ashenai-website.pages.dev").strip().rstrip("/")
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
        """SELECT discord_user_id, csrf_token, username, global_name, avatar_hash, expires_at FROM dashboard_sessions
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
        "SELECT provider, created_at, last_used, last_error FROM user_keys WHERE user_id=? ORDER BY provider",
        (user_id,),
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
    rows = await db.fetchall(
        "SELECT provider, created_at, last_used, last_error FROM user_keys WHERE user_id=? ORDER BY provider",
        (int(session["discord_user_id"]),),
    )
    return web.json_response({
        "keys": [
            {
                "provider": str(row["provider"]),
                "createdAt": int(row["created_at"] or 0),
                "lastUsed": int(row["last_used"] or 0) if row["last_used"] else None,
                "status": "error" if row["last_error"] else "saved",
            }
            for row in rows
        ]
    })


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
