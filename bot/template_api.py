"""Authenticated personal template API endpoints."""
from __future__ import annotations

import json
import secrets
import time

from aiohttp import web

from bot.dashboard_auth import current_session
from core import db
from core.templates import TemplateValidationError, encode_template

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
