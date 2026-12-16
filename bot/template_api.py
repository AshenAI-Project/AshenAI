"""Authenticated personal template API endpoints."""
from __future__ import annotations

import asyncio
import json
import re
import secrets
import time
from urllib.parse import urlsplit

import aiohttp

from aiohttp import web

from bot.dashboard_auth import current_session
from core import db
from core.templates import TemplateValidationError, discord_template_to_native, encode_template

async def _session(request):
    session = await current_session(request)
    if not session:
        raise web.HTTPUnauthorized(text="Login required.")
    return session

async def _write_session(request):
    session = await _session(request)
    supplied = request.headers.get("X-CSRF-Token", "")
    if not supplied or not secrets.compare_digest(supplied, str(session["csrf_token"])):
        raise web.HTTPForbidden(text="CSRF validation failed.")
    return session

async def list_templates(request: web.Request) -> web.Response:
    session = await _session(request)
    user_id = int(session["discord_user_id"])
    rows = await db.fetchall(
        """SELECT template_id, owner_id, name, description, category, visibility,
                  version, created_at, updated_at
           FROM templates
           WHERE visibility='published' OR owner_id=?
           ORDER BY CASE WHEN visibility='published' THEN 0 ELSE 1 END, updated_at DESC
           LIMIT 100""",
        (user_id,),
    )
    return web.json_response({"templates": [
        {
            "id": row["template_id"], "ownerId": str(row["owner_id"]),
            "name": row["name"], "description": row["description"],
            "category": row["category"], "visibility": row["visibility"],
            "version": int(row["version"]), "createdAt": int(row["created_at"]),
            "updatedAt": int(row["updated_at"]),
        } for row in rows
    ]})

async def create_template(request: web.Request) -> web.Response:
    session = await _write_session(request)
    try:
        payload = await request.json()
        encoded = encode_template(payload.get("template"))
    except (json.JSONDecodeError, AttributeError, TypeError):
        raise web.HTTPBadRequest(text="A valid template JSON object is required.")
    except TemplateValidationError as exc:
        raise web.HTTPBadRequest(text=str(exc))
    normalized = json.loads(encoded)
    now = int(time.time())
    template_id = secrets.token_urlsafe(12)
    metadata = normalized["metadata"]
    await db.execute(
        """INSERT INTO templates(template_id, owner_id, name, description, category,
               visibility, version, template_json, created_at, updated_at)
           VALUES(?,?,?,?,?,'private',1,?,?,?)""",
        (template_id, int(session["discord_user_id"]), metadata["name"],
         metadata["description"], metadata["category"], encoded, now, now),
    )
    return web.json_response({"template": {
        "id": template_id, "name": metadata["name"], "visibility": "private",
        "version": 1, "createdAt": now, "updatedAt": now,
    }}, status=201)

async def get_template(request: web.Request) -> web.Response:
    session = await _session(request)
    row = await db.fetchone(
        """SELECT template_id, owner_id, name, description, category, visibility,
                  version, template_json, created_at, updated_at
           FROM templates WHERE template_id=?""",
        (request.match_info["template_id"],),
    )
    if not row or (row["visibility"] != "published" and int(row["owner_id"]) != int(session["discord_user_id"])):
        raise web.HTTPNotFound(text="Template not found.")
    return web.json_response({"template": {
        "id": row["template_id"], "name": row["name"], "description": row["description"],
        "category": row["category"], "visibility": row["visibility"],
        "version": int(row["version"]), "config": json.loads(row["template_json"]),
        "createdAt": int(row["created_at"]), "updatedAt": int(row["updated_at"]),
    }})

async def update_template(request: web.Request) -> web.Response:
    session = await _write_session(request)
    try:
        payload = await request.json()
        encoded = encode_template(payload.get("template"))
    except (json.JSONDecodeError, AttributeError, TypeError):
        raise web.HTTPBadRequest(text="A valid template JSON object is required.")
    except TemplateValidationError as exc:
        raise web.HTTPBadRequest(text=str(exc))
    normalized = json.loads(encoded)
    now = int(time.time())
    changed = await db.execute(
        """UPDATE templates SET name=?, description=?, category=?, template_json=?,
                  version=version+1, updated_at=?
           WHERE template_id=? AND owner_id=?""",
        (normalized["metadata"]["name"], normalized["metadata"]["description"],
         normalized["metadata"]["category"], encoded, now,
         request.match_info["template_id"], int(session["discord_user_id"])),
    )
    if not changed:
        raise web.HTTPNotFound(text="Template not found.")
    return web.json_response({"ok": True, "versionUpdated": True, "updatedAt": now})

async def delete_template(request: web.Request) -> web.Response:
    session = await _write_session(request)
    changed = await db.execute(
        "DELETE FROM templates WHERE template_id=? AND owner_id=? AND visibility!='published'",
        (request.match_info["template_id"], int(session["discord_user_id"])),
    )
    if not changed:
        raise web.HTTPNotFound(text="Private template not found.")
    return web.json_response({"ok": True})


def _discord_template_code(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise web.HTTPBadRequest(text="Paste a Discord server-template URL or template code.")
    value = value.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value):
        return value
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        raise web.HTTPBadRequest(text="Invalid Discord template URL.")
    if parsed.scheme != "https" or parsed.username or parsed.password or port is not None:
        raise web.HTTPBadRequest(text="Only HTTPS Discord template links are supported.")
    host = (parsed.hostname or "").lower()
    parts = [part for part in parsed.path.split("/") if part]
    code = ""
    if host == "discord.new" and len(parts) == 1:
        code = parts[0]
    elif host in {"discord.com", "www.discord.com", "discordapp.com", "www.discordapp.com"} and len(parts) == 2 and parts[0] in {"template", "templates"}:
        code = parts[1]
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", code):
        raise web.HTTPBadRequest(text="Use a direct discord.new template link. Gallery pages must link to a Discord template first.")
    return code


async def import_discord_template(request: web.Request) -> web.Response:
    session = await _write_session(request)
    try:
        payload = await request.json()
    except (json.JSONDecodeError, ValueError, web.HTTPException):
        raise web.HTTPBadRequest(text="A valid JSON request is required.")
    if not isinstance(payload, dict) or set(payload) - {"url", "code"}:
        raise web.HTTPBadRequest(text="Provide only a Discord template URL or code.")
    code = _discord_template_code(payload.get("url") or payload.get("code"))
    url = f"https://discord.com/api/v10/guilds/templates/{code}"
    timeout = aiohttp.ClientTimeout(total=12)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as client:
            async with client.get(url, headers={"Accept": "application/json", "User-Agent": "AshenAI-Community-Builder/1.0"}, allow_redirects=False) as response:
                if response.status == 404:
                    raise web.HTTPNotFound(text="Discord template was not found or is no longer public.")
                if response.status == 429:
                    raise web.HTTPServiceUnavailable(text="Discord is rate limiting template imports. Try again later.")
                if response.status != 200:
                    raise web.HTTPBadGateway(text=f"Discord template lookup failed (HTTP {response.status}).")
                raw = await response.content.read(512 * 1024 + 1)
                if len(raw) > 512 * 1024:
                    raise web.HTTPRequestEntityTooLarge(max_size=512 * 1024, actual_size=len(raw))
                remote = json.loads(raw.decode("utf-8"))
    except web.HTTPException:
        raise
    except (aiohttp.ClientError, asyncio.TimeoutError):
        raise web.HTTPGatewayTimeout(text="Discord template lookup timed out. Try again later.")
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise web.HTTPBadGateway(text="Discord returned an invalid template response.")

    try:
        native, warnings = discord_template_to_native(remote)
        encoded = encode_template(native)
    except (TemplateValidationError, TypeError, ValueError) as exc:
        raise web.HTTPBadRequest(text=f"This Discord template cannot be imported safely: {exc}")

    normalized = json.loads(encoded)
    metadata = normalized["metadata"]
    now = int(time.time())
    template_id = secrets.token_urlsafe(12)
    await db.execute(
        """INSERT INTO templates(template_id, owner_id, name, description, category,
               visibility, version, template_json, created_at, updated_at)
           VALUES(?,?,?,?,?,'private',1,?,?,?)""",
        (template_id, int(session["discord_user_id"]), metadata["name"],
         metadata["description"], metadata["category"], encoded, now, now),
    )
    return web.json_response({
        "template": {
            "id": template_id, "name": metadata["name"], "description": metadata["description"],
            "category": metadata["category"], "visibility": "private", "version": 1,
            "createdAt": now, "updatedAt": now, "config": normalized,
        },
        "source": {"type": "discord", "code": code},
        "warnings": warnings,
    }, status=201)
