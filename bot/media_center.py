"""Reusable media guidance shown inside the /help Media & Creativity category."""
from __future__ import annotations

import discord

BRAND_ORANGE = 0xE8590C

SECTIONS = {
    "generate": {
        "label": "Generate",
        "description": (
            "**Create media**\n"
            "`/imagine` — generate an image from a text prompt using your configured image provider\n"
            "`/speak` — turn text into audio using the fixed Great Sage voice profile\n"
            "`/voice` — customize your private Great Sage speaking speed\n\n"
            "AshenAI currently supports image generation and Great Sage speech here; "
            "video generation is not offered."
        ),
    },
    "setup": {
        "label": "Setup providers",
        "description": (
            "**Connect or change a provider**\n"
            "`/settings panel` → **Image Generation** — choose an image provider/model, connect a key, "
            "review its billing label, test it, and save it\n"
            "`/settings panel` → **Great Sage Voice** — configure the supported voice provider\n\n"
            "Provider availability, billing labels, and any required paid-use consent "
            "are shown during setup. Never paste an API key into a public channel."
        ),
    },
    "usage": {
        "label": "Daily usage",
        "description": (
            "**Shared-key allowance**\n"
            "Shared image and voice credentials have a limit of **10 generations per user, "
            "per service, per UTC day**. The shared allowance resets at 00:00 UTC. "
            "The operator also has a separate service-wide safety ceiling.\n\n"
            "When you connect your own provider key, generations use that provider "
            "account's quota instead of consuming the shared-key allowance."
        ),
    },
    "manage": {
        "label": "Manage connections",
        "description": (
            "**Remove a saved media connection**\n"
            "`/settings panel` → select the connected Image Generation or Great Sage Voice provider, "
            "then choose **Remove connection**. Shared defaults may then be used if available.\n\n"
            "Only the configured bot owner can use the owner-only choices to revoke "
            "shared media credentials. Resetting a key does not cancel billing with "
            "the external provider."
        ),
    },
}


def media_embed(section: str = "generate") -> discord.Embed:
    selected = SECTIONS.get(section, SECTIONS["generate"])
    embed = discord.Embed(
        title="AshenAI · Media Center",
        description=selected["description"],
        color=BRAND_ORANGE,
    )
    embed.set_footer(text="Private media guide · Provider setup and credential checks remain in /settings panel")
    return embed

