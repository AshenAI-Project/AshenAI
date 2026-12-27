"""Private navigation hub for existing AshenAI server configuration commands.

The hub is informational only: all writes remain in established commands
and retain their original Manage Server checks and confirmation flows.
"""
from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from core import db

BRAND_ORANGE = 0xE8590C

SECTIONS = {
    "setup": {
        "label": "Server setup",
        "description": (
            "**Guided setup**\n"
            "Use the **Guided setup** button below to stage server defaults and save them with a read-back summary.\n"
            "`/allowhere` — restrict replies to the current channel\n"
            "`/allowanywhere` — remove the channel restriction"
        ),
    },
    "chat": {
        "label": "Chat behavior",
        "description": (
            "**Keep conversations organized**\n"
            "`/autothread` — configure automatic threads for /chat\n"
            "`/channelpersona set` — set a style for this channel\n"
            "`/channelpersona clear` — remove the channel-specific style"
        ),
    },
    "context": {
        "label": "Server context",
        "description": (
            "**Shared context and community prompts**\n"
            "`/lore set` — save rules, norms, and running context\n"
            "`/lore clear` — remove saved server lore\n"
            "`/qotd set` — configure a daily question channel\n"
            "`/qotd off` — stop daily questions"
        ),
    },
    "safety": {
        "label": "Safety controls",
        "description": (
            "**Credential protection**\n"
            "`/keyguard` — enable or disable detection of messages that look like pasted API keys\n\n"
            "These controls are available to server administrators. The original "
            "commands remain responsible for permission checks and saving changes."
        ),
    },
}


def server_embed(section: str = "setup") -> discord.Embed:
    selected = SECTIONS.get(section, SECTIONS["setup"])
    embed = discord.Embed(
        title="AshenAI · Server Center",
        description=selected["description"],
        color=BRAND_ORANGE,
    )
    embed.set_footer(text="Private server administrator guide · Existing safeguards remain active")
    return embed


class ServerSectionSelect(discord.ui.Select):
    def __init__(self) -> None:
        super().__init__(
            placeholder="Choose a server settings topic",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(label=value["label"], value=key)
                for key, value in SECTIONS.items()
            ],
            custom_id="ashen:server-center:section",
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None:
            await interaction.response.send_message(
                "The server center is available inside a server.", ephemeral=True
            )
            return
        permissions = getattr(interaction.user, "guild_permissions", None)
        if not getattr(permissions, "manage_guild", False):
            await interaction.response.send_message(
                "You need the Manage Server permission to use this center.",
                ephemeral=True,
            )
            return
        await interaction.response.edit_message(
            embed=server_embed(self.values[0]), view=self.view
        )


class GuidedSetupButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label="Guided setup",
            style=discord.ButtonStyle.primary,
            custom_id="ashen:server-center:guided-setup",
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message(
                "Guided server setup is only available inside a server.",
                ephemeral=True,
            )
            return
        permissions = getattr(interaction.user, "guild_permissions", None)
        if not getattr(permissions, "manage_guild", False):
            await interaction.response.send_message(
                "You need the Manage Server permission to use guided setup.",
                ephemeral=True,
            )
            return
        row = await db.fetchone(
            "SELECT allowed_channel_id, keyguard, auto_thread, default_personality "
            "FROM guild_settings WHERE guild_id=?",
            (interaction.guild_id,),
        )
        # Import locally to avoid coupling the two cogs during module loading.
        from bot.community import SetupWizard

        wizard = SetupWizard(interaction.guild_id, interaction.user.id, row)
        await interaction.response.send_message(view=wizard, ephemeral=True)
        wizard.message = await interaction.original_response()


class ServerCenterView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=180)
        self.add_item(ServerSectionSelect())
        self.add_item(GuidedSetupButton())

    async def on_timeout(self) -> None:
        for item in self.children:
            item.disabled = True


class ServerCenterCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(
        name="server", description="Open the private server configuration center"
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    async def server(self, interaction: discord.Interaction) -> None:
        permissions = getattr(interaction.user, "guild_permissions", None)
        if not getattr(permissions, "manage_guild", False):
            await interaction.response.send_message(
                "You need the Manage Server permission to open this center.",
                ephemeral=True,
            )
            return
        await interaction.response.send_message(
            embed=server_embed(),
            view=ServerCenterView(),
            ephemeral=True,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ServerCenterCog(bot))
