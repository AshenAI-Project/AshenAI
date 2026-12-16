"""Manageable guild configuration endpoints backed by existing AshenAI settings."""
from __future__ import annotations

import secrets

import discord
from aiohttp import web

from bot import dashboard_auth
from core import db, personalities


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
            "keyguard": bool(settings["keyguard"]) if settings else False,
            "autoThread": bool(settings["auto_thread"]) if settings else False,
            "lore": str(lore["text"]) if lore else "",
            "systemPrompt": str(settings["system_prompt"]) if settings and settings["system_prompt"] else "",
            "defaultPersonality": str(settings["default_personality"]) if settings and settings["default_personality"] else "",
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


async def update_settings(request: web.Request) -> web.Response:
    _session, guild = await _write_guild(request)
    try:
        payload = await request.json()
    except (ValueError, web.HTTPException):
        raise web.HTTPBadRequest(text="A valid JSON request is required.")
    if not isinstance(payload, dict) or not payload:
        raise web.HTTPBadRequest(text="At least one setting is required.")
    allowed = {"allowedChannelId", "keyguard", "autoThread", "lore", "systemPrompt", "defaultPersonality"}
    if set(payload) - allowed:
        raise web.HTTPBadRequest(text="Unsupported server setting.")
    await db.execute("INSERT OR IGNORE INTO guild_settings(guild_id) VALUES(?)", (guild.id,))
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
    return web.json_response({"ok": True, "serverId": str(guild.id)})
