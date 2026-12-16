"""AshenAI native template schema and strict validation helpers.

Templates are declarative JSON only. This module never evaluates imported code,
HTML, scripts, URLs, or executable payloads.
"""
from __future__ import annotations

import json
import re
from typing import Any

import discord

SCHEMA_VERSION = 1
MAX_TEMPLATE_BYTES = 96 * 1024
MAX_CHANNELS = 100
MAX_ROLES = 50
MAX_TAGS = 12
_SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{1,47}$")


class TemplateValidationError(ValueError):
    """Raised when a template does not match the supported native schema."""


def _text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    if value is None and not required:
        return ""
    if not isinstance(value, str):
        raise TemplateValidationError(f"{field} must be text.")
    value = value.strip()
    if required and not value:
        raise TemplateValidationError(f"{field} is required.")
    if len(value) > limit:
        raise TemplateValidationError(f"{field} exceeds {limit} characters.")
    return value


def _object(value: Any, field: str) -> dict:
    if not isinstance(value, dict):
        raise TemplateValidationError(f"{field} must be an object.")
    return value


def validate_template(value: Any) -> dict:
    """Validate and normalize an AshenAI declarative template."""
    root = _object(value, "template")
    if set(root) - {"schemaVersion", "metadata", "server", "ai"}:
        raise TemplateValidationError("Template contains unsupported top-level fields.")
    if root.get("schemaVersion", SCHEMA_VERSION) != SCHEMA_VERSION:
        raise TemplateValidationError("Unsupported template schema version.")

    metadata = _object(root.get("metadata", {}), "metadata")
    allowed_meta = {"name", "description", "category", "tags"}
    if set(metadata) - allowed_meta:
        raise TemplateValidationError("Metadata contains unsupported fields.")
    name = _text(metadata.get("name"), "name", 80, required=True)
    description = _text(metadata.get("description", ""), "description", 500)
    category = _text(metadata.get("category", "custom"), "category", 40).lower() or "custom"
    tags = metadata.get("tags", [])
    if not isinstance(tags, list) or len(tags) > MAX_TAGS:
        raise TemplateValidationError(f"tags must be a list of at most {MAX_TAGS} items.")
    clean_tags = []
    for tag in tags:
        tag = _text(tag, "tag", 24, required=True).lower()
        if not re.fullmatch(r"[a-z0-9 -]+", tag):
            raise TemplateValidationError("Tags may contain only letters, numbers, spaces and hyphens.")
        if tag not in clean_tags:
            clean_tags.append(tag)

    server = _object(root.get("server", {}), "server")
    if set(server) - {"roles", "channels"}:
        raise TemplateValidationError("Server structure contains unsupported fields.")
    roles = server.get("roles", [])
    channels = server.get("channels", [])
    if not isinstance(roles, list) or len(roles) > MAX_ROLES:
        raise TemplateValidationError(f"roles must be a list of at most {MAX_ROLES} items.")
    if not isinstance(channels, list) or len(channels) > MAX_CHANNELS:
        raise TemplateValidationError(f"channels must be a list of at most {MAX_CHANNELS} items.")

    clean_roles = []
    for index, role in enumerate(roles):
        role = _object(role, f"roles[{index}]")
        if set(role) - {"name", "color", "permissions"}:
            raise TemplateValidationError("Role contains unsupported fields.")
        color = role.get("color")
        if color is not None and (not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color)):
            raise TemplateValidationError("Role color must be a #RRGGBB value.")
        permissions = role.get("permissions", [])
        if not isinstance(permissions, list) or len(permissions) > 30:
            raise TemplateValidationError("Role permissions must be a short list.")
        clean_roles.append({
            "name": _text(role.get("name"), "role name", 100, required=True),
            "color": color.lower() if color else None,
            "permissions": [_text(p, "permission", 48, required=True) for p in permissions],
        })

    clean_channels = []
    for index, channel in enumerate(channels):
        channel = _object(channel, f"channels[{index}]")
        if set(channel) - {"name", "type", "category", "topic"}:
            raise TemplateValidationError("Channel contains unsupported fields.")
        kind = channel.get("type", "text")
        if kind not in {"text", "voice", "category"}:
            raise TemplateValidationError("Channel type must be text, voice or category.")
        clean_channels.append({
            "name": _text(channel.get("name"), "channel name", 100, required=True),
            "type": kind,
            "category": _text(channel.get("category", ""), "channel category", 100),
            "topic": _text(channel.get("topic", ""), "channel topic", 1024),
        })

    ai = _object(root.get("ai", {}), "ai")
    allowed_ai = {"personality", "systemPrompt", "lore", "channelPersonas", "features", "provider", "model"}
    if set(ai) - allowed_ai:
        raise TemplateValidationError("AI configuration contains unsupported fields.")
    personas = ai.get("channelPersonas", {})
    features = ai.get("features", {})
    if not isinstance(personas, dict) or len(personas) > 100:
        raise TemplateValidationError("channelPersonas must be an object with at most 100 entries.")
    if not isinstance(features, dict) or len(features) > 40:
        raise TemplateValidationError("features must be an object.")
    if any(not isinstance(k, str) or not _SLUG.fullmatch(k) for k in features):
        raise TemplateValidationError("Feature names must be safe identifiers.")
    if any(not isinstance(v, bool) for v in features.values()):
        raise TemplateValidationError("Feature values must be booleans.")
    clean_personas = {}
    for key, prompt in personas.items():
        if not isinstance(key, str) or not key.isdigit():
            raise TemplateValidationError("Channel persona keys must be numeric Discord channel IDs.")
        clean_personas[key] = _text(prompt, "channel persona", 1500)
    clean_ai = {
        "personality": _text(ai.get("personality", "friendly"), "personality", 40),
        "systemPrompt": _text(ai.get("systemPrompt", ""), "systemPrompt", 6000),
        "lore": _text(ai.get("lore", ""), "lore", 1500),
        "channelPersonas": clean_personas,
        "features": features,
        # Preferences are hints only; imports never carry credentials.
        "provider": _text(ai.get("provider", ""), "provider", 48),
        "model": _text(ai.get("model", ""), "model", 120),
    }
    normalized = {
        "schemaVersion": SCHEMA_VERSION,
        "metadata": {"name": name, "description": description, "category": category, "tags": clean_tags},
        "server": {"roles": clean_roles, "channels": clean_channels},
        "ai": clean_ai,
    }
    encoded = json.dumps(normalized, ensure_ascii=False, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > MAX_TEMPLATE_BYTES:
        raise TemplateValidationError("Template exceeds the 96 KiB size limit.")
    return normalized


def encode_template(value: Any) -> str:
    return json.dumps(validate_template(value), ensure_ascii=False, separators=(",", ":"))


def discord_template_to_native(remote: Any) -> tuple[dict, list[str]]:
    """Convert Discord's public serialized guild-template snapshot to AshenAI schema v1."""
    remote = _object(remote, "Discord template")
    source = _object(remote.get("serialized_source_guild"), "serialized_source_guild")
    source_name = _text(source.get("name") or remote.get("name") or "Imported Discord Server", "source guild name", 100)
    warnings: list[str] = []
    roles = source.get("roles", [])
    channels = source.get("channels", [])
    if not isinstance(roles, list) or len(roles) > MAX_ROLES + 1:
        raise TemplateValidationError("Discord template has too many roles to import safely.")
    if not isinstance(channels, list) or len(channels) > MAX_CHANNELS:
        raise TemplateValidationError("Discord template has too many channels to import safely.")

    safe_permissions = (
        "view_channel", "send_messages", "read_message_history", "connect",
        "speak", "add_reactions", "embed_links", "attach_files",
        "use_application_commands", "send_messages_in_threads",
    )
    clean_roles = []
    source_guild_id = str(remote.get("source_guild_id") or "")
    for role in roles:
        role = _object(role, "Discord role")
        if source_guild_id and str(role.get("id", "")) == source_guild_id:
            continue  # @everyone is implicit and must never be recreated as a role.
        name = role.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        try:
            permissions = discord.Permissions(int(str(role.get("permissions", "0"))))
        except (TypeError, ValueError):
            warnings.append(f"Skipped role {name}: its permission bitfield was invalid.")
            continue
        allowed = [permission for permission in safe_permissions if getattr(permissions, permission, False)]
        if any(
            getattr(permissions, permission, False)
            for permission in ("administrator", "manage_guild", "manage_roles", "manage_channels", "ban_members", "kick_members", "manage_webhooks", "mention_everyone")
        ):
            warnings.append(f"Restricted elevated permissions on imported role {name}.")
        raw_color = role.get("color", 0)
        try:
            color_number = int(raw_color or 0)
        except (TypeError, ValueError):
            color_number = 0
        color = f"#{color_number:06x}" if 0 < color_number <= 0xFFFFFF else None
        clean_roles.append({"name": name.strip(), "color": color, "permissions": allowed})

    raw_channels = []
    for channel in channels:
        channel = _object(channel, "Discord channel")
        raw_type = channel.get("type")
        if isinstance(raw_type, dict):
            raw_type = raw_type.get("value", raw_type.get("type", raw_type.get("id")))
        try:
            kind = int(raw_type)
        except (TypeError, ValueError):
            warnings.append("Skipped a Discord channel with an unknown channel type.")
            continue
        raw_channels.append((channel, kind))

    category_names = {}
    clean_channels = []
    for channel, kind in raw_channels:
        if kind != 4:
            continue
        name = channel.get("name")
        if isinstance(name, str) and name.strip():
            category_names[str(channel.get("id", ""))] = name.strip()
            clean_channels.append({"name": name.strip(), "type": "category", "category": "", "topic": ""})

    for channel, kind in raw_channels:
        if kind == 4:
            continue
        if kind in (0, 5):
            channel_type = "text"
        elif kind == 2:
            channel_type = "voice"
        else:
            warnings.append(f"Skipped unsupported Discord channel type {kind}.")
            continue
        name = channel.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        parent_id = channel.get("parent_id")
        category = category_names.get(str(parent_id), "") if parent_id is not None else ""
        topic = channel.get("topic") if channel_type == "text" else ""
        clean_channels.append({
            "name": name.strip(),
            "type": channel_type,
            "category": category,
            "topic": topic if isinstance(topic, str) else "",
        })

    native = {
        "schemaVersion": SCHEMA_VERSION,
        "metadata": {
            "name": _text(remote.get("name") or source_name, "template name", 80, required=True),
            "description": _text(remote.get("description") or source.get("description") or "", "description", 500),
            "category": "community",
            "tags": ["discord-import"],
        },
        "server": {"roles": clean_roles, "channels": clean_channels},
        "ai": {
            "personality": "friendly",
            "systemPrompt": "",
            "lore": "",
            "channelPersonas": {},
            "features": {},
            "provider": "",
            "model": "",
        },
    }
    return validate_template(native), warnings
