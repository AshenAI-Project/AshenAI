"""Private per-user Great Sage delivery settings."""
from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from core import db

log = logging.getLogger("ashen.voice")
BRAND_ORANGE = 0xF59E0B
DEFAULT_SPEED = 1.0
SPEED_CHOICES = (0.75, 0.85, 1.0, 1.15, 1.25)


def voice_settings_embed(speed: float = DEFAULT_SPEED) -> discord.Embed:
    embed = discord.Embed(
        title="AshenAI · Great Sage Voice",
        description=(
            "**Default identity:** Great Sage · Deepgram Flux Cliff\n"
            f"**Your speaking speed:** {speed:.2f}x\n\n"
            "Choose a speed below. Your setting is private and applies only to your account. "
            "The Great Sage voice identity stays consistent."
        ),
        color=BRAND_ORANGE,
    )
    embed.add_field(
        name="Available controls",
        value=(
            "Speaking speed: 0.75x, 0.85x, 1.00x, 1.15x, or 1.25x.\n"
            "Tone, accent, and pronunciation controls are not exposed until the selected "
            "voice API supports them reliably."
        ),
        inline=False,
    )
    embed.set_footer(text="Use /speak to hear your current setting · Reset returns to 1.00x")
    return embed


async def get_voice_speed(user_id: int) -> float:
    try:
        row = await db.fetchone(
            "SELECT value FROM meta WHERE key=?",
            (f"great_sage_speed:{user_id}",),
        )
    except Exception as exc:  # noqa: BLE001 - settings must never prevent default speech
        log.warning(
            "Great Sage settings lookup failed user=%s error=%s; using default speed",
            user_id,
            type(exc).__name__,
        )
        return DEFAULT_SPEED
    try:
        value = float(row["value"]) if row and row["value"] is not None else DEFAULT_SPEED
    except (TypeError, ValueError):
        return DEFAULT_SPEED
    return value if value in SPEED_CHOICES else DEFAULT_SPEED


class VoiceSpeedSelect(discord.ui.Select):
    def __init__(self, user_id: int, selected: float):
        self.user_id = user_id
        options = [
            discord.SelectOption(
                label=f"{speed:.2f}x",
                value=f"{speed:.2f}",
                default=abs(speed - selected) < 0.001,
            )
            for speed in SPEED_CHOICES
        ]
        super().__init__(
            placeholder="Choose Great Sage speaking speed",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="ashen:great-sage:speed",
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        try:
            speed = float(self.values[0])
            if speed not in SPEED_CHOICES:
                await interaction.response.send_message(
                    "That speaking speed is not supported. Choose one of the listed options.",
                    ephemeral=True,
                )
                return
            await db.execute(
                "INSERT INTO meta(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (f"great_sage_speed:{self.user_id}", f"{speed:.2f}"),
            )
        except Exception as exc:  # noqa: BLE001 - fail privately without breaking the command
            log.warning(
                "Great Sage speed save failed user=%s error=%s",
                self.user_id,
                type(exc).__name__,
            )
            await interaction.response.send_message(
                "I couldn't save that setting just now. Your previous setting is unchanged; please try again.",
                ephemeral=True,
            )
            return
        await interaction.response.edit_message(
            embed=voice_settings_embed(speed),
            view=VoiceSettingsView(self.user_id, speed),
        )


class VoiceResetButton(discord.ui.Button):
    def __init__(self, user_id: int):
        self.user_id = user_id
        super().__init__(
            label="Reset to default",
            style=discord.ButtonStyle.secondary,
            custom_id="ashen:great-sage:reset",
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        try:
            await db.execute(
                "DELETE FROM meta WHERE key=?",
                (f"great_sage_speed:{self.user_id}",),
            )
        except Exception as exc:  # noqa: BLE001 - fail privately without breaking the command
            log.warning(
                "Great Sage speed reset failed user=%s error=%s",
                self.user_id,
                type(exc).__name__,
            )
            await interaction.response.send_message(
                "I couldn't reset that setting just now. Your saved setting is unchanged; please try again.",
                ephemeral=True,
            )
            return
        await interaction.response.edit_message(
            embed=voice_settings_embed(DEFAULT_SPEED),
            view=VoiceSettingsView(self.user_id, DEFAULT_SPEED),
        )


class VoiceSettingsView(discord.ui.View):
    def __init__(self, user_id: int, speed: float):
        super().__init__(timeout=180)
        self.user_id = user_id
        self.add_item(VoiceSpeedSelect(user_id, speed))
        self.add_item(VoiceResetButton(user_id))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "These voice settings belong to the person who opened them.",
                ephemeral=True,
            )
            return False
        return True


class VoiceSettingsCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(
        name="voice",
        description="Customize your personal Great Sage speaking speed",
    )
    async def voice_cmd(self, interaction: discord.Interaction) -> None:
        speed = await get_voice_speed(interaction.user.id)
        await interaction.response.send_message(
            embed=voice_settings_embed(speed),
            view=VoiceSettingsView(interaction.user.id, speed),
            ephemeral=True,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(VoiceSettingsCog(bot))
