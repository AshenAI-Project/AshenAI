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
from core import config, db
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
        """SELECT t.template_id, t.owner_id, t.name, t.description, t.category, t.visibility,
                  t.version, t.created_at, t.updated_at, COALESCE(s.status, '') AS submission_status
           FROM templates t
           LEFT JOIN template_submissions s ON s.template_id=t.template_id
           WHERE t.visibility='published' OR t.owner_id=?
           ORDER BY CASE WHEN t.visibility='published' THEN 0 ELSE 1 END, t.updated_at DESC
           LIMIT 100""",
        (user_id,),
    )
    return web.json_response({"templates": [
        {
            "id": row["template_id"], "ownerId": str(row["owner_id"]),
            "name": row["name"], "description": row["description"],
            "category": row["category"], "visibility": row["visibility"],
            "version": int(row["version"]), "createdAt": int(row["created_at"]),
            "updatedAt": int(row["updated_at"]), "submissionStatus": str(row["submission_status"] or ""),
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
    await db.execute(
        "INSERT INTO template_versions(template_id, version, template_json, changelog, created_at) VALUES(?,1,?,'Created',?)",
        (template_id, encoded, now),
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
        if not isinstance(payload, dict):
            raise web.HTTPBadRequest(text="A valid template JSON object is required.")
        encoded = encode_template(payload.get("template"))
    except (json.JSONDecodeError, AttributeError, TypeError):
        raise web.HTTPBadRequest(text="A valid template JSON object is required.")
    except TemplateValidationError as exc:
        raise web.HTTPBadRequest(text=str(exc))
    changelog = payload.get("changelog", "")
    if not isinstance(changelog, str) or len(changelog) > 300:
        raise web.HTTPBadRequest(text="Changelog must be text under 300 characters.")
    template_id = request.match_info["template_id"]
    user_id = int(session["discord_user_id"])
    current = await db.fetchone(
        "SELECT version FROM templates WHERE template_id=? AND owner_id=? AND visibility='private'",
        (template_id, user_id),
    )
    if not current:
        raise web.HTTPNotFound(text="Private template not found or it is already published.")
    new_version = int(current["version"]) + 1
    normalized = json.loads(encoded)
    now = int(time.time())
    changed = await db.execute(
        """UPDATE templates SET name=?, description=?, category=?, template_json=?,
                  version=?, updated_at=?
           WHERE template_id=? AND owner_id=? AND visibility='private' AND version=?""",
        (normalized["metadata"]["name"], normalized["metadata"]["description"],
         normalized["metadata"]["category"], encoded, new_version, now,
         template_id, user_id, int(current["version"])),
    )
    if not changed:
        raise web.HTTPConflict(text="Template changed in another session. Reload before saving.")
    await db.execute(
        "INSERT INTO template_versions(template_id, version, template_json, changelog, created_at) VALUES(?,?,?,?,?)",
        (template_id, new_version, encoded, changelog.strip() or f"Updated to version {new_version}", now),
    )
    await db.execute(
        """UPDATE template_submissions SET status='rejected',
               review_note='Template changed after submission; submit the updated version again.',
               reviewed_at=? WHERE template_id=? AND status='pending'""",
        (now, template_id),
    )
    return web.json_response({"ok": True, "versionUpdated": True, "version": new_version, "updatedAt": now})


async def delete_template(request: web.Request) -> web.Response:
    session = await _write_session(request)
    template_id = request.match_info["template_id"]
    user_id = int(session["discord_user_id"])
    row = await db.fetchone(
        "SELECT visibility FROM templates WHERE template_id=? AND owner_id=?",
        (template_id, user_id),
    )
    if not row or row["visibility"] != "private":
        raise web.HTTPNotFound(text="Private template not found.")
    await db.execute(
        "DELETE FROM template_submissions WHERE template_id=? AND submitted_by=?",
        (template_id, user_id),
    )
    await db.execute("DELETE FROM template_versions WHERE template_id=?", (template_id,))
    await db.execute(
        "DELETE FROM templates WHERE template_id=? AND owner_id=? AND visibility='private'",
        (template_id, user_id),
    )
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
    await db.execute(
        "INSERT INTO template_versions(template_id, version, template_json, changelog, created_at) VALUES(?,1,?,'Imported from Discord',?)",
        (template_id, encoded, now),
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


async def submit_template(request: web.Request) -> web.Response:
    session = await _write_session(request)
    template_id = request.match_info["template_id"]
    user_id = int(session["discord_user_id"])
    row = await db.fetchone(
        "SELECT visibility FROM templates WHERE template_id=? AND owner_id=?",
        (template_id, user_id),
    )
    if not row:
        raise web.HTTPNotFound(text="Private template not found.")
    if row["visibility"] == "published":
        raise web.HTTPConflict(text="This template is already published.")
    now = int(time.time())
    await db.execute(
        """INSERT INTO template_submissions(template_id, submitted_by, status, review_note, submitted_at)
           VALUES(?,?,'pending','',?)
           ON CONFLICT(template_id) DO UPDATE SET submitted_by=excluded.submitted_by,
               status='pending', review_note='', submitted_at=excluded.submitted_at,
               reviewed_by=NULL, reviewed_at=NULL""",
        (template_id, user_id, now),
    )
    return web.json_response({"ok": True, "templateId": template_id, "status": "pending"})


async def _owner_session(request: web.Request):
    session = await _write_session(request)
    owner_id = int(config.OWNER_ID or 0)
    if owner_id <= 0 or int(session["discord_user_id"]) != owner_id:
        raise web.HTTPForbidden(text="Owner access is required.")
    return session


async def list_template_submissions(request: web.Request) -> web.Response:
    await _session(request)
    session = await current_session(request)
    if int(config.OWNER_ID or 0) <= 0 or int(session["discord_user_id"]) != int(config.OWNER_ID):
        raise web.HTTPForbidden(text="Owner access is required.")
    rows = await db.fetchall(
        """SELECT t.template_id, t.owner_id, t.name, t.description, t.category, t.version,
                  t.template_json, s.submitted_at
           FROM template_submissions s
           JOIN templates t ON t.template_id=s.template_id
           WHERE s.status='pending'
           ORDER BY s.submitted_at ASC LIMIT 100"""
    )
    return web.json_response({"submissions": [
        {"id": row["template_id"], "ownerId": str(row["owner_id"]), "name": row["name"],
         "description": row["description"], "category": row["category"],
         "version": int(row["version"]), "submittedAt": int(row["submitted_at"]), "config": json.loads(row["template_json"])}
        for row in rows
    ]})


async def review_template_submission(request: web.Request) -> web.Response:
    session = await _owner_session(request)
    try:
        payload = await request.json()
    except (json.JSONDecodeError, ValueError, web.HTTPException):
        raise web.HTTPBadRequest(text="A valid JSON request is required.")
    if not isinstance(payload, dict) or set(payload) - {"action", "note"}:
        raise web.HTTPBadRequest(text="Provide a review action and optional note.")
    action = payload.get("action")
    note = payload.get("note", "")
    if action not in {"approve", "reject"}:
        raise web.HTTPBadRequest(text="Review action must be approve or reject.")
    if not isinstance(note, str) or len(note) > 500:
        raise web.HTTPBadRequest(text="Review note must be text under 500 characters.")
    template_id = request.match_info["template_id"]
    row = await db.fetchone(
        "SELECT status FROM template_submissions WHERE template_id=?",
        (template_id,),
    )
    if not row or row["status"] != "pending":
        raise web.HTTPNotFound(text="Pending template submission not found.")
    now = int(time.time())
    if action == "approve":
        await db.execute(
            "UPDATE templates SET visibility='published', updated_at=? WHERE template_id=?",
            (now, template_id),
        )
        status = "approved"
    else:
        status = "rejected"
    await db.execute(
        """UPDATE template_submissions SET status=?, review_note=?, reviewed_by=?, reviewed_at=?
           WHERE template_id=? AND status='pending'""",
        (status, note.strip(), int(session["discord_user_id"]), now, template_id),
    )
    return web.json_response({"ok": True, "templateId": template_id, "status": status})


async def list_template_versions(request: web.Request) -> web.Response:
    session = await _session(request)
    template_id = request.match_info["template_id"]
    template = await db.fetchone(
        "SELECT owner_id, visibility, version FROM templates WHERE template_id=?",
        (template_id,),
    )
    if not template or (template["visibility"] != "published" and int(template["owner_id"]) != int(session["discord_user_id"])):
        raise web.HTTPNotFound(text="Template not found.")
    rows = await db.fetchall(
        """SELECT version, changelog, created_at FROM template_versions
           WHERE template_id=? ORDER BY version DESC LIMIT 50""",
        (template_id,),
    )
    return web.json_response({"currentVersion": int(template["version"]), "versions": [
        {"version": int(row["version"]), "changelog": row["changelog"], "createdAt": int(row["created_at"])}
        for row in rows
    ]})


async def restore_template_version(request: web.Request) -> web.Response:
    session = await _write_session(request)
    template_id = request.match_info["template_id"]
    user_id = int(session["discord_user_id"])
    current = await db.fetchone(
        "SELECT version FROM templates WHERE template_id=? AND owner_id=? AND visibility='private'",
        (template_id, user_id),
    )
    if not current:
        raise web.HTTPNotFound(text="Private template not found or it is already published.")
    try:
        target_version = int(request.match_info["version"])
    except (TypeError, ValueError):
        raise web.HTTPBadRequest(text="Invalid template version.")
    target = await db.fetchone(
        "SELECT template_json FROM template_versions WHERE template_id=? AND version=?",
        (template_id, target_version),
    )
    if not target:
        raise web.HTTPNotFound(text="Template version not found.")
    try:
        encoded = encode_template(json.loads(target["template_json"]))
    except (TypeError, ValueError, TemplateValidationError):
        raise web.HTTPBadRequest(text="The selected historical version is no longer valid.")
    normalized = json.loads(encoded)
    now = int(time.time())
    new_version = int(current["version"]) + 1
    changed = await db.execute(
        """UPDATE templates SET name=?, description=?, category=?, template_json=?,
                  version=?, updated_at=?
           WHERE template_id=? AND owner_id=? AND visibility='private' AND version=?""",
        (normalized["metadata"]["name"], normalized["metadata"]["description"],
         normalized["metadata"]["category"], encoded, new_version, now,
         template_id, user_id, int(current["version"])),
    )
    if not changed:
        raise web.HTTPConflict(text="Template changed in another session. Reload before restoring.")
    await db.execute(
        "INSERT INTO template_versions(template_id, version, template_json, changelog, created_at) VALUES(?,?,?,?,?)",
        (template_id, new_version, encoded, f"Restored from version {target_version}", now),
    )
    await db.execute(
        """UPDATE template_submissions SET status='rejected',
               review_note='Template changed after submission; submit the updated version again.',
               reviewed_at=? WHERE template_id=? AND status='pending'""",
        (now, template_id),
    )
    return web.json_response({"ok": True, "version": new_version, "restoredFrom": target_version})
