"""Live command catalog shared by Discord help and the public command reference."""
from __future__ import annotations

from collections import OrderedDict
from typing import Any

CATEGORY_META = OrderedDict([
    ("ai", {"label": "AI & Conversation", "description": "Chat, questions, model comparisons, and battles."}),
    ("media", {"label": "Media & Creativity", "description": "Image generation, Great Sage voice, and creative tools."}),
    ("settings", {"label": "Settings & Profiles", "description": "Providers, credentials, preferences, and budgets."}),
    ("games", {"label": "Games & Challenges", "description": "Quizzes, trivia, arena battles, and community games."}),
    ("actions", {"label": "Ash Actions", "description": "Animated reaction commands and avatar effects."}),
    ("moderation", {"label": "Server & Moderation", "description": "Server configuration, moderation, and safety controls."}),
    ("privacy", {"label": "Memory & Privacy", "description": "Personal notes, reminders, chat resets, and data controls."}),
    ("insights", {"label": "Status & Insights", "description": "Bot status, usage, provider health, and diagnostics."}),
    ("support", {"label": "Support & Feedback", "description": "Help, bug reports, suggestions, and support."}),
])

_COMMAND_CATEGORY = {
    "chat": "ai", "ask": "ai", "compare": "ai", "arena": "games",
    "media": "media", "imagine": "media", "speak": "media", "voice": "media", "mediareset": "media",
    "toolbox": "media", "explain-error": "media", "review": "media", "regex": "media", "sql": "media",
    "settings": "settings", "setup": "settings", "keys": "settings", "provider": "settings",
    "model": "settings", "consent": "settings", "budget": "settings", "retention": "settings",
    "starter": "settings", "mode": "settings", "personalize": "settings", "personality": "settings",
    "build-personality": "settings", "list-personalities": "settings", "style": "settings",
    "language": "settings", "profile": "settings", "revoke": "settings",
    "quiz": "games", "trivia": "games", "leaderboard": "games", "character": "games",
    "charmod": "games", "ash": "actions",
    "mod": "moderation", "server": "moderation", "serversetup": "moderation",
    "allowhere": "moderation", "allowanywhere": "moderation", "autothread": "moderation",
    "lore": "moderation", "channelpersona": "moderation", "qotd": "moderation",
    "warn": "moderation", "modhistory": "moderation", "timeout": "moderation",
    "untimeout": "moderation", "kick": "moderation", "ban": "moderation",
    "unban": "moderation", "purge": "moderation", "slowmode": "moderation",
    "modlogs": "moderation", "keyguard": "moderation",
    "remember": "privacy", "notes": "privacy", "remind": "privacy",
    "reminders": "privacy", "reset": "privacy", "privacy": "privacy",
    "export": "privacy", "deletedata": "privacy",
    "about": "insights", "status": "insights", "usage": "insights",
    "topmodels": "insights", "insights": "insights", "ownerstats": "insights",
    "global_status": "insights", "set_global_request_limit": "insights",
    "set_global_token_limit": "insights", "toggle_free_mode": "insights",
    "feedback": "support", "help": "support",
}
_OWNER_ONLY = {
    "ownerstats", "global_status", "set_global_request_limit",
    "set_global_token_limit", "toggle_free_mode", "charmod",
}


def _description(command: Any) -> str:
    value = getattr(command, "description", None) or getattr(command, "brief", None)
    if not value:
        value = getattr(command, "help", None)
    if not value:
        value = getattr(getattr(command, "callback", None), "__doc__", None)
    return " ".join(str(value or "No description provided.").split())[:240]


def _default_permissions(command: Any) -> int | None:
    permissions = getattr(command, "default_permissions", None)
    if permissions is None:
        return None
    value = getattr(permissions, "value", permissions)
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _category(name: str) -> str:
    root = name.replace("/", " ").split()[0].lower()
    return _COMMAND_CATEGORY.get(root, "support")


def _permission_names(command: Any) -> list[str]:
    permissions = getattr(command, "default_permissions", None)
    to_dict = getattr(permissions, "to_dict", None)
    if not callable(to_dict):
        return []
    try:
        values = to_dict()
    except Exception:
        return []
    return [name.replace("_", " ").title() for name, enabled in values.items() if enabled]


def _application_commands(tree: Any) -> list[dict[str, Any]]:
    if tree is None or not callable(getattr(tree, "get_commands", None)):
        return []
    records: list[dict[str, Any]] = []

    def visit(command: Any, parent: str = "") -> None:
        name = str(getattr(command, "name", "") or "").strip()
        qualified = str(getattr(command, "qualified_name", "") or "").strip()
        if not qualified:
            qualified = f"{parent} {name}".strip()
        children = getattr(command, "commands", None)
        if children:
            for child in children:
                visit(child, qualified)
            return
        if not name and not qualified:
            return
        records.append({
            "name": qualified or name,
            "kind": "application",
            "description": _description(command),
            "category": _category(qualified or name),
            "guild_only": bool(getattr(command, "guild_only", False)),
            "default_permissions": _default_permissions(command),
            "default_permission_names": _permission_names(command),
            "checks": len(getattr(command, "checks", ()) or ()),
            "owner_only": (qualified or name).split()[0] in _OWNER_ONLY,
            "aliases": [],
        })

    for command in tree.get_commands():
        visit(command)
    return records


def _prefix_commands(bot: Any) -> list[dict[str, Any]]:
    walker = getattr(bot, "walk_commands", None)
    if not callable(walker):
        return []
    records: list[dict[str, Any]] = []
    for command in walker():
        if getattr(command, "hidden", False) or not getattr(command, "enabled", True):
            continue
        if getattr(command, "commands", None):
            continue
        qualified = str(getattr(command, "qualified_name", "") or getattr(command, "name", "")).strip()
        if not qualified:
            continue
        records.append({
            "name": qualified,
            "kind": "prefix",
            "description": _description(command),
            "category": _category(qualified),
            "guild_only": bool(getattr(command, "guild_only", False)),
            "default_permissions": None,
            "default_permission_names": [],
            "checks": len(getattr(command, "checks", ()) or ()),
            "owner_only": qualified.split()[0].lower() in _OWNER_ONLY,
            "aliases": sorted(str(alias) for alias in (getattr(command, "aliases", ()) or ())),
        })
    return records


def build_command_registry(bot: Any) -> dict[str, Any]:
    """Return a safe, JSON-serializable catalog from registered commands only."""
    commands = _application_commands(getattr(bot, "tree", None)) + _prefix_commands(bot)
    unique = {(item["kind"], item["name"]): item for item in commands}
    commands = sorted(unique.values(), key=lambda item: (item["category"], item["kind"], item["name"]))
    categories = []
    for category_id, meta in CATEGORY_META.items():
        items = [item for item in commands if item["category"] == category_id]
        if items:
            categories.append({
                "id": category_id,
                "label": meta["label"],
                "description": meta["description"],
                "commands": items,
            })
    return {
        "schema_version": 1,
        "source": "registered_discord_commands",
        "counts": {
            "total": len(commands),
            "application": sum(item["kind"] == "application" for item in commands),
            "prefix": sum(item["kind"] == "prefix" for item in commands),
            "categories": len(categories),
        },
        "categories": categories,
        "commands": commands,
    }
