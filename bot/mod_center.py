"""Private navigation hub for AshenAI's existing moderation commands.

This cog does not perform moderation actions itself. It routes moderators to
the established, separately permission-checked commands in bot.moderation.
"""
from __future__ import annotations

import discord

BRAND_ORANGE = 0xE8590C

SECTIONS = {
    "actions": {
        "label": "Moderation actions",
        "description": (
            "**Warnings and member actions**\n"
            "`/mod warn` — record a warning\n"
            "`/mod timeout` — temporarily restrict a member\n"
            "`/mod untimeout` — remove an active timeout\n"
            "`/mod kick` — remove a member from the server\n"
            "`/mod ban` — ban a member\n"
            "`/mod unban` — remove a server ban"
        ),
    },
    "channel": {
        "label": "Channel moderation",
        "description": (
            "**Message and channel controls**\n"
            "`/mod purge` — bulk-delete recent messages (up to 100)\n"
            "`/mod slowmode` — change this text channel's slowmode"
        ),
    },
    "history": {
        "label": "Cases and history",
        "description": (
            "**Audit trail**\n"
            "`/mod history` — view a member's recent cases\n"
            "`/mod logs` — view recent cases for this server\n\n"
            "Moderation actions are recorded with a case ID and outcome."
        ),
    },
    "permissions": {
        "label": "Permissions and safety",
        "description": (
            "Each action continues to enforce its own Discord permission checks. "
            "Member actions also check self-targeting, server-owner protection, "
            "and role hierarchy. AshenAI must have the matching bot permission "
            "and a sufficiently high role.\n\n"
            "Use the individual command only when you are authorized to perform "
            "that action. The hub itself never bypasses those checks."
        ),
    },
}


def moderation_embed(section: str = "actions") -> discord.Embed:
    """Build a concise help panel for one moderation category."""
    selected = SECTIONS.get(section, SECTIONS["actions"])
    embed = discord.Embed(
        title="AshenAI · Moderation Center",
        description=selected["description"],
        color=BRAND_ORANGE,
    )
    embed.set_footer(text="Private moderator guide · Existing command safeguards remain active")
    return embed


class ModerationCenterView(discord.ui.View):
    """Ephemeral category selector; it does not execute moderation actions."""

    def __init__(self) -> None:
        super().__init__(timeout=180)
        self.add_item(ModerationSectionSelect())

    async def on_timeout(self) -> None:
        for item in self.children:
            item.disabled = True


class ModerationSectionSelect(discord.ui.Select):
    def __init__(self) -> None:
        options = [
            discord.SelectOption(label=value["label"], value=key)
            for key, value in SECTIONS.items()
        ]
        super().__init__(
            placeholder="Choose a moderation topic",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="ashen:mod-center:section",
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None:
            await interaction.response.send_message(
                "The moderation center is available inside a server.",
                ephemeral=True,
            )
            return
        permissions = getattr(interaction.user, "guild_permissions", None)
        if not getattr(permissions, "moderate_members", False) and not getattr(
            permissions, "administrator", False
        ):
            await interaction.response.send_message(
                "You need the Moderate Members permission to use this center.",
                ephemeral=True,
            )
            return
        await interaction.response.edit_message(
            embed=moderation_embed(self.values[0]),
            view=self.view,
        )
