"""End-to-end encrypted request bridge for the Cloudflare dashboard Worker.

The browser talks TLS to Cloudflare. The Worker encrypts the full dashboard
request before forwarding it to the Wispbyte HTTP listener; this module
decrypts it, dispatches only fixed dashboard routes, and encrypts the response.
"""
from __future__ import annotations

import base64
import json
import logging
import os
from http.cookies import SimpleCookie
from types import SimpleNamespace
from urllib.parse import parse_qsl

from aiohttp import web
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from multidict import CIMultiDict, MultiDict

log = logging.getLogger("ashen.dashboard_proxy")
_REQUEST_AAD = b"ashenai-dashboard-proxy-request-v1"
_RESPONSE_AAD = b"ashenai-dashboard-proxy-response-v1"

_ALLOWED_ROUTES = {
    ("GET", "/auth/discord"),
    ("GET", "/auth/discord/callback"),
    ("GET", "/api/v1/me"),
    ("GET", "/api/v1/dashboard/overview"),
    ("GET", "/api/v1/dashboard/keys"),
    ("GET", "/api/v1/dashboard/settings"),
    ("POST", "/api/v1/logout"),
}


def _key() -> bytes:
    raw = os.getenv("DASHBOARD_PROXY_SECRET_B64", "").strip()
    if not raw:
        raise ValueError("DASHBOARD_PROXY_SECRET_B64 is not configured")
    key = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    if len(key) != 32:
        raise ValueError("DASHBOARD_PROXY_SECRET_B64 must decode to 32 bytes")
    return key


def _json_bytes(value: object) -> bytes:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _encrypt(value: object, aad: bytes) -> bytes:
    import secrets
    nonce = secrets.token_bytes(12)
    return nonce + AESGCM(_key()).encrypt(nonce, _json_bytes(value), aad)


def _decrypt(raw: bytes, aad: bytes) -> dict:
    if len(raw) < 29:
        raise ValueError("Encrypted dashboard envelope is too short")
    nonce, ciphertext = raw[:12], raw[12:]
    value = json.loads(AESGCM(_key()).decrypt(nonce, ciphertext, aad))
    if not isinstance(value, dict):
        raise ValueError("Encrypted dashboard envelope must contain an object")
    return value


def _response_payload(response: web.StreamResponse) -> dict:
    body = response.body if isinstance(response, web.Response) else b""
    headers = [
        [name, value]
        for name, value in response.headers.items()
        if name.lower() not in {"content-length", "transfer-encoding", "connection", "keep-alive"}
    ]
    return {
        "status": int(response.status),
        "headers": headers,
        "body": base64.b64encode(body or b"").decode("ascii"),
    }


async def encrypted_dashboard_proxy(request: web.Request) -> web.Response:
    """Decrypt, dispatch one allow-listed dashboard route, then encrypt its response."""
    if request.method != "POST":
        raise web.HTTPMethodNotAllowed(request.method, ["POST"])
    try:
        envelope = _decrypt(await request.read(), _REQUEST_AAD)
        method = str(envelope.get("method", "GET")).upper()
        path = str(envelope.get("path", ""))
        query_string = str(envelope.get("query", ""))
        if (method, path) not in _ALLOWED_ROUTES:
            raise ValueError("Dashboard route is not allowed")
        headers_data = envelope.get("headers", {})
        if not isinstance(headers_data, dict):
            raise ValueError("Invalid request headers")
        headers = CIMultiDict(
            (str(k), str(v))
            for k, v in headers_data.items()
            if str(k).lower() in {"cookie", "origin", "x-csrf-token", "content-type", "accept"}
        )
        cookie = SimpleCookie()
        cookie.load(headers.get("Cookie", ""))
        cookies = {key: morsel.value for key, morsel in cookie.items()}
        query = MultiDict(parse_qsl(query_string, keep_blank_values=True))
        fake_request = SimpleNamespace(
            method=method,
            path=path,
            query=query,
            cookies=cookies,
            headers=headers,
            app=request.app,
        )
        from bot import dashboard_auth
        handler = {
            ("GET", "/auth/discord"): dashboard_auth.oauth_start,
            ("GET", "/auth/discord/callback"): dashboard_auth.oauth_callback,
            ("GET", "/api/v1/me"): dashboard_auth.me,
            ("GET", "/api/v1/dashboard/overview"): dashboard_auth.dashboard_overview,
            ("GET", "/api/v1/dashboard/keys"): dashboard_auth.dashboard_keys,
            ("GET", "/api/v1/dashboard/settings"): dashboard_auth.dashboard_settings,
            ("POST", "/api/v1/logout"): dashboard_auth.logout,
        }[(method, path)]
        try:
            response = await handler(fake_request)
        except web.HTTPException as exc:
            response = exc
        payload = _response_payload(response)
        encrypted = _encrypt(payload, _RESPONSE_AAD)
        return web.Response(body=encrypted, content_type="application/octet-stream", headers={"Cache-Control": "no-store"})
    except Exception as exc:
        log.warning("dashboard edge proxy rejected request type=%s", type(exc).__name__)
        # Never return details from decryption, validation, or auth internals.
        payload = _response_payload(web.json_response({"error": "dashboard_proxy_error"}, status=400))
        return web.Response(
            body=_encrypt(payload, _RESPONSE_AAD),
            content_type="application/octet-stream",
            headers={"Cache-Control": "no-store"},
        )
