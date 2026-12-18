"""Single-host OpenRouter OAuth/PKCE gateway.

The bot API hosts these endpoints beside Discord OAuth and the website. OAuth
state and provider credentials stay in the same persistent SQLite database.
"""
from __future__ import annotations

import base64
import hashlib
import html
import hmac
import logging
import os
import secrets
import time
from urllib.parse import urlencode

import aiohttp
from aiohttp import web

from core import config, credentials, db, vault

log = logging.getLogger("ashen.openrouter_oauth")
TOKEN_URL = "https://openrouter.ai/api/v1/auth/keys"
CALLBACK_TITLE = "AshenAI · OpenRouter"


def _authorized(request: web.Request) -> bool:
    expected = config.GATEWAY_AUTH_SECRET
    supplied = request.headers.get("Authorization", "")
    prefix = "Bearer "
    return bool(expected and supplied.startswith(prefix) and hmac.compare_digest(
        supplied[len(prefix):].strip(), expected
    ))


def _user_id(raw: str | None) -> int | None:
    if not raw or not raw.isdigit() or len(raw) > 20:
        return None
    try:
        value = int(raw)
    except ValueError:
        return None
    return value if 0 < value <= 9_223_372_036_854_775_807 else None


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _callback_url() -> str:
    value = os.getenv("OPENROUTER_OAUTH_REDIRECT_URI", "").strip()
    if not value:
        base = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
        value = f"{base}/oauth/callback" if base else ""
    if not value.startswith("https://"):
        raise web.HTTPServiceUnavailable(text="OpenRouter OAuth requires a public HTTPS callback URL.")
    return value


def _page(kind: str, message: str = "") -> web.Response:
    safe_message = html.escape(message or "Something went wrong. Return to AshenAI and try again.")
    public = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    destination = f"{public}/dashboard/providers.html?connected=openrouter" if public else "/"
    if kind == "success":
        content = (
            "<h1>Connected to AshenAI</h1>"
            "<p>Your OpenRouter key has been encrypted and saved. You can close this tab.</p>"
            f'<p><a href="{html.escape(destination, quote=True)}">Return to AshenAI</a></p>'
            f'<meta http-equiv="refresh" content="2;url={html.escape(destination, quote=True)}">'
        )
    else:
        content = f"<h1>Couldn't connect OpenRouter</h1><p>{safe_message}</p><p>Return to Discord and try /setup again.</p>"
    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{CALLBACK_TITLE}</title>
<style>:root{{color-scheme:dark}}*{{box-sizing:border-box}}body{{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;background:radial-gradient(circle at 50% 0%,#2a2018,#121212 65%);color:#E9ECEF;font-family:system-ui,sans-serif}}main{{width:100%;max-width:460px;padding:32px 28px;border-radius:18px;background:#1E1E22;border:1px solid #3a2a20;text-align:center}}h1{{font-size:24px}}p{{color:#ADB5BD;line-height:1.55}}a{{color:#E8590C;font-weight:700}}</style></head>
<body><main><p style="color:#E8590C;font-weight:800">ASHENAI</p>{content}</main></body></html>"""
    return web.Response(
        text=body,
        content_type="text/html",
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'",
        },
    )


async def start(request: web.Request) -> web.Response:
    if not _authorized(request):
        raise web.HTTPUnauthorized(text="Unauthorized.")
    user_id = _user_id(request.query.get("userId"))
    if user_id is None:
        raise web.HTTPBadRequest(text="Missing or invalid userId.")
    now = int(time.time())
    ttl = max(60, min(600, int(os.getenv("OPENROUTER_OAUTH_STATE_TTL", "300") or 300)))
    state = secrets.token_urlsafe(32)
    verifier = _b64url(secrets.token_bytes(32))
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    state_hash = hashlib.sha256(state.encode("ascii")).hexdigest()
    await db.execute("DELETE FROM openrouter_oauth_sessions WHERE expires_at < ?", (now,))
    await db.execute(
        "INSERT INTO openrouter_oauth_sessions(state_hash,user_id,verifier,expires_at,used) VALUES(?,?,?,?,0)",
        (state_hash, user_id, verifier, now + ttl),
    )
    params = {
        "response_type": "code",
        "callback_url": _callback_url(),
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": state,
    }
    auth_url = "https://openrouter.ai/auth?" + urlencode(params)
    return web.json_response({"state": state, "authUrl": auth_url, "expiresIn": ttl})


async def callback(request: web.Request) -> web.Response:
    error = request.query.get("error")
    if error:
        return _page("error", request.query.get("error_description") or "Authorization was cancelled.")
    code = request.query.get("code", "")
    state = request.query.get("state", "")
    if not code or not state or len(code) > 4096 or len(state) > 512:
        return _page("error", "The authorization response was incomplete.")
    state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()
    now = int(time.time())
    row = await db.fetchone(
        "SELECT user_id,verifier,expires_at,used,completed_at FROM openrouter_oauth_sessions WHERE state_hash=?",
        (state_hash,),
    )
    if not row or int(row["expires_at"]) < now:
        return _page("error", "This authorization link is invalid or expired.")
    if int(row["used"]):
        completed_at = row["completed_at"]
        if completed_at is not None and now - int(completed_at) <= 60:
            return _page("success")
        return _page("error", "This authorization link has already been used.")
    consumed = await db.execute(
        "UPDATE openrouter_oauth_sessions SET used=1 WHERE state_hash=? AND used=0 AND expires_at>=?",
        (state_hash, now),
    )
    if consumed != 1:
        return _page("error", "This authorization link has already been used.")
    user_id = int(row["user_id"])
    legacy_key = await db.fetchone(
        "SELECT 1 FROM user_keys WHERE user_id=? AND provider='openrouter'",
        (user_id,),
    )
    oauth_marker = await db.fetchone(
        "SELECT 1 FROM meta WHERE key=?",
        (f"openrouter_oauth:{user_id}",),
    )
    if legacy_key and not oauth_marker:
        return _page(
            "error",
            "An older OpenRouter key is already saved. Remove or migrate it in /keys before connecting OAuth; the existing key was left unchanged.",
        )
    if not legacy_key:
        try:
            existing_keys = await credentials.list_keys(user_id, "openrouter")
        except credentials.CredentialDecryptionError:
            return _page(
                "error",
                "A saved OpenRouter key could not be decrypted. Resolve it in /keys before connecting OAuth.",
            )
        if len(existing_keys) >= credentials.MAX_KEYS_PER_PROVIDER:
            return _page(
                "error",
                f"You already have {credentials.MAX_KEYS_PER_PROVIDER} saved OpenRouter keys. Remove one in /keys before connecting OAuth.",
            )
    timeout = aiohttp.ClientTimeout(total=30)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as client:
            async with client.post(
                TOKEN_URL,
                json={
                    "code": code,
                    "code_verifier": str(row["verifier"]),
                    "code_challenge_method": "S256",
                },
                headers={"Content-Type": "application/json"},
            ) as response:
                if response.status != 200:
                    log.warning("OpenRouter OAuth exchange rejected status=%s", response.status)
                    return _page("error", "OpenRouter could not complete the token exchange. Return to Discord and try again.")
                payload = await response.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError):
        log.warning("OpenRouter OAuth exchange failed due to an upstream/network error")
        return _page("error", "OpenRouter could not be reached. Return to Discord and try again.")
    api_key = payload.get("key") if isinstance(payload, dict) else None
    if not isinstance(api_key, str) or not 8 <= len(api_key) <= 4096:
        log.warning("OpenRouter OAuth exchange returned no usable key")
        return _page("error", "OpenRouter did not return a usable API key.")
    try:
        ciphertext, nonce = vault.encrypt(api_key, user_id, "openrouter")
        await db.execute(
            """INSERT INTO user_keys(user_id,provider,ciphertext,nonce,key_version,created_at,last_used,last_error)
               VALUES(?, 'openrouter', ?, ?, ?, ?, NULL, NULL)
               ON CONFLICT(user_id,provider) DO UPDATE SET
                 ciphertext=excluded.ciphertext, nonce=excluded.nonce,
                 key_version=excluded.key_version, created_at=excluded.created_at,
                 last_error=NULL""",
            (user_id, ciphertext, nonce, vault.KEY_VERSION, now),
        )
        await db.execute(
            """INSERT INTO users(user_id,provider,model,created_at) VALUES(?,?,NULL,?)
               ON CONFLICT(user_id) DO UPDATE SET provider=excluded.provider""",
            (user_id, "openrouter", now),
        )
    except Exception:
        log.exception("OpenRouter OAuth credential persistence failed user_id=%s", user_id)
        return _page("error", "AshenAI could not securely save the credential. Please try again.")
    await db.execute(
        "INSERT INTO meta(key,value) VALUES(?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (f"openrouter_oauth:{user_id}", str(now)),
    )
    await db.execute("UPDATE openrouter_oauth_sessions SET completed_at=? WHERE state_hash=?", (now, state_hash))
    return _page("success")


async def key(request: web.Request) -> web.Response:
    if not _authorized(request):
        raise web.HTTPUnauthorized(text="Unauthorized.")
    if request.method not in {"GET", "DELETE"}:
        raise web.HTTPMethodNotAllowed(request.method, {"GET", "DELETE"})
    user_id = _user_id(request.query.get("userId"))
    if user_id is None:
        raise web.HTTPBadRequest(text="Missing or invalid userId.")
    if request.method == "DELETE":
        removed = await credentials.remove_provider(user_id, "openrouter")
        await db.execute(
            "UPDATE users SET provider=NULL,model=NULL WHERE user_id=? AND provider='openrouter'",
            (user_id,),
        )
        await db.execute("DELETE FROM openrouter_oauth_sessions WHERE user_id=?", (user_id,))
        return web.json_response({"deleted": removed > 0})
    entries = await credentials.list_keys(user_id, "openrouter")
    if not entries:
        raise web.HTTPNotFound(text="No OpenRouter credential found.")
    return web.json_response({"accessToken": entries[0]["key"], "provider": "openrouter", "userId": user_id})


async def webhook(request: web.Request) -> web.Response:
    response = await callback(request)
    if response.content_type == "text/html":
        return web.json_response({"status": "callback_processed"})
    return response
