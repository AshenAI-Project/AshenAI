"""Persisted per-user reply length and language preferences."""
import logging
import re

import discord
from discord import app_commands
from discord.ext import commands

from core import db

log = logging.getLogger("ashen.style")

STYLE_CHOICES = [
    app_commands.Choice(name="Short", value="short"),
    app_commands.Choice(name="Normal", value="normal"),
    app_commands.Choice(name="Detailed", value="detailed"),
]
_LANGUAGE_PATTERN = re.compile(r"^[\w][\w .'-]{0,34}$", re.UNICODE)


class StyleCog(commands.Cog):
    """Manage per-user response preferences."""

    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="style", description="Set your preferred reply length")
    @app_commands.choices(length=STYLE_CHOICES)
    @app_commands.describe(length="Short, normal, or detailed replies")
    async def style_cmd(
        self, interaction: discord.Interaction, length: app_commands.Choice[str]
    ):
        value = length.value
        if value not in {"short", "normal", "detailed"}:
            await interaction.response.send_message(
                "Choose short, normal, or detailed.", ephemeral=True
            )
            return
        await db.execute(
            "INSERT INTO users(user_id, reply_length, created_at) VALUES(?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET reply_length=excluded.reply_length",
            (interaction.user.id, value, int(__import__("time").time())),
        )
        await interaction.response.send_message(
            f"Reply style saved as **{value}** and will apply to future chats.",
            ephemeral=True,
        )

    @app_commands.command(name="language", description="Set your preferred reply language")
    @app_commands.describe(language="Language name or code, e.g. Filipino, English, en, or es")
    async def language_cmd(self, interaction: discord.Interaction, language: str):
        value = language.strip()
        if not _LANGUAGE_PATTERN.fullmatch(value):
            await interaction.response.send_message(
                "Enter a language name or code using up to 35 letters, numbers, spaces, or hyphens.",
                ephemeral=True,
            )
            return
        await db.execute(
            "INSERT INTO users(user_id, reply_language, created_at) VALUES(?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET reply_language=excluded.reply_language",
            (interaction.user.id, value, int(__import__("time").time())),
        )
        await interaction.response.send_message(
            f"Reply language saved as **{value}** and will apply to future chats.",
            ephemeral=True,
        )


async def setup(bot):
    await bot.add_cog(StyleCog(bot))
