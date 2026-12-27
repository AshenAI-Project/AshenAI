"""Private navigation center for AshenAI image and Great Sage voice features."""
from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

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
            "`/settings` → **Image Generation** — choose an image provider/model, connect a key, "
            "review its billing label, test it, and save it\n"
            "`/settings` → **Great Sage Voice** — configure the supported voice provider\n\n"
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
            "`/mediareset` — remove your personal image or voice key and clear its "
            "provider/model selection. Shared defaults may then be used if available.\n\n"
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
    embed.set_footer(text="Private media guide · Provider setup and credential checks remain in /settings")
    return embed


class MediaSectionSelect(discord.ui.Select):
    def __init__(self) -> None:
        super().__init__(
            placeholder="Choose a media topic",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(label=value["label"], value=key)
                for key, value in SECTIONS.items()
            ],
            custom_id="ashen:media-center:section",
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(
            embed=media_embed(self.values[0]), view=self.view
        )


class MediaCenterView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=180)
        self.add_item(MediaSectionSelect())

    async def on_timeout(self) -> None:
        for item in self.children:
            item.disabled = True


class MediaCenterCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(
        name="media",
        description="Open your private image and Great Sage voice center",
    )
    async def media(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(
            embed=media_embed(),
            view=MediaCenterView(),
            ephemeral=True,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(MediaCenterCog(bot))
