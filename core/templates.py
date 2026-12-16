"""AshenAI native template schema and strict validation helpers.

Templates are declarative JSON only. This module never evaluates imported code,
HTML, scripts, URLs, or executable payloads.
"""
from __future__ import annotations

import json
import re
from typing import Any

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
