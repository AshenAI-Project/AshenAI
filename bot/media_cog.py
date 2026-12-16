"""Discord slash commands for optional AshenAI media features."""

from __future__ import annotations

import io
import logging
from datetime import datetime, timezone

import discord
from discord import app_commands
from discord.ext import commands

from core import config, db, media, vault

log = logging.getLogger("ashen.media")


class MediaCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def _reserve_global_use(self, user_id: int, service: str) -> bool:
        """Atomically reserve one of 10 daily shared-credential uses (UTC)."""
        day = datetime.now(timezone.utc).date().isoformat()
        changed = await db.execute(
            "INSERT INTO global_media_usage(user_id, service, usage_date, uses) "
            "VALUES(?, ?, ?, 1) "
            "ON CONFLICT(user_id, service, usage_date) DO UPDATE SET uses=uses+1 "
            "WHERE global_media_usage.uses < 10",
            (user_id, service, day),
        )
        return changed == 1

    async def _refund_global_use(self, user_id: int, service: str) -> None:
        """Refund a reservation when the provider did not complete generation."""
        day = datetime.now(timezone.utc).date().isoformat()
        await db.execute(
            "UPDATE global_media_usage SET uses=MAX(0, uses-1) "
            "WHERE user_id=? AND service=? AND usage_date=?",
            (user_id, service, day),
        )

    @staticmethod
    def _limit_message(service: str) -> str:
        label = "image generation" if service == "image" else "Great Sage voice generation"
        return (
            f"You've used all **10 daily shared {label} uses**. "
            "Your allowance resets at **00:00 UTC**. Add your own API key in `/setup` "
            "to use your personal provider allowance instead."
        )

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
        reserved_global = False
        if personal:
            account_id, api_token = personal.split("|", 1)
        else:
            account_id, api_token = config.CLOUDFLARE_ACCOUNT_ID, config.CLOUDFLARE_API_TOKEN
            if account_id and api_token:
                reserved_global = await self._reserve_global_use(interaction.user.id, "image")
                if not reserved_global:
                    await interaction.followup.send(self._limit_message("image"), ephemeral=True)
                    return
        if not account_id or not api_token:
            await interaction.followup.send(
                "Image generation isn't configured for you yet. Run /setup and choose **Set up Image API**, "
                "or ask the bot operator to configure the global fallback.",
                ephemeral=True,
            )
            return
        try:
            try:
                async with self.bot.sem:
                    data = await media.generate_image(
                        self.bot.http_session,
                        prompt.strip(),
                        account_id,
                        api_token,
                    )
            except Exception:
                if reserved_global:
                    await self._refund_global_use(interaction.user.id, "image")
                raise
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
        reserved_global = False
        if not api_key:
            api_key = config.DEEPGRAM_API_KEY
            if api_key:
                reserved_global = await self._reserve_global_use(interaction.user.id, "voice")
                if not reserved_global:
                    await interaction.followup.send(self._limit_message("voice"), ephemeral=True)
                    return
        if not api_key:
            await interaction.followup.send(
                "Voice generation isn't configured for you yet. Run /setup and choose **Set up Great Sage Voice API**, "
                "or ask the bot operator to configure the global fallback.",
                ephemeral=True,
            )
            return
        try:
            try:
                async with self.bot.sem:
                    data = await media.synthesize_speech(
                        self.bot.http_session, text.strip(), api_key
                    )
            except Exception:
                if reserved_global:
                    await self._refund_global_use(interaction.user.id, "voice")
                raise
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
