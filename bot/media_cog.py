"""Discord slash commands for optional AshenAI media features."""

from __future__ import annotations

import io
import logging

import discord
from discord import app_commands
from discord.ext import commands

from core import config, db, media, vault

log = logging.getLogger("ashen.media")


class MediaCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def _personal_secret(self, user_id: int, provider: str) -> str | None:
        row = await db.fetchone(
            "SELECT ciphertext, nonce FROM user_keys WHERE user_id=? AND provider=?",
            (user_id, provider),
        )
        if not row:
            return None
        try:
            return vault.decrypt(row["ciphertext"], row["nonce"], user_id, provider)
        except Exception:
            log.exception("personal media credential decrypt failed user=%s provider=%s", user_id, provider)
            return None

    @app_commands.command(name="mediareset", description="Remove your personal image or voice API key")
    @app_commands.choices(service=[
        app_commands.Choice(name="Image generation (Cloudflare)", value="media_cloudflare"),
        app_commands.Choice(name="Great Sage voice (Deepgram)", value="media_deepgram"),
    ])
    async def mediareset_cmd(self, interaction: discord.Interaction, service: app_commands.Choice[str]):
        removed = await db.execute(
            "DELETE FROM user_keys WHERE user_id=? AND provider=?",
            (interaction.user.id, service.value),
        )
        label = "image" if service.value == "media_cloudflare" else "Great Sage voice"
        message = (
            f"Your personal {label} API key was removed. AshenAI will now use the global fallback, if configured."
            if removed else f"You don't have a personal {label} API key saved."
        )
        await interaction.response.send_message(message, ephemeral=True)

    @app_commands.command(name="imagine", description="Generate an image from a text prompt")
    @app_commands.describe(prompt="Describe the image you want AshenAI to create")
    @app_commands.checks.cooldown(1, 45.0, key=lambda interaction: interaction.user.id)
    async def imagine_cmd(
        self, interaction: discord.Interaction, prompt: app_commands.Range[str, 3, 1000]
    ):
        await interaction.response.defer(thinking=True)
        personal = await self._personal_secret(interaction.user.id, "media_cloudflare")
        if personal:
            account_id, api_token = personal.split("\\n", 1)
        else:
            account_id, api_token = config.CLOUDFLARE_ACCOUNT_ID, config.CLOUDFLARE_API_TOKEN
        if not account_id or not api_token:
            await interaction.followup.send(
                "Image generation isn't configured for you yet. Run /setup and choose **Set up Image API**, "
                "or ask the bot operator to configure the global fallback.",
                ephemeral=True,
            )
            return
        try:
            async with self.bot.sem:
                data = await media.generate_image(
                    self.bot.http_session,
                    prompt.strip(),
                    account_id,
                    api_token,
                )
            await interaction.followup.send(
                content=f"**Image generated** · {interaction.user.mention}\n{prompt[:900]}",
                file=discord.File(io.BytesIO(data), filename=f"ashenai-image.{media.image_extension(data)}"),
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
        api_key = await self._personal_secret(interaction.user.id, "media_deepgram")
        api_key = api_key or config.DEEPGRAM_API_KEY
        if not api_key:
            await interaction.followup.send(
                "Voice generation isn't configured for you yet. Run /setup and choose **Set up Great Sage Voice API**, "
                "or ask the bot operator to configure the global fallback.",
                ephemeral=True,
            )
            return
        try:
            async with self.bot.sem:
                data = await media.synthesize_speech(
                    self.bot.http_session, text.strip(), api_key
                )
            await interaction.followup.send(
                content="**AshenAI · Great Sage voice**",
                file=discord.File(io.BytesIO(data), filename="ashenai-speech.mp3"),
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
