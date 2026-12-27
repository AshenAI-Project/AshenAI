"""Private navigation center for user profile and response preferences."""
from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

BRAND_ORANGE = 0xE8590C

SECTIONS = {
    "profiles": {
        "label": "Saved profiles",
        "description": (
            "**Save and switch complete configurations**\n"
            "`/profile create` — save a provider, model, and personality together\n"
            "`/profile list` — view your saved profiles\n"
            "`/profile use` — activate a saved profile"
        ),
    },
    "personality": {
        "label": "Personality",
        "description": (
            "**Control how AshenAI communicates**\n"
            "`/personality` — choose a built-in personality or provide custom instructions\n"
            "`/build-personality` — create and save a custom personality\n"
            "`/list-personalities` — view your saved custom personalities"
        ),
    },
    "style": {
        "label": "Reply style",
        "description": (
            "**Choose the level of detail in responses**\n"
            "`/style` — choose short, normal, or detailed replies. This preference is saved "
            "to your account and applied to future chat prompts."
        ),
    },
    "language": {
        "label": "Reply language",
        "description": (
            "**Set your preferred response language**\n"
            "`/language` — enter a language name or code. This preference is saved "
            "to your account and applied to future chat prompts."
        ),
    },
}


def personalization_embed(section: str = "profiles") -> discord.Embed:
    selected = SECTIONS.get(section, SECTIONS["profiles"])
    embed = discord.Embed(
        title="AshenAI · Personalization Center",
        description=selected["description"],
        color=BRAND_ORANGE,
    )
    embed.set_footer(text="Private personal settings · Changes are made with the listed commands")
    return embed


class PersonalizationSectionSelect(discord.ui.Select):
    def __init__(self) -> None:
        super().__init__(
            placeholder="Choose a personalization topic",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(label=value["label"], value=key)
                for key, value in SECTIONS.items()
            ],
            custom_id="ashen:personalization-center:section",
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(
            embed=personalization_embed(self.values[0]), view=self.view
        )


class PersonalizationCenterView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=180)
        self.add_item(PersonalizationSectionSelect())

    async def on_timeout(self) -> None:
        for item in self.children:
            item.disabled = True


class PersonalizationCenterCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(
        name="personalize",
        description="Open your private profile and response preferences center",
    )
    async def personalize(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(
            embed=personalization_embed(),
            view=PersonalizationCenterView(),
            ephemeral=True,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(PersonalizationCenterCog(bot))
