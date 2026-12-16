"""Authenticated personal template API endpoints."""
from __future__ import annotations

import asyncio
import html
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
                  t.version, t.created_at, t.updated_at, t.remixed_from, COALESCE(s.status, '') AS submission_status,
                  COALESCE((SELECT AVG(r.rating) FROM template_reviews r WHERE r.template_id=t.template_id), 0) AS rating_average,
                  (SELECT COUNT(*) FROM template_reviews r WHERE r.template_id=t.template_id) AS rating_count,
                  (SELECT COUNT(*) FROM template_favorites f WHERE f.template_id=t.template_id) AS favorite_count,
                  EXISTS(SELECT 1 FROM template_favorites f WHERE f.template_id=t.template_id AND f.user_id=?) AS is_favorited
           FROM templates t
           LEFT JOIN template_submissions s ON s.template_id=t.template_id
           WHERE t.visibility='published' OR t.owner_id=?
           ORDER BY CASE WHEN t.visibility='published' THEN 0 ELSE 1 END, t.updated_at DESC
           LIMIT 100""",
        (user_id, user_id),
    )
    return web.json_response({"templates": [
        {
            "id": row["template_id"], "ownerId": str(row["owner_id"]),
            "name": row["name"], "description": row["description"],
            "category": row["category"], "visibility": row["visibility"],
            "version": int(row["version"]), "createdAt": int(row["created_at"]),
            "updatedAt": int(row["updated_at"]), "remixedFrom": row["remixed_from"] if "remixed_from" in row.keys() else None, "submissionStatus": str(row["submission_status"] or ""),
            "ratingAverage": round(float(row["rating_average"] or 0), 2),
            "ratingCount": int(row["rating_count"] or 0),
            "favoriteCount": int(row["favorite_count"] or 0),
            "isFavorited": bool(row["is_favorited"]),
        } for row in rows
    ]})

async def create_template(request: web.Request) -> web.Response:
    session = await _write_session(request)
    try:
        payload = await request.json()
        if not isinstance(payload, dict) or set(payload) - {"template", "remixOf", "changelog"}:
            raise web.HTTPBadRequest(text="Provide a template and optional remix attribution.")
        encoded = encode_template(payload.get("template"))
    except (json.JSONDecodeError, AttributeError, TypeError):
        raise web.HTTPBadRequest(text="A valid template JSON object is required.")
    except TemplateValidationError as exc:
        raise web.HTTPBadRequest(text=str(exc))
    user_id = int(session["discord_user_id"])
    remix_of = payload.get("remixOf")
    source = None
    if remix_of is not None:
        if not isinstance(remix_of, str) or not remix_of or len(remix_of) > 128:
            raise web.HTTPBadRequest(text="Invalid remix source.")
        source = await db.fetchone(
            "SELECT template_id, owner_id, name FROM templates WHERE template_id=? AND visibility='published'",
            (remix_of,),
        )
        if not source:
            raise web.HTTPNotFound(text="The published source template for this remix was not found.")
        if int(source["owner_id"]) == user_id:
            raise web.HTTPBadRequest(text="You cannot create a community remix of your own template.")
    normalized = json.loads(encoded)
    now = int(time.time())
    template_id = secrets.token_urlsafe(12)
    metadata = normalized["metadata"]
    await db.execute(
        """INSERT INTO templates(template_id, owner_id, name, description, category,
               visibility, version, template_json, created_at, updated_at, remixed_from)
           VALUES(?,?,?,?,?,'private',1,?,?,?,?)""",
        (template_id, user_id, metadata["name"], metadata["description"],
         metadata["category"], encoded, now, now, remix_of),
    )
    if source:
        await db.execute(
            """INSERT INTO template_notifications(
                   recipient_id, actor_id, template_id, source_template_id,
                   notification_type, message, created_at
               ) VALUES(?,?,?,?, 'remix', ?, ?)""",
            (int(source["owner_id"]), user_id, template_id, remix_of,
             f'Your template "{source["name"]}" was remixed.', now),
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
                  version, template_json, created_at, updated_at, remixed_from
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
        "remixedFrom": row["remixed_from"],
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
    elif host in {"xenon.bot", "www.xenon.bot"} and len(parts) == 2 and parts[0] == "templates":
        # Xenon detail URLs expose the underlying public Discord template code.
        code = parts[1]
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", code):
        raise web.HTTPBadRequest(text="Use a direct discord.new template link. Gallery pages must link to a Discord template first.")
    return code


def _discordtemplates_page_id(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = urlsplit(value.strip())
        port = parsed.port
    except ValueError:
        return None
    if parsed.scheme != "https" or parsed.username or parsed.password or port is not None:
        return None
    if (parsed.hostname or "").lower() not in {"discordtemplates.me", "www.discordtemplates.me"}:
        return None
    match = re.fullmatch(r"/templates/([0-9]{1,24})/?", parsed.path)
    return match.group(1) if match else None


def _extract_discord_template_code(page: str) -> str:
    decoded = html.unescape(page)
    match = re.search(
        r"https?://(?:www\.)?discord\.new/([A-Za-z0-9_-]{1,64})",
        decoded,
        re.IGNORECASE,
    )
    if not match:
        raise web.HTTPBadRequest(
            text="This DiscordTemplates.me page does not expose a direct public Discord template link."
        )
    return match.group(1)


async def import_discord_template(request: web.Request) -> web.Response:
    session = await _write_session(request)
    try:
        payload = await request.json()
    except (json.JSONDecodeError, ValueError, web.HTTPException):
        raise web.HTTPBadRequest(text="A valid JSON request is required.")
    if not isinstance(payload, dict) or set(payload) - {"url", "code"}:
        raise web.HTTPBadRequest(text="Provide only a Discord template URL, gallery detail URL or code.")
    supplied = payload.get("url") or payload.get("code")
    gallery_id = _discordtemplates_page_id(supplied)
    source_type = "discord"
    if gallery_id:
        gallery_url = f"https://discordtemplates.me/templates/{gallery_id}"
        timeout = aiohttp.ClientTimeout(total=12)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as client:
                async with client.get(
                    gallery_url,
                    headers={"Accept": "text/html", "User-Agent": "AshenAI-Community-Builder/1.0"},
                    allow_redirects=False,
                ) as response:
                    if response.status == 404:
                        raise web.HTTPNotFound(text="DiscordTemplates.me template page was not found.")
                    if response.status == 429:
                        raise web.HTTPServiceUnavailable(text="DiscordTemplates.me is rate limiting imports. Try again later.")
                    if response.status != 200:
                        raise web.HTTPBadGateway(text=f"DiscordTemplates.me lookup failed (HTTP {response.status}).")
                    raw = await response.content.read(512 * 1024 + 1)
                    if len(raw) > 512 * 1024:
                        raise web.HTTPRequestEntityTooLarge(max_size=512 * 1024, actual_size=len(raw))
                    page = raw.decode("utf-8", errors="replace")
            code = _extract_discord_template_code(page)
            source_type = "discordtemplates"
        except web.HTTPException:
            raise
        except (aiohttp.ClientError, asyncio.TimeoutError):
            raise web.HTTPGatewayTimeout(text="DiscordTemplates.me lookup timed out. Try again later.")
    else:
        code = _discord_template_code(supplied)
        if isinstance(supplied, str) and "xenon.bot" in supplied.lower():
            source_type = "xenon"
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
        "source": {"type": source_type, "code": code, "galleryId": gallery_id},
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


async def _published_template(template_id: str):
    row = await db.fetchone(
        "SELECT template_id, owner_id, visibility FROM templates WHERE template_id=?",
        (template_id,),
    )
    if not row or row["visibility"] != "published":
        raise web.HTTPNotFound(text="Published template not found.")
    return row


async def list_template_reviews(request: web.Request) -> web.Response:
    session = await _session(request)
    template_id = request.match_info["template_id"]
    template = await db.fetchone(
        "SELECT owner_id, visibility FROM templates WHERE template_id=?",
        (template_id,),
    )
    if not template or (template["visibility"] != "published" and int(template["owner_id"]) != int(session["discord_user_id"])):
        raise web.HTTPNotFound(text="Template not found.")
    rows = await db.fetchall(
        """SELECT rating, review_text, created_at, updated_at
           FROM template_reviews WHERE template_id=?
           ORDER BY updated_at DESC LIMIT 50""",
        (template_id,),
    )
    return web.json_response({"reviews": [
        {"rating": int(row["rating"]), "text": row["review_text"],
         "createdAt": int(row["created_at"]), "updatedAt": int(row["updated_at"])}
        for row in rows
    ]})


async def save_template_review(request: web.Request) -> web.Response:
    session = await _write_session(request)
    template_id = request.match_info["template_id"]
    template = await _published_template(template_id)
    user_id = int(session["discord_user_id"])
    if int(template["owner_id"]) == user_id:
        raise web.HTTPForbidden(text="You cannot review your own template.")
    try:
        payload = await request.json()
    except (json.JSONDecodeError, ValueError, web.HTTPException):
        raise web.HTTPBadRequest(text="A valid JSON request is required.")
    if not isinstance(payload, dict) or set(payload) - {"rating", "text"}:
        raise web.HTTPBadRequest(text="Provide a rating and optional review text.")
    rating = payload.get("rating")
    review_text = payload.get("text", "")
    if isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 5:
        raise web.HTTPBadRequest(text="Rating must be an integer from 1 to 5.")
    if not isinstance(review_text, str) or len(review_text) > 1000:
        raise web.HTTPBadRequest(text="Review text must be under 1,000 characters.")
    now = int(time.time())
    await db.execute(
        """INSERT INTO template_reviews(template_id,user_id,rating,review_text,created_at,updated_at)
           VALUES(?,?,?,?,?,?)
           ON CONFLICT(template_id,user_id) DO UPDATE SET
             rating=excluded.rating, review_text=excluded.review_text, updated_at=excluded.updated_at""",
        (template_id, user_id, rating, review_text.strip(), now, now),
    )
    return web.json_response({"ok": True, "rating": rating, "updatedAt": now})


async def favorite_template(request: web.Request) -> web.Response:
    session = await _write_session(request)
    template_id = request.match_info["template_id"]
    await _published_template(template_id)
    user_id = int(session["discord_user_id"])
    await db.execute(
        "INSERT OR IGNORE INTO template_favorites(template_id,user_id,created_at) VALUES(?,?,?)",
        (template_id, user_id, int(time.time())),
    )
    return web.json_response({"ok": True, "favorited": True})


async def unfavorite_template(request: web.Request) -> web.Response:
    session = await _write_session(request)
    template_id = request.match_info["template_id"]
    await _published_template(template_id)
    await db.execute(
        "DELETE FROM template_favorites WHERE template_id=? AND user_id=?",
        (template_id, int(session["discord_user_id"])),
    )
    return web.json_response({"ok": True, "favorited": False})


async def report_template(request: web.Request) -> web.Response:
    session = await _write_session(request)
    template_id = request.match_info["template_id"]
    template = await _published_template(template_id)
    user_id = int(session["discord_user_id"])
    if int(template["owner_id"]) == user_id:
        raise web.HTTPForbidden(text="You cannot report your own template.")
    try:
        payload = await request.json()
    except (json.JSONDecodeError, ValueError, web.HTTPException):
        raise web.HTTPBadRequest(text="A valid JSON request is required.")
    if not isinstance(payload, dict) or set(payload) - {"reason", "details"}:
        raise web.HTTPBadRequest(text="Provide a report reason and optional details.")
    reason = payload.get("reason")
    details = payload.get("details", "")
    if reason not in {"spam", "unsafe", "impersonation", "harassment", "other"}:
        raise web.HTTPBadRequest(text="Choose a valid report reason.")
    if not isinstance(details, str) or len(details) > 500:
        raise web.HTTPBadRequest(text="Report details must be under 500 characters.")
    now = int(time.time())
    await db.execute(
        """INSERT INTO template_reports(template_id,reporter_id,reason,details,status,created_at)
           VALUES(?,?,?,?,'pending',?)
           ON CONFLICT(template_id,reporter_id) DO UPDATE SET
             reason=excluded.reason, details=excluded.details, status='pending',
             created_at=excluded.created_at, reviewed_by=NULL, reviewed_at=NULL""",
        (template_id, user_id, reason, details.strip(), now),
    )
    return web.json_response({"ok": True, "status": "pending"})


async def list_template_reports(request: web.Request) -> web.Response:
    session = await _session(request)
    owner_id = int(config.OWNER_ID or 0)
    if owner_id <= 0 or int(session["discord_user_id"]) != owner_id:
        raise web.HTTPForbidden(text="Owner access is required.")
    rows = await db.fetchall(
        """SELECT r.report_id, r.template_id, r.reporter_id, r.reason, r.details, r.created_at,
                  t.name AS template_name, t.owner_id AS template_owner
           FROM template_reports r JOIN templates t ON t.template_id=r.template_id
           WHERE r.status='pending' ORDER BY r.created_at ASC LIMIT 100"""
    )
    return web.json_response({"reports": [
        {"id": int(row["report_id"]), "templateId": row["template_id"],
         "templateName": row["template_name"], "templateOwnerId": str(row["template_owner"]),
         "reporterId": str(row["reporter_id"]), "reason": row["reason"],
         "details": row["details"], "createdAt": int(row["created_at"])}
        for row in rows
    ]})


async def review_template_report(request: web.Request) -> web.Response:
    session = await _owner_session(request)
    try:
        payload = await request.json()
    except (json.JSONDecodeError, ValueError, web.HTTPException):
        raise web.HTTPBadRequest(text="A valid JSON request is required.")
    if not isinstance(payload, dict) or set(payload) - {"action"}:
        raise web.HTTPBadRequest(text="Provide a report action.")
    action = payload.get("action")
    if action not in {"dismiss", "hide"}:
        raise web.HTTPBadRequest(text="Report action must be dismiss or hide.")
    try:
        report_id = int(request.match_info["report_id"])
    except (TypeError, ValueError):
        raise web.HTTPBadRequest(text="Invalid report ID.")
    row = await db.fetchone(
        "SELECT template_id FROM template_reports WHERE report_id=? AND status='pending'",
        (report_id,),
    )
    if not row:
        raise web.HTTPNotFound(text="Pending report not found.")
    now = int(time.time())
    status = "dismissed" if action == "dismiss" else "hidden"
    if action == "hide":
        await db.execute(
            "UPDATE templates SET visibility='private', updated_at=? WHERE template_id=?",
            (now, row["template_id"]),
        )
    await db.execute(
        "UPDATE template_reports SET status=?, reviewed_by=?, reviewed_at=? WHERE report_id=? AND status='pending'",
        (status, int(session["discord_user_id"]), now, report_id),
    )
    return web.json_response({"ok": True, "status": status})


async def list_template_notifications(request: web.Request) -> web.Response:
    session = await _session(request)
    user_id = int(session["discord_user_id"])
    rows = await db.fetchall(
        """SELECT notification_id, actor_id, template_id, source_template_id,
                  notification_type, message, created_at, read_at
           FROM template_notifications WHERE recipient_id=?
           ORDER BY created_at DESC LIMIT 50""",
        (user_id,),
    )
    return web.json_response({"notifications": [
        {"id": int(row["notification_id"]), "actorId": str(row["actor_id"]),
         "templateId": row["template_id"], "sourceTemplateId": row["source_template_id"],
         "type": row["notification_type"], "message": row["message"],
         "createdAt": int(row["created_at"]), "read": row["read_at"] is not None}
        for row in rows
    ]})


async def mark_template_notification_read(request: web.Request) -> web.Response:
    session = await _write_session(request)
    try:
        notification_id = int(request.match_info["notification_id"])
    except (TypeError, ValueError):
        raise web.HTTPBadRequest(text="Invalid notification ID.")
    result = await db.execute(
        "UPDATE template_notifications SET read_at=? WHERE notification_id=? AND recipient_id=?",
        (int(time.time()), notification_id, int(session["discord_user_id"])),
    )
    if not result:
        raise web.HTTPNotFound(text="Notification not found.")
    return web.json_response({"ok": True})
