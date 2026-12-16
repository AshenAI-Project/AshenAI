"""Authenticated personal provider credential management for the dashboard."""
from __future__ import annotations

import secrets
import time

import aiohttp
from aiohttp import web

from bot.dashboard_auth import current_session
from core import dashboard_runtime, db, gateway, vault


async def _write_session(request):
    session = await current_session(request)
    if not session:
        raise web.HTTPUnauthorized(text="Login required.")
    supplied = request.headers.get("X-CSRF-Token", "")
    if not supplied or not secrets.compare_digest(supplied, str(session["csrf_token"])):
        raise web.HTTPForbidden(text="CSRF validation failed.")
    return session


async def save_key(request: web.Request) -> web.Response:
    session = await _write_session(request)
    try:
        payload = await request.json()
    except (ValueError, web.HTTPException):
        raise web.HTTPBadRequest(text="A valid JSON request is required.")
    if not isinstance(payload, dict):
        raise web.HTTPBadRequest(text="A provider configuration is required.")
    provider = payload.get("provider")
    model = payload.get("model")
    api_key = payload.get("apiKey")
    if not isinstance(provider, str) or provider not in (*gateway.OPENAI_COMPAT.keys(), "anthropic"):
        raise web.HTTPBadRequest(text="Unsupported provider.")
    if not isinstance(api_key, str) or not 8 <= len(api_key) <= 4096:
        raise web.HTTPBadRequest(text="Enter a valid API key.")
    if not isinstance(model, str) or not model.strip() or len(model) > 160:
        raise web.HTTPBadRequest(text="Enter a valid model name.")
    user_id = int(session["discord_user_id"])
    timeout = aiohttp.ClientTimeout(total=22)
    async with aiohttp.ClientSession(timeout=timeout) as client:
        try:
            await dashboard_runtime.test_personal_key(client, provider, model, api_key)
        except dashboard_runtime.DashboardProviderError as exc:
            raise web.HTTPBadRequest(text=str(exc))
    ciphertext, nonce = vault.encrypt(api_key, user_id, provider)
    now = int(time.time())
    await db.execute(
        """INSERT INTO user_keys(user_id, provider, ciphertext, nonce, key_version, created_at, last_used, last_error)
           VALUES(?,?,?,?,?,?,NULL,NULL)
           ON CONFLICT(user_id, provider) DO UPDATE SET
             ciphertext=excluded.ciphertext, nonce=excluded.nonce,
             key_version=excluded.key_version, created_at=excluded.created_at,
             last_error=NULL""",
        (user_id, provider, ciphertext, nonce, vault.KEY_VERSION, now),
    )
    await db.execute(
        "UPDATE users SET provider=?, model=? WHERE user_id=?",
        (provider, model.strip(), user_id),
    )
    return web.json_response({"ok": True, "provider": provider, "model": model.strip(), "tested": True})


async def delete_key(request: web.Request) -> web.Response:
    session = await _write_session(request)
    provider = request.match_info["provider"]
    if provider not in (*gateway.OPENAI_COMPAT.keys(), "anthropic"):
        raise web.HTTPBadRequest(text="Unsupported provider.")
    changed = await db.execute(
        "DELETE FROM user_keys WHERE user_id=? AND provider=?",
        (int(session["discord_user_id"]), provider),
    )
    if not changed:
        raise web.HTTPNotFound(text="Saved provider connection not found.")
    await db.execute(
        "UPDATE users SET provider=NULL, model=NULL WHERE user_id=? AND provider=?",
        (int(session["discord_user_id"]), provider),
    )
    return web.json_response({"ok": True, "deleted": True})


async def playground(request: web.Request) -> web.Response:
    """Execute a dashboard Playground turn using only the signed-in user's saved key."""
    session = await _write_session(request)
    try:
        payload = await request.json()
    except (ValueError, web.HTTPException):
        raise web.HTTPBadRequest(text="A valid JSON request is required.")
    if not isinstance(payload, dict):
        raise web.HTTPBadRequest(text="A Playground request is required.")
    provider, model = payload.get("provider"), payload.get("model")
    if not isinstance(provider, str) or provider not in (*gateway.OPENAI_COMPAT.keys(), "anthropic"):
        raise web.HTTPBadRequest(text="Unsupported provider.")
    if not isinstance(model, str) or not model.strip() or len(model) > 160:
        raise web.HTTPBadRequest(text="Enter a valid model name.")
    user_id = int(session["discord_user_id"])
    row = await db.fetchone(
        "SELECT ciphertext, nonce FROM user_keys WHERE user_id=? AND provider=?",
        (user_id, provider),
    )
    if not row:
        raise web.HTTPBadRequest(text="Add your own provider key before using the Playground.")
    try:
        api_key = vault.decrypt(row["ciphertext"], row["nonce"], user_id, provider)
    except Exception:
        raise web.HTTPServiceUnavailable(text="Your saved provider key could not be decrypted.")
    timeout = aiohttp.ClientTimeout(total=47)
    async with aiohttp.ClientSession(timeout=timeout) as client:
        try:
            answer, usage = await dashboard_runtime.complete_personal(
                client, provider, model, api_key,
                payload.get("systemPrompt", ""), payload.get("message", ""),
            )
        except dashboard_runtime.DashboardProviderError as exc:
            raise web.HTTPBadRequest(text=str(exc))
    await db.execute(
        "UPDATE user_keys SET last_used=?, last_error=NULL WHERE user_id=? AND provider=?",
        (int(time.time()), user_id, provider),
    )
    return web.json_response({"answer": answer, "provider": provider, "model": model, "usage": usage})
