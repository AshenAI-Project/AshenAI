"""Discord slash commands for free-only image generation and Great Sage TTS."""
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
        day = datetime.now(timezone.utc).date().isoformat()
        changed = await db.execute(
            "INSERT INTO global_media_usage(user_id, service, usage_date, uses) VALUES(?, ?, ?, 1) "
            "ON CONFLICT(user_id, service, usage_date) DO UPDATE SET uses=uses+1 "
            "WHERE global_media_usage.uses < 10", (user_id, service, day))
        return changed == 1

    async def _refund_global_use(self, user_id: int, service: str) -> None:
        day = datetime.now(timezone.utc).date().isoformat()
        await db.execute("UPDATE global_media_usage SET uses=MAX(0, uses-1) WHERE user_id=? AND service=? AND usage_date=?", (user_id, service, day))

    @staticmethod
    def _limit_message(service: str) -> str:
        label = "image generation" if service == "image" else "Great Sage voice generation"
        return f"You've used all **10 daily shared {label} uses**. Your allowance resets at **00:00 UTC**. Connect your own free-tier API key in /setup to use that provider's separate free allowance."

    async def _personal_secret(self, user_id: int, provider: str) -> str | None:
        row = await db.fetchone("SELECT ciphertext, nonce FROM user_keys WHERE user_id=? AND provider=?", (user_id, provider))
        if not row:
            return None
        try:
            return vault.decrypt(row["ciphertext"], row["nonce"], user_id, provider)
        except Exception:
            log.exception("personal media credential decrypt failed user=%s provider=%s", user_id, provider)
            return None

    async def _selected_provider(self, user_id: int, service: str) -> str:
        row = await db.fetchone("SELECT value FROM meta WHERE key=?", (f"media_provider:{service}:{user_id}",))
        return str(row["value"]) if row and row["value"] else "cloudflare"

    @app_commands.command(name="mediareset", description="Remove a personal free image or voice API key")
    @app_commands.choices(service=[
        app_commands.Choice(name="Image · Cloudflare Workers AI", value="media_image_cloudflare"),
        app_commands.Choice(name="Image · Zhipu CogView-3-Flash", value="media_image_zhipu"),
        app_commands.Choice(name="Image · AI Horde", value="media_image_aihorde"),
        app_commands.Choice(name="Voice · Cloudflare Aura-1", value="media_voice_cloudflare"),
        app_commands.Choice(name="Voice · Google Gemini Flash TTS", value="media_voice_google"),
    ])
    async def mediareset_cmd(self, interaction: discord.Interaction, service: app_commands.Choice[str]):
        removed = await db.execute("DELETE FROM user_keys WHERE user_id=? AND provider=?", (interaction.user.id, service.value))
        label = service.name.split(" · ", 1)[-1]
        await interaction.response.send_message(f"Your personal **{label}** key was removed." if removed else f"You don't have a personal **{label}** key saved.", ephemeral=True)

    @app_commands.command(name="imagine", description="Generate an image using a free-only provider")
    @app_commands.describe(prompt="Describe the image you want AshenAI to create")
    @app_commands.checks.cooldown(1, 45.0, key=lambda interaction: interaction.user.id)
    async def imagine_cmd(self, interaction: discord.Interaction, prompt: app_commands.Range[str, 3, 1000]):
        await interaction.response.defer(thinking=True)
        uid = interaction.user.id
        provider = await self._selected_provider(uid, "image")
        personal = await self._personal_secret(uid, f"media_image_{provider}")
        reserved = False
        if provider == "aihorde":
            if not personal:
                reserved = await self._reserve_global_use(uid, "image")
                if not reserved:
                    await interaction.followup.send(self._limit_message("image"), ephemeral=True)
                    return
            horde_key = personal or "0000000000"
            generate = lambda: media.generate_ai_horde_image(self.bot.http_session, prompt.strip(), horde_key)
            extension = None
        elif provider == "zhipu":
            if not personal:
                await interaction.followup.send("Connect a free Zhipu BigModel API key in /setup → Image Generation.", ephemeral=True)
                return
            generate = lambda: media.generate_zhipu_image(self.bot.http_session, prompt.strip(), personal)
            extension = "png"
        elif provider == "cloudflare":
            account_id, token = personal.split("|", 1) if personal else (config.CLOUDFLARE_ACCOUNT_ID, config.CLOUDFLARE_API_TOKEN)
            if not account_id or not token:
                await interaction.followup.send("Connect Cloudflare Workers AI in /setup → Image Generation, or ask the operator to configure global free-tier credentials.", ephemeral=True)
                return
            if not personal:
                reserved = await self._reserve_global_use(uid, "image")
                if not reserved:
                    await interaction.followup.send(self._limit_message("image"), ephemeral=True)
                    return
            generate = lambda: media.generate_image(self.bot.http_session, prompt.strip(), account_id, token)
            extension = None
        else:
            await interaction.followup.send("That image provider is not enabled. Run /setup again.", ephemeral=True)
            return
        try:
            try:
                async with self.bot.sem:
                    data = await generate()
            except Exception:
                if reserved:
                    await self._refund_global_use(uid, "image")
                raise
            ext = extension or media.image_extension(data)
            await interaction.followup.send(content=f"**Image generated · {provider.title()}** · {interaction.user.mention}\n{prompt[:900]}", file=discord.File(io.BytesIO(data), filename=f"ashenai-image.{ext}"))
        except media.MediaError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
        except discord.HTTPException:
            log.exception("image delivery failed user=%s provider=%s", uid, provider)
            await interaction.followup.send("The image was generated, but Discord could not accept the attachment.", ephemeral=True)

    @app_commands.command(name="speak", description="Speak text in AshenAI's consistent Great Sage voice")
    @app_commands.describe(text="Text for AshenAI to speak aloud")
    @app_commands.checks.cooldown(1, 30.0, key=lambda interaction: interaction.user.id)
    async def speak_cmd(self, interaction: discord.Interaction, text: app_commands.Range[str, 1, 1800]):
        await interaction.response.defer(thinking=True)
        uid = interaction.user.id
        provider = await self._selected_provider(uid, "voice")
        personal = await self._personal_secret(uid, f"media_voice_{provider}")
        reserved = False
        if provider == "google":
            if not personal:
                await interaction.followup.send("Connect a free Google AI Studio API key in /setup → Great Sage Voice.", ephemeral=True)
                return
            generate = lambda: media.synthesize_gemini_tts(self.bot.http_session, text.strip(), personal)
            filename = "ashenai-speech.wav"
        elif provider == "cloudflare":
            account_id, token = personal.split("|", 1) if personal else (config.CLOUDFLARE_ACCOUNT_ID, config.CLOUDFLARE_API_TOKEN)
            if not account_id or not token:
                await interaction.followup.send("Connect Cloudflare Workers AI in /setup → Great Sage Voice, or ask the operator to configure global free-tier credentials.", ephemeral=True)
                return
            if not personal:
                reserved = await self._reserve_global_use(uid, "voice")
                if not reserved:
                    await interaction.followup.send(self._limit_message("voice"), ephemeral=True)
                    return
            generate = lambda: media.synthesize_cloudflare_aura(self.bot.http_session, text.strip(), account_id, token)
            filename = "ashenai-speech.mp3"
        else:
            await interaction.followup.send("That voice provider is not enabled. Run /setup again.", ephemeral=True)
            return
        try:
            try:
                async with self.bot.sem:
                    data = await generate()
            except Exception:
                if reserved:
                    await self._refund_global_use(uid, "voice")
                raise
            await interaction.followup.send(content=f"**AshenAI · Great Sage voice · {provider.title()}**", file=discord.File(io.BytesIO(data), filename=filename))
        except media.MediaError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
        except discord.HTTPException:
            log.exception("speech delivery failed user=%s provider=%s", uid, provider)
            await interaction.followup.send("The speech was generated, but Discord could not accept the attachment.", ephemeral=True)

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(MediaCog(bot))
