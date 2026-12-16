"""Custom Discord emoji with strict non-Unicode fallbacks.

Only uploaded AshenAI custom emoji markup is rendered as an emoji. When an
asset is unavailable, helpers return plain ASCII text (or no decoration).
"""
from __future__ import annotations

import json
import os
import re
from typing import Any

MAP_PATH = os.getenv("EMOJI_MAP", "data/emoji_map.json")
ASCII = {
    "arrow_right": "->",
    "arrow_left": "<-",
    "dots": "...",
    "bullet": "-",
    "cursor": "|",
    "minus": "-",
}
SPARK_ASCII = "_.-:=+*#"
_map: dict[str, str] = {}

# Emoji and pictograph ranges, including variation selectors, joiners and
# regional indicators. This is deliberately conservative: fallback UI stays ASCII.
_UNICODE_EMOJI = re.compile(
    "["
    "\\U0001F000-\\U0001FAFF"
    "\\U0001FC00-\\U0001FFFF"
    "\\U00002600-\\U000027BF"
    "\\U00002300-\\U000023FF"
    "\\U00002B00-\\U00002BFF"
    "\\U0000FE0E-\\U0000FE0F"
    "\\U0000200D"
    "\\U000020E3"
    "\\U0001F1E6-\\U0001F1FF"
    "]+"
)


def _plain_fallback(value: str) -> str:
    """Remove Unicode emoji and presentation controls from a fallback."""
    return _UNICODE_EMOJI.sub("", str(value)).strip()


def load(path=None) -> int:
    """Read a name-to-custom-emoji-markup map. Returns loaded count."""
    global _map
    try:
        with open(path or MAP_PATH, encoding="utf8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("emoji map must contain a JSON object")
        _map = {
            str(k): str(v)
            for k, v in data.items()
            if isinstance(v, str)
            and re.fullmatch(r"<a?:[A-Za-z0-9_]{2,32}:\\d+>", v)
        }
    except (OSError, ValueError, TypeError):
        _map = {}
    return len(_map)


def md(name: str) -> str:
    """Return uploaded custom emoji markup, an ASCII fallback, or empty text."""
    return _map.get(name) or ASCII.get(name, "")


def custom(name: str, fallback: str = "") -> str:
    """Return uploaded custom emoji markup, otherwise a Unicode-free fallback."""
    return _map.get(name) or _plain_fallback(fallback)


def emoji(name: str, fallback: str = ""):
    """Return uploaded custom emoji, otherwise a plain-text component label."""
    return partial(name) or (_plain_fallback(fallback) or None)


def has(name: str) -> bool:
    """Return whether a custom emoji is loaded."""
    return name in _map


def custom_prefix(name: str, fallback: str = "") -> str:
    """Return custom emoji or a plain-text fallback with a trailing space."""
    value = custom(name, fallback)
    return value + " " if value else ""


def prefix(name: str) -> str:
    """Return ASCII/custom markup plus a trailing space."""
    value = md(name)
    return value + " " if value else ""


def partial(name: str):
    """Return a Discord PartialEmoji only when the asset was uploaded."""
    markup_value = _map.get(name)
    if not markup_value:
        return None
    import discord

    return discord.PartialEmoji.from_str(markup_value)


def expression(name: str, fallback: str = ""):
    """Return an uploaded animated expression asset or plain text."""
    return emoji(f"animated_{str(name).lower()}", fallback)


def spark(values) -> str:
    """Render a compact bar chart with uploaded custom assets or ASCII levels."""
    if not values:
        return ""
    hi = max(values)
    levels = [0 if hi <= 0 else min(7, int(v / hi * 7 + 0.5)) for v in values]
    if all(f"bar_{i}" in _map for i in range(1, 9)):
        return "".join(_map[f"bar_{level + 1}"] for level in levels)
    return "".join(SPARK_ASCII[level] for level in levels)


def markup(emoji_data: dict[str, Any]) -> str:
    """Convert a Discord emoji object to custom markup."""
    prefix_value = "a" if emoji_data.get("animated") else ""
    return f"<{prefix_value}:{emoji_data['name']}:{emoji_data['id']}>"
