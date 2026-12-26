"""Manageable guild configuration endpoints backed by existing AshenAI settings."""
from __future__ import annotations

import json
import secrets
import time

import discord
from aiohttp import web

from bot import dashboard_auth
from core import ai_policy, db, gateway, personalities
from core.templates import TemplateValidationError, encode_template


async def _write_guild(request: web.Request):
    session, guild = await dashboard_auth.authorize_manageable_guild(
        request, request.match_info["guild_id"]
    )
    supplied = request.headers.get("X-CSRF-Token", "")
    if not supplied or not secrets.compare_digest(supplied, str(session["csrf_token"])):
        raise web.HTTPForbidden(text="CSRF validation failed.")
    return session, guild


async def get_settings(request: web.Request) -> web.Response:
    _session, guild = await dashboard_auth.authorize_manageable_guild(
        request, request.match_info["guild_id"]
    )
    settings = await db.fetchone("SELECT * FROM guild_settings WHERE guild_id=?", (guild.id,))
    lore = await db.fetchone("SELECT text FROM guild_lore WHERE guild_id=?", (guild.id,))
    channel_rows = await db.fetchall(
        "SELECT channel_id, text FROM channel_personas WHERE channel_id IN (%s)" %
        (",".join("?" for _ in guild.channels) or "NULL"),
        tuple(channel.id for channel in guild.channels),
    )
    return web.json_response({
        "server": {"id": str(guild.id), "name": guild.name},
        "settings": {
            "allowedChannelId": str(settings["allowed_channel_id"]) if settings and settings["allowed_channel_id"] else None,
            "qotdChannelId": str(settings["qotd_channel_id"]) if settings and settings["qotd_channel_id"] else None,
            "keyguard": bool(settings["keyguard"]) if settings else False,
            "autoThread": bool(settings["auto_thread"]) if settings else False,
            "lore": str(lore["text"]) if lore else "",
            "systemPrompt": str(settings["system_prompt"]) if settings and settings["system_prompt"] else "",
            "defaultPersonality": str(settings["default_personality"]) if settings and settings["default_personality"] else "",
            "aiProvider": str(settings["ai_provider"]) if settings and settings["ai_provider"] else "",
            "aiModel": str(settings["ai_model"]) if settings and settings["ai_model"] else "",
            "allowPersonalFallback": bool(settings["allow_personal_fallback"]) if settings else False,
            "allowGlobalFree": bool(settings["allow_global_free"]) if settings else False,
            "channelPersonas": [
                {"channelId": str(row["channel_id"]), "text": str(row["text"])}
                for row in channel_rows
            ],
        },
        "channels": [
            {"id": str(channel.id), "name": channel.name, "type": str(getattr(channel.type, "name", "unknown"))}
            for channel in guild.channels if isinstance(channel, (discord.TextChannel, discord.VoiceChannel, discord.CategoryChannel))
        ],
    })


def _validate_channel_personas(guild: discord.Guild, raw: object) -> dict[int, str]:
    if not isinstance(raw, list) or len(raw) > 50:
        raise web.HTTPBadRequest(text="Channel personas must be a list of up to 50 entries.")
    normalized: dict[int, str] = {}
    for item in raw:
        if not isinstance(item, dict) or set(item) != {"channelId", "text"}:
            raise web.HTTPBadRequest(text="Each channel persona needs only channelId and text.")
        channel_id = item["channelId"]
        prompt = item["text"]
        if not isinstance(channel_id, str) or not channel_id.isdigit():
            raise web.HTTPBadRequest(text="Channel persona contains an invalid channel ID.")
        channel = guild.get_channel(int(channel_id))
        if channel is None or not isinstance(channel, discord.TextChannel):
            raise web.HTTPBadRequest(text="Channel personas can only target text channels in this server.")
        if not isinstance(prompt, str) or len(prompt) > 1500:
            raise web.HTTPBadRequest(text="Each channel persona must be text under 1,500 characters.")
        if channel.id in normalized:
            raise web.HTTPBadRequest(text="A channel can only have one persona.")
        normalized[channel.id] = prompt.strip()
    return normalized



async def update_settings(request: web.Request) -> web.Response:
    _session, guild = await _write_guild(request)
    try:
        payload = await request.json()
    except (ValueError, web.HTTPException):
        raise web.HTTPBadRequest(text="A valid JSON request is required.")
    if not isinstance(payload, dict) or not payload:
        raise web.HTTPBadRequest(text="At least one setting is required.")
    allowed = {"allowedChannelId", "keyguard", "autoThread", "lore", "systemPrompt", "defaultPersonality", "aiProvider", "aiModel", "allowPersonalFallback", "allowGlobalFree", "channelPersonas", "qotdChannelId"}
    if set(payload) - allowed:
        raise web.HTTPBadRequest(text="Unsupported server setting.")
    normalized_personas = None
    if "channelPersonas" in payload:
        normalized_personas = _validate_channel_personas(guild, payload["channelPersonas"])
    qotd_channel_id = None
    if "qotdChannelId" in payload:
        raw_qotd = payload["qotdChannelId"]
        if raw_qotd not in (None, ""):
            if not isinstance(raw_qotd, str) or not raw_qotd.isdigit():
                raise web.HTTPBadRequest(text="Invalid question-of-the-day channel ID.")
            qotd_channel = guild.get_channel(int(raw_qotd))
            if qotd_channel is None or not isinstance(qotd_channel, discord.TextChannel):
                raise web.HTTPBadRequest(text="Choose a text channel in this server for the question of the day.")
            qotd_channel_id = qotd_channel.id
    await db.execute("INSERT OR IGNORE INTO guild_settings(guild_id) VALUES(?)", (guild.id,))
    if "qotdChannelId" in payload:
        await db.execute(
            "UPDATE guild_settings SET qotd_channel_id=? WHERE guild_id=?",
            (qotd_channel_id, guild.id),
        )
    if "allowedChannelId" in payload:
        raw = payload["allowedChannelId"]
        channel_id = None
        if raw not in (None, ""):
            if not str(raw).isdigit():
                raise web.HTTPBadRequest(text="Invalid channel ID.")
            channel = guild.get_channel(int(raw))
            if channel is None or not isinstance(channel, discord.TextChannel):
                raise web.HTTPBadRequest(text="Choose a text channel in this server.")
            channel_id = channel.id
        await db.execute("UPDATE guild_settings SET allowed_channel_id=? WHERE guild_id=?", (channel_id, guild.id))
    for field, column in (("keyguard", "keyguard"), ("autoThread", "auto_thread")):
        if field in payload:
            if not isinstance(payload[field], bool):
                raise web.HTTPBadRequest(text=f"{field} must be true or false.")
            await db.execute(f"UPDATE guild_settings SET {column}=? WHERE guild_id=?", (int(payload[field]), guild.id))
    if "aiProvider" in payload or "aiModel" in payload:
        provider = payload.get("aiProvider", "")
        model = payload.get("aiModel", "")
        if provider in (None, ""):
            await db.execute(
                "UPDATE guild_settings SET ai_provider=NULL, ai_model=NULL, ai_owner_id=NULL WHERE guild_id=?",
                (guild.id,),
            )
        else:
            if not isinstance(provider, str) or provider not in (*gateway.OPENAI_COMPAT.keys(), "anthropic"):
                raise web.HTTPBadRequest(text="Choose a supported AI provider.")
            if not isinstance(model, str) or not model.strip() or len(model) > 160:
                raise web.HTTPBadRequest(text="Enter a model ID for the selected server provider.")
            current_provider = await db.fetchone(
                "SELECT ai_provider, ai_model, ai_owner_id FROM guild_settings WHERE guild_id=?",
                (guild.id,),
            )
            owner_id = int(_session["discord_user_id"])
            unchanged = (
                current_provider
                and current_provider["ai_provider"] == provider
                and current_provider["ai_model"] == model.strip()
                and int(current_provider["ai_owner_id"] or 0) == owner_id
            )
            if not await ai_policy.model_allowed_for_user(owner_id, provider, model.strip()):
                raise web.HTTPForbidden(
                    text="The key owner has not authorized this exact provider/model. Approve it in /setup or choose a verified Free model."
                )
            if not unchanged:
                key_row = await db.fetchone(
                    "SELECT 1 FROM user_keys WHERE user_id=? AND provider=? AND (last_error IS NULL OR last_error='')",
                    (int(_session["discord_user_id"]), provider),
                )
                if not key_row:
                    raise web.HTTPBadRequest(text="Connect and test your own provider key before assigning or changing this server provider.")
                await db.execute(
                    "UPDATE guild_settings SET ai_provider=?, ai_model=?, ai_owner_id=? WHERE guild_id=?",
                    (provider, model.strip(), owner_id, guild.id),
                )
    for field, column in (("allowPersonalFallback", "allow_personal_fallback"), ("allowGlobalFree", "allow_global_free")):
        if field in payload:
            if not isinstance(payload[field], bool):
                raise web.HTTPBadRequest(text=f"{field} must be true or false.")
            await db.execute(f"UPDATE guild_settings SET {column}=? WHERE guild_id=?", (int(payload[field]), guild.id))
    if "defaultPersonality" in payload:
        personality = payload["defaultPersonality"]
        if not isinstance(personality, str) or personality not in personalities.PRESETS:
            raise web.HTTPBadRequest(text="Choose a supported AshenAI personality preset.")
        await db.execute(
            "UPDATE guild_settings SET default_personality=? WHERE guild_id=?",
            (personality, guild.id),
        )
    if "systemPrompt" in payload:
        prompt = payload["systemPrompt"]
        if not isinstance(prompt, str) or len(prompt) > 6000:
            raise web.HTTPBadRequest(text="Server system prompt must be text under 6,000 characters.")
        await db.execute(
            "UPDATE guild_settings SET system_prompt=? WHERE guild_id=?",
            (prompt, guild.id),
        )
    if "lore" in payload:
        lore = payload["lore"]
        if not isinstance(lore, str) or len(lore) > 1500:
            raise web.HTTPBadRequest(text="Server lore must be text under 1,500 characters.")
        await db.execute(
            """INSERT INTO guild_lore(guild_id, text) VALUES(?,?)
               ON CONFLICT(guild_id) DO UPDATE SET text=excluded.text""",
            (guild.id, lore),
        )
    if normalized_personas is not None:
        text_channel_ids = [channel.id for channel in guild.text_channels]
        if text_channel_ids:
            placeholders = ",".join("?" for _ in text_channel_ids)
            await db.execute(
                f"DELETE FROM channel_personas WHERE channel_id IN ({placeholders})",
                tuple(text_channel_ids),
            )
        for channel_id, prompt in normalized_personas.items():
            await db.execute(
                "INSERT INTO channel_personas(channel_id, text) VALUES(?,?)",
                (channel_id, prompt),
            )
    return web.json_response({"ok": True, "serverId": str(guild.id)})


def _ensure_structure_permissions(guild: discord.Guild, template: dict) -> None:
    roles = template["server"].get("roles", [])
    channels = template["server"].get("channels", [])
    if not roles and not channels:
        return
    me = guild.me
    if me is None:
        raise web.HTTPServiceUnavailable(text="AshenAI's Discord member permissions are not available.")
    perms = me.guild_permissions
    missing = []
    if roles and not perms.manage_roles:
        missing.append("Manage Roles")
    if channels and not perms.manage_channels:
        missing.append("Manage Channels")
    if missing:
        raise web.HTTPForbidden(text="AshenAI needs " + " and ".join(missing) + " permission(s) to install this server structure.")


async def _template_for_user(request: web.Request, user_id: int) -> tuple[str, dict]:
    template_id = request.match_info.get("template_id", "")
    row = await db.fetchone(
        "SELECT owner_id, visibility, template_json FROM templates WHERE template_id=?",
        (template_id,),
    )
    if not row or (row["visibility"] != "published" and int(row["owner_id"]) != user_id):
        raise web.HTTPNotFound(text="Template not found.")
    try:
        config = json.loads(encode_template(json.loads(row["template_json"])))
    except (ValueError, TypeError, TemplateValidationError):
        raise web.HTTPBadRequest(text="This template is no longer valid.")
    return template_id, config


SAFE_ROLE_PERMISSIONS = {
    "view_channel", "send_messages", "read_message_history", "connect",
    "speak", "add_reactions", "embed_links", "attach_files",
    "use_application_commands", "send_messages_in_threads",
}


def _build_structure_plan(guild: discord.Guild, template: dict) -> dict:
    """Build a read-only Discord structure plan. This function never calls Discord APIs."""
    warnings: list[str] = []
    existing_roles = {role.name.casefold() for role in guild.roles}
    roles_to_create = []
    for role_spec in template["server"].get("roles", []):
        name = role_spec["name"]
        if name.casefold() in existing_roles:
            continue
        requested = set(role_spec.get("permissions", []))
        if requested - SAFE_ROLE_PERMISSIONS:
            warnings.append(f"Skipped role {name}: unsafe permissions requested.")
            continue
        roles_to_create.append(role_spec)
        existing_roles.add(name.casefold())

    existing_channel_names = {channel.name.casefold() for channel in guild.channels}
    existing_category_names = {category.name.casefold() for category in guild.categories}
    categories_to_create: list[str] = []
    channels_to_create: list[dict] = []

    for channel_spec in template["server"].get("channels", []):
        name = channel_spec["name"]
        kind = channel_spec.get("type", "text")
        if kind == "category":
            if name.casefold() not in existing_category_names and name.casefold() not in existing_channel_names:
                categories_to_create.append(name)
                existing_category_names.add(name.casefold())
                existing_channel_names.add(name.casefold())
            continue

        category_name = (channel_spec.get("category") or "").strip()
        if category_name and category_name.casefold() not in existing_category_names:
            if category_name.casefold() not in existing_channel_names:
                categories_to_create.append(category_name)
                existing_category_names.add(category_name.casefold())
                existing_channel_names.add(category_name.casefold())

        if name.casefold() in existing_channel_names:
            continue
        channels_to_create.append(channel_spec)
        existing_channel_names.add(name.casefold())

    matching_personas = 0
    skipped_personas = 0
    for channel_id in template["ai"].get("channelPersonas", {}):
        channel = guild.get_channel(int(channel_id))
        if isinstance(channel, discord.TextChannel):
            matching_personas += 1
        else:
            skipped_personas += 1
    if skipped_personas:
        warnings.append(
            f"{skipped_personas} channel persona(s) reference channel IDs not found in this server and will be skipped."
        )
    if template["ai"].get("features"):
        warnings.append("Feature toggles are not changed by this installer; configure supported features separately.")
    if template["ai"].get("provider") or template["ai"].get("model"):
        warnings.append("Provider/model values are hints only; personal credentials remain unchanged.")
    if roles_to_create or channels_to_create or categories_to_create:
        warnings.append("Only missing roles, categories and channels will be created. Existing objects are preserved.")

    return {
        "rolesToCreate": roles_to_create,
        "categoriesToCreate": categories_to_create,
        "channelsToCreate": channels_to_create,
        "matchingPersonas": matching_personas,
        "warnings": warnings,
    }


async def preview_template_ai(request: web.Request) -> web.Response:
    """Return a read-only installation plan; never mutate Discord or the database."""
    session, guild = await _write_guild(request)
    template_id, template = await _template_for_user(request, int(session["discord_user_id"]))
    _ensure_structure_permissions(guild, template)
    personality = template["ai"].get("personality", "friendly")
    if personality not in personalities.PRESETS:
        raise web.HTTPBadRequest(text="This template uses an unsupported personality preset.")
    plan = _build_structure_plan(guild, template)
    return web.json_response({
        "templateId": template_id,
        "server": {"id": str(guild.id), "name": guild.name},
        "willApply": {
            "defaultPersonality": personality,
            "systemPrompt": bool(template["ai"].get("systemPrompt")),
            "lore": bool(template["ai"].get("lore")),
            "channelPersonas": plan["matchingPersonas"],
            "rolesToCreate": [item["name"] for item in plan["rolesToCreate"]],
            "categoriesToCreate": plan["categoriesToCreate"],
            "channelsToCreate": [item["name"] for item in plan["channelsToCreate"]],
        },
        "warnings": plan["warnings"],
        "requiresConfirmation": True,
    })


async def apply_template_ai(request: web.Request) -> web.Response:
    session, guild = await _write_guild(request)
    user_id = int(session["discord_user_id"])
    try:
        payload = await request.json()
    except (ValueError, web.HTTPException):
        raise web.HTTPBadRequest(text="A valid JSON request is required.")
    if not isinstance(payload, dict) or payload.get("confirm") is not True:
        raise web.HTTPBadRequest(text="Explicit confirmation is required before applying template settings.")
    template_id, template = await _template_for_user(request, user_id)
    _ensure_structure_permissions(guild, template)
    plan = _build_structure_plan(guild, template)
    ai = template["ai"]
    personality = ai.get("personality", "friendly")
    if personality not in personalities.PRESETS:
        raise web.HTTPBadRequest(text="This template uses an unsupported personality preset.")
    old_settings = await db.fetchone(
        "SELECT allowed_channel_id, keyguard, auto_thread, default_personality, system_prompt, ai_provider, ai_model, ai_owner_id, allow_personal_fallback, allow_global_free FROM guild_settings WHERE guild_id=?",
        (guild.id,),
    )
    old_lore = await db.fetchone("SELECT text FROM guild_lore WHERE guild_id=?", (guild.id,))
    applicable_personas = {}
    skipped_personas = 0
    for channel_id, prompt in ai.get("channelPersonas", {}).items():
        channel = guild.get_channel(int(channel_id))
        if isinstance(channel, discord.TextChannel):
            applicable_personas[int(channel_id)] = prompt
        else:
            skipped_personas += 1
    old_personas = {}
    if applicable_personas:
        placeholders = ",".join("?" for _ in applicable_personas)
        rows = await db.fetchall(
            f"SELECT channel_id, text FROM channel_personas WHERE channel_id IN ({placeholders})",
            tuple(applicable_personas),
        )
        old_personas = {str(row["channel_id"]): row["text"] for row in rows}
    snapshot = {
        "settingsExisted": old_settings is not None,
        "settings": dict(old_settings) if old_settings else None,
        "lore": old_lore["text"] if old_lore else None,
        "personas": old_personas,
        "personaChannelIds": [str(value) for value in applicable_personas],
        "createdRoleIds": [],
        "createdCategoryIds": [],
        "createdChannelIds": [],
        "status": "applying",
    }
    installation_id = secrets.token_urlsafe(12)
    now = int(time.time())
    await db.execute(
        """INSERT INTO template_installations(
               installation_id, guild_id, installed_by, template_id, snapshot_json, created_at
           ) VALUES(?,?,?,?,?,?)""",
        (installation_id, guild.id, user_id, template_id, json.dumps(snapshot, separators=(",", ":")), now),
    )
    await db.execute("INSERT OR IGNORE INTO guild_settings(guild_id) VALUES(?)", (guild.id,))
    await db.execute(
        "UPDATE guild_settings SET default_personality=?, system_prompt=? WHERE guild_id=?",
        (personality, ai.get("systemPrompt", ""), guild.id),
    )
    lore = ai.get("lore", "")
    await db.execute(
        """INSERT INTO guild_lore(guild_id, text) VALUES(?,?)
           ON CONFLICT(guild_id) DO UPDATE SET text=excluded.text""",
        (guild.id, lore),
    )
    for channel_id, prompt in applicable_personas.items():
        await db.execute(
            """INSERT INTO channel_personas(channel_id, text) VALUES(?,?)
               ON CONFLICT(channel_id) DO UPDATE SET text=excluded.text""",
            (channel_id, prompt),
        )
    warnings = list(plan["warnings"])
    category_map = {category.name.casefold(): category for category in guild.categories}

    snapshot_has_unpersisted_resource = False

    async def persist_created(field: str, resource) -> None:
        nonlocal snapshot_has_unpersisted_resource
        snapshot[field].append(str(resource.id))
        try:
            await db.execute(
                "UPDATE template_installations SET snapshot_json=? WHERE installation_id=?",
                (json.dumps(snapshot, separators=(",", ":")), installation_id),
            )
        except Exception:
            try:
                await resource.delete(reason=f"AshenAI template {installation_id} snapshot persistence failed")
            except Exception:
                # Keep the resource ID in the in-memory snapshot. The outer
                # partial-installation handler gets one more chance to persist
                # it so installation history can still roll it back.
                snapshot_has_unpersisted_resource = True
                raise
            else:
                snapshot[field].pop()
            raise

    try:
        for role_spec in plan["rolesToCreate"]:
            requested = set(role_spec.get("permissions", []))
            role_permissions = discord.Permissions.none()
            for permission_name in requested:
                setattr(role_permissions, permission_name, True)
            colour = discord.Colour(int((role_spec.get("color") or "#5865F2").lstrip("#"), 16))
            created_role = await guild.create_role(
                name=role_spec["name"],
                colour=colour,
                permissions=role_permissions,
                reason=f"AshenAI template {template_id} installed by {user_id}",
            )
            await persist_created("createdRoleIds", created_role)

        for category_name in plan["categoriesToCreate"]:
            created_category = await guild.create_category(
                category_name,
                reason=f"AshenAI template {template_id} installed by {user_id}",
            )
            await persist_created("createdCategoryIds", created_category)
            category_map[category_name.casefold()] = created_category

        for channel_spec in plan["channelsToCreate"]:
            category_name = (channel_spec.get("category") or "").strip()
            category = category_map.get(category_name.casefold()) if category_name else None
            if channel_spec["type"] == "text":
                created_channel = await guild.create_text_channel(
                    channel_spec["name"],
                    category=category,
                    topic=channel_spec.get("topic") or None,
                    reason=f"AshenAI template {template_id} installed by {user_id}",
                )
            elif channel_spec["type"] == "voice":
                created_channel = await guild.create_voice_channel(
                    channel_spec["name"],
                    category=category,
                    reason=f"AshenAI template {template_id} installed by {user_id}",
                )
            else:
                continue
            await persist_created("createdChannelIds", created_channel)
        snapshot["status"] = "applied"
        await db.execute(
            "UPDATE template_installations SET snapshot_json=? WHERE installation_id=?",
            (json.dumps(snapshot, separators=(",", ":")), installation_id),
        )
    except Exception as exc:
        snapshot["status"] = "partial"
        rollback_available = True
        try:
            await db.execute(
                "UPDATE template_installations SET snapshot_json=? WHERE installation_id=?",
                (json.dumps(snapshot, separators=(",", ":")), installation_id),
            )
        except Exception:
            # If a resource could not be deleted after its ID failed to persist,
            # do not promise that the database-backed rollback can find it.
            rollback_available = not snapshot_has_unpersisted_resource
        return web.json_response({
            "ok": False,
            "error": "partial_installation",
            "message": (
                "Discord installation stopped after a partial failure. Use installation history to roll back created resources."
                if rollback_available else
                "Discord installation stopped after a partial failure and its rollback snapshot could not be saved. Manually remove the listed resources."
            ),
            "installationId": installation_id,
            "created": {"roleIds": snapshot["createdRoleIds"], "categoryIds": snapshot["createdCategoryIds"], "channelIds": snapshot["createdChannelIds"]},
            "rollbackAvailable": rollback_available,
            "manualCleanupRequired": not rollback_available,
        }, status=502)

    if ai.get("features"):
        warnings.append("Feature toggles were not changed; each feature must be configured through its supported AshenAI settings.")
    if ai.get("provider") or ai.get("model"):
        warnings.append("Provider/model preferences are template hints only; your personal provider credentials were not changed.")
    return web.json_response({
        "ok": True, "installationId": installation_id,
        "applied": ["defaultPersonality", "systemPrompt", "lore"] + (["channelPersonas"] if applicable_personas else []) + (["roles"] if snapshot["createdRoleIds"] else []) + (["categories"] if snapshot["createdCategoryIds"] else []) + (["channels"] if snapshot["createdChannelIds"] else []),
        "created": {"roleIds": snapshot["createdRoleIds"], "categoryIds": snapshot["createdCategoryIds"], "channelIds": snapshot["createdChannelIds"]},
        "warnings": warnings,
        "rollbackAvailable": True,
    })


async def rollback_template_ai(request: web.Request) -> web.Response:
    session, guild = await _write_guild(request)
    installation_id = request.match_info.get("installation_id", "")
    row = await db.fetchone(
        """SELECT snapshot_json, rolled_back_at FROM template_installations
           WHERE installation_id=? AND guild_id=?""",
        (installation_id, guild.id),
    )
    if not row or row["rolled_back_at"] is not None:
        raise web.HTTPNotFound(text="Active template installation not found.")
    snapshot = json.loads(row["snapshot_json"])
    # Remove only resources created by this installation, in reverse order.
    # Discord deletion failures abort rollback rather than claiming success.
    for channel_id in reversed(snapshot.get("createdChannelIds", [])):
        channel = guild.get_channel(int(channel_id))
        if channel is not None:
            await channel.delete(reason=f"AshenAI template rollback {installation_id}")
    for category_id in reversed(snapshot.get("createdCategoryIds", [])):
        category = guild.get_channel(int(category_id))
        if category is not None:
            await category.delete(reason=f"AshenAI template rollback {installation_id}")
    for role_id in reversed(snapshot.get("createdRoleIds", [])):
        role = guild.get_role(int(role_id))
        if role is not None:
            await role.delete(reason=f"AshenAI template rollback {installation_id}")
    old = snapshot.get("settings")
    await db.execute("INSERT OR IGNORE INTO guild_settings(guild_id) VALUES(?)", (guild.id,))
    if old:
        await db.execute(
            """UPDATE guild_settings SET allowed_channel_id=?, keyguard=?, auto_thread=?,
                   default_personality=?, system_prompt=?, ai_provider=?, ai_model=?, ai_owner_id=?,
                   allow_personal_fallback=?, allow_global_free=? WHERE guild_id=?""",
            (old.get("allowed_channel_id"), old.get("keyguard", 0), old.get("auto_thread", 0),
             old.get("default_personality"), old.get("system_prompt"), old.get("ai_provider"),
             old.get("ai_model"), old.get("ai_owner_id"), old.get("allow_personal_fallback", 0),
             old.get("allow_global_free", 0), guild.id),
        )
    else:
        await db.execute(
            """UPDATE guild_settings SET allowed_channel_id=NULL, keyguard=0, auto_thread=0,
                   default_personality=NULL, system_prompt=NULL, ai_provider=NULL, ai_model=NULL, ai_owner_id=NULL,
                   allow_personal_fallback=0, allow_global_free=0 WHERE guild_id=?""",
            (guild.id,),
        )
    if snapshot.get("lore") is None:
        await db.execute("DELETE FROM guild_lore WHERE guild_id=?", (guild.id,))
    else:
        await db.execute(
            """INSERT INTO guild_lore(guild_id, text) VALUES(?,?)
               ON CONFLICT(guild_id) DO UPDATE SET text=excluded.text""",
            (guild.id, snapshot["lore"]),
        )
    for channel_id in snapshot.get("personaChannelIds", []):
        old_prompt = snapshot.get("personas", {}).get(str(channel_id))
        if old_prompt is None:
            await db.execute("DELETE FROM channel_personas WHERE channel_id=?", (int(channel_id),))
        else:
            await db.execute(
                """INSERT INTO channel_personas(channel_id, text) VALUES(?,?)
                   ON CONFLICT(channel_id) DO UPDATE SET text=excluded.text""",
                (int(channel_id), old_prompt),
            )
    snapshot["status"] = "rolled_back"
    await db.execute(
        "UPDATE template_installations SET snapshot_json=?, rolled_back_at=? WHERE installation_id=? AND guild_id=?",
        (json.dumps(snapshot, separators=(",", ":")), int(time.time()), installation_id, guild.id),
    )
    return web.json_response({"ok": True, "rolledBack": True})


async def list_template_installations(request: web.Request) -> web.Response:
    _session, guild = await dashboard_auth.authorize_manageable_guild(
        request, request.match_info["guild_id"]
    )
    rows = await db.fetchall(
        """SELECT installation_id, template_id, snapshot_json, created_at, rolled_back_at
           FROM template_installations WHERE guild_id=? ORDER BY created_at DESC LIMIT 20""",
        (guild.id,),
    )
    return web.json_response({"installations": [
        {"id": row["installation_id"], "templateId": row["template_id"],
         "createdAt": int(row["created_at"]), "status": json.loads(row["snapshot_json"]).get("status", "applied"), "rolledBack": row["rolled_back_at"] is not None}
        for row in rows
    ]})
