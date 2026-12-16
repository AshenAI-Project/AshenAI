"""Discord slash commands for optional AshenAI media features."""

from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from bot import chat
from core import config, media

log = logging.getLogger("ashen.media")


class MediaCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="imagine", description="Generate an image from a text prompt")
    @app_commands.describe(prompt="Describe the image you want AshenAI to create")
    @app_commands.checks.cooldown(1, 45.0, key=lambda interaction: interaction.user.id)
    async def imagine_cmd(
        self, interaction: discord.Interaction, prompt: app_commands.Range[str, 3, 1000]
    ):
        await interaction.response.defer(thinking=True)
        if not config.CLOUDFLARE_ACCOUNT_ID or not config.CLOUDFLARE_API_TOKEN:
            await interaction.followup.send(
                "Image generation is not enabled yet. The bot operator must configure "
                "CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN.",
                ephemeral=True,
            )
            return
        try:
            async with self.bot.sem:
                data = await media.generate_image(
                    self.bot.http_session,
                    prompt.strip(),
                    config.CLOUDFLARE_ACCOUNT_ID,
                    config.CLOUDFLARE_API_TOKEN,
                )
            await interaction.followup.send(
                content=f"**Image generated** · {interaction.user.mention}\n{prompt[:900]}",
                file=discord.File(__import__("io").BytesIO(data), filename="ashenai-image.png"),
            )
        except media.MediaError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
        except discord.HTTPException:
            log.exception("image delivery failed user=%s", interaction.user.id)
            await interaction.followup.send(
                "The image was generated, but Discord could not accept the attachment.",
                ephemeral=True,
            )

    @app_commands.command(name="speak", description="Speak text in AshenAI's consistent Great Sage voice")
    @app_commands.describe(text="Text for AshenAI to speak aloud")
    @app_commands.checks.cooldown(1, 30.0, key=lambda interaction: interaction.user.id)
    async def speak_cmd(
        self, interaction: discord.Interaction, text: app_commands.Range[str, 1, 1800]
    ):
        await interaction.response.defer(thinking=True)
        if not config.DEEPGRAM_API_KEY:
            await interaction.followup.send(
                "Text-to-speech is not enabled yet. The bot operator must configure "
                "DEEPGRAM_API_KEY.",
                ephemeral=True,
            )
            return
        try:
            async with self.bot.sem:
                data = await media.synthesize_speech(
                    self.bot.http_session, text.strip(), config.DEEPGRAM_API_KEY
                )
            await interaction.followup.send(
                content="**AshenAI · Great Sage voice**",
                file=discord.File(__import__("io").BytesIO(data), filename="ashenai-speech.mp3"),
            )
        except media.MediaError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
        except discord.HTTPException:
            log.exception("speech delivery failed user=%s", interaction.user.id)
            await interaction.followup.send(
                "The speech was generated, but Discord could not accept the attachment.",
                ephemeral=True,
            )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(MediaCog(bot))
