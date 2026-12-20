"""Discord slash commands for image generation and fixed Great Sage TTS."""
from __future__ import annotations
import io
import logging
from datetime import datetime, timezone
import discord
from discord import app_commands
from discord.ext import commands
from core import config, db, media, vault, providers, gateway, credentials, provider_branding, ai_policy
from core.providers.universal import ImageRequest, VoiceRequest, invoke_image, invoke_voice, media_extension
from core.llm_adapters import bifrost_base_url

log = logging.getLogger("ashen.media")



def _voice_response_embed(provider: str, model: str) -> discord.Embed:
    """Build a branded voice response with verified provider assets."""
    info = provider_branding.get_provider_info(provider)
    provider_name = str(info.get("name") or provider.title())
    embed = discord.Embed(
        title="AshenAI · Great Sage Voice",
        description=(
            f"**Provider:** {provider_name}\n"
            f"**Model:** {model}\n\n"
            "Your generated speech is attached below."
        ),
        color=0xE042FF,
    )
    logo = provider_branding.logo_url(provider)
    if logo:
        embed.set_thumbnail(url=logo)
    image = provider_branding.image_url(provider)
    if image:
        embed.set_image(url=image)
    embed.set_footer(text="Fixed voice profile · Deepgram Flux Cliff")
    return embed


class MediaCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # Hard ceilings protect the operator's shared provider keys across all
    # users. User-level caps remain in place as a second independent guard.
    GLOBAL_DAILY_LIMITS = {"image": 100, "voice": 300}
    USER_DAILY_LIMIT = 10

    async def _reserve_global_use(self, user_id: int, service: str) -> str | None:
        day = datetime.now(timezone.utc).date().isoformat()
        global_limit = self.GLOBAL_DAILY_LIMITS.get(service, 0)
        if global_limit <= 0:
            return None
        # user_id=0 is the aggregate counter; Discord user IDs are positive.
        aggregate = await db.execute(
            "INSERT INTO global_media_usage(user_id, service, usage_date, uses) VALUES(0, ?, ?, 1) "
            "ON CONFLICT(user_id, service, usage_date) DO UPDATE SET uses=uses+1 "
            "WHERE global_media_usage.uses < ?",
            (service, day, global_limit),
        )
        if aggregate != 1:
            return None
        personal = await db.execute(
            "INSERT INTO global_media_usage(user_id, service, usage_date, uses) VALUES(?, ?, ?, 1) "
            "ON CONFLICT(user_id, service, usage_date) DO UPDATE SET uses=uses+1 "
            "WHERE global_media_usage.uses < ?",
            (user_id, service, day, self.USER_DAILY_LIMIT),
        )
        if personal != 1:
            await db.execute(
                "UPDATE global_media_usage SET uses=MAX(0, uses-1) "
                "WHERE user_id=0 AND service=? AND usage_date=?",
                (service, day),
            )
            return None
        return day

    async def _refund_global_use(
        self, user_id: int, service: str, usage_date: str
    ) -> None:
        # Refund both counters for the UTC day originally reserved.
        await db.execute(
            "UPDATE global_media_usage SET uses=MAX(0, uses-1) "
            "WHERE user_id=? AND service=? AND usage_date=?",
            (user_id, service, usage_date),
        )
        await db.execute(
            "UPDATE global_media_usage SET uses=MAX(0, uses-1) "
            "WHERE user_id=0 AND service=? AND usage_date=?",
            (service, usage_date),
        )

    @staticmethod
    def _limit_message(service: str) -> str:
        label = "image generation" if service == "image" else "Great Sage voice generation"
        return f"You've reached the shared **{label}** daily limit. The operator-wide allowance resets at **00:00 UTC**. Connect your own provider key to use your account's separate quota."

    async def _decrypt_media_secret(self, owner_id: int, storage_provider: str, label: str) -> str | None:
        row = await db.fetchone(
            "SELECT ciphertext, nonce FROM user_keys WHERE user_id=? AND provider=?",
            (owner_id, storage_provider),
        )
        if not row:
            return None
        try:
            return vault.decrypt(row["ciphertext"], row["nonce"], owner_id, storage_provider)
        except Exception as exc:
            log.exception("%s media credential decrypt failed provider=%s", label, storage_provider)
            # A stored-but-unreadable key is not the same as a missing key.
            # Fail closed so a user's broken personal key cannot silently spend
            # the operator's shared quota or use an environment fallback.
            if label == "personal":
                message = (
                    "Your saved media API key could not be decrypted. Run "
                    "`/mediareset` for this provider, then reconnect it in `/setup`."
                )
            else:
                # Shared credentials are optional: an unreadable stored shared
                # key must not suppress a valid environment-level fallback.
                # The personal-key path above remains fail-closed.
                return None
            raise media.MediaError(message) from exc

    async def _personal_secret(self, user_id: int, provider: str) -> list[str] | None:
        try:
            entries = await credentials.list_keys(user_id, provider)
        except credentials.CredentialDecryptionError as exc:
            raise media.MediaError("Your saved media API key could not be decrypted. Run `/mediareset` for this provider, then reconnect it in `/setup`.") from exc
        return [entry["key"] for entry in entries] or None

    async def _run_with_credentials(self, provider: str, keys: list[str], operation):
        last_error = None
        # Retry only definitive credential/quota/rate-limit rejections. A timeout
        # or 5xx can happen after an image/audio job was accepted and billed;
        # retrying another key could create a duplicate paid generation.
        retryable = {401, 402, 403, 429}
        for index, credential in enumerate(keys):
            try:
                return await gateway.run_media(
                    provider, credential, lambda: operation(credential)
                )
            except (media.MediaError, gateway.GatewayError) as exc:
                last_error = exc
                status = getattr(exc, "status", None)
                if status not in retryable or index == len(keys) - 1:
                    raise
                log.warning("media provider=%s credential attempt failed status=%s; trying next saved key", provider, status)
        if last_error:
            raise last_error
        raise media.MediaError("No eligible provider credential is configured.")

    async def _global_secret(self, service: str, provider: str) -> str | None:
        owner_id = int(config.OWNER_ID or 0)
        if owner_id <= 0:
            return None
        storage_provider = f"global_media_{service}_{provider}"
        return await self._decrypt_media_secret(owner_id, storage_provider, "global")

    async def _selected_provider(self, user_id: int, service: str) -> str:
        registry = (
            providers.catalog.VOICE_PROVIDERS
            if service == "voice"
            else providers.catalog.IMAGE_PROVIDERS
        )
        row = await db.fetchone(
            "SELECT value FROM meta WHERE key=?",
            (f"media_provider:{service}:{user_id}",),
        )
        if row and row["value"] in registry:
            selected = str(row["value"])
            if selected != "bifrost":
                return selected
            try:
                bifrost_base_url()
                if await ai_policy.get_mode(user_id) == ai_policy.PAID:
                    return selected
                log.warning("Ignoring saved Bifrost image selection because the user is in Free mode.")
            except ValueError:
                log.warning("Ignoring saved Bifrost image selection because the owner gateway is unavailable.")
        shared = await db.fetchone(
            "SELECT value FROM meta WHERE key=?",
            (f"media_global_provider:{service}",),
        )
        if shared and shared["value"] in registry:
            selected = str(shared["value"])
            if selected != "bifrost":
                return selected
            log.warning("Ignoring shared Bifrost image defaults because Bifrost virtual keys are user-owned.")
        return "deepgram" if service == "voice" else "cloudflare"

    async def _selected_model(self, user_id: int, service: str, provider: str) -> str:
        # Great Sage is intentionally one immutable voice/model. Ignore legacy
        # per-user or shared Aura/Cloudflare model values left in the database.
        if service == "voice":
            return "flux-cliff-en"
        registry = (
            providers.catalog.VOICE_PROVIDERS
            if service == "voice"
            else providers.catalog.IMAGE_PROVIDERS
        )
        personal_provider = await db.fetchone(
            "SELECT value FROM meta WHERE key=?",
            (f"media_provider:{service}:{user_id}",),
        )
        if personal_provider and personal_provider["value"] == provider:
            row = await db.fetchone(
                "SELECT value FROM meta WHERE key=?",
                (f"media_model:{service}:{user_id}",),
            )
            if row and row["value"]:
                return str(row["value"])
        shared_provider = await db.fetchone(
            "SELECT value FROM meta WHERE key=?",
            (f"media_global_provider:{service}",),
        )
        if shared_provider and shared_provider["value"] == provider:
            shared = await db.fetchone(
                "SELECT value FROM meta WHERE key=?",
                (f"media_global_model:{service}",),
            )
            if shared and shared["value"]:
                return str(shared["value"])
        spec = registry.get(provider)
        return spec.models[0][0] if spec and spec.models else ""

    @app_commands.command(name="mediareset", description="Reset personal or owner-managed image and voice API credentials")
    @app_commands.choices(service=[
        app_commands.Choice(name="Image · fal.ai FLUX Schnell", value="media_image_fal"),
        app_commands.Choice(name="Image · Cloudflare Workers AI", value="media_image_cloudflare"),
        app_commands.Choice(name="Image · Zhipu CogView-3-Flash", value="media_image_zhipu"),
        app_commands.Choice(name="Image · AI Horde", value="media_image_aihorde"),
        app_commands.Choice(name="Image · Bifrost", value="media_image_bifrost"),
        app_commands.Choice(name="Voice · Deepgram Flux Cliff (Great Sage)", value="media_voice_deepgram"),
        app_commands.Choice(name="Legacy voice key · Cloudflare (remove only)", value="media_voice_cloudflare"),
        app_commands.Choice(name="Legacy voice key · Google (remove only)", value="media_voice_google"),
        app_commands.Choice(name="OWNER · Revoke shared fal.ai image key", value="global_media_image_fal"),
        app_commands.Choice(name="OWNER · Revoke shared Cloudflare image key", value="global_media_image_cloudflare"),
        app_commands.Choice(name="OWNER · Revoke shared Zhipu image key", value="global_media_image_zhipu"),
        app_commands.Choice(name="OWNER · Revoke shared AI Horde image key", value="global_media_image_aihorde"),
        app_commands.Choice(name="OWNER · Revoke shared Deepgram voice key", value="global_media_voice_deepgram"),
    ])
    async def mediareset_cmd(self, interaction: discord.Interaction, service: app_commands.Choice[str]):
        uid = interaction.user.id
        if service.value.startswith("global_media_"):
            if not config.OWNER_ID or uid != int(config.OWNER_ID):
                await interaction.response.send_message(
                    "Only the configured AshenAI owner can revoke shared media credentials.",
                    ephemeral=True,
                )
                return
            parts = service.value.split("_", 3)
            service_name = parts[2]
            owner_id = int(config.OWNER_ID)
            removed = await db.execute(
                "DELETE FROM user_keys WHERE user_id=? AND provider=?",
                (owner_id, service.value),
            )
            removed += await db.execute(
                "DELETE FROM provider_credentials WHERE user_id=? AND provider=?",
                (owner_id, service.value),
            )
            await db.execute(
                "DELETE FROM meta WHERE key IN (?, ?)",
                (f"media_global_provider:{service_name}", f"media_global_model:{service_name}"),
            )
            await interaction.response.send_message(
                f"Shared {service_name} default revoked. The shared credential and global selection were removed."
                if removed else
                f"Shared {service_name} selection was cleared; no stored shared key was found.",
                ephemeral=True,
            )
            return
        removed = await db.execute(
            "DELETE FROM user_keys WHERE user_id=? AND provider=?",
            (uid, service.value),
        )
        removed += await db.execute(
            "DELETE FROM provider_credentials WHERE user_id=? AND provider=?",
            (uid, service.value),
        )
        service_name = "voice" if service.value.startswith("media_voice_") else "image"
        await db.execute(
            "DELETE FROM meta WHERE key IN (?, ?)",
            (f"media_provider:{service_name}:{uid}", f"media_model:{service_name}:{uid}"),
        )
        label = service.name.split(" · ", 1)[-1]
        await interaction.response.send_message(
            f"Your personal **{label}** key was reset and its selection cleared. Shared defaults will be used when available."
            if removed else
            f"You had no personal **{label}** key saved. Your personal selection was reset.",
            ephemeral=True,
        )

    @app_commands.command(name="imagine", description="Generate an image using your configured provider")
    @app_commands.describe(prompt="Describe the image you want AshenAI to create")
    @app_commands.checks.cooldown(1, 45.0, key=lambda interaction: interaction.user.id)
    async def imagine_cmd(self, interaction: discord.Interaction, prompt: app_commands.Range[str, 3, 1000]):
        await interaction.response.defer(thinking=True)
        uid = interaction.user.id
        provider = await self._selected_provider(uid, "image")
        try:
            personal = await self._personal_secret(uid, f"media_image_{provider}")
            shared = None if personal else await self._global_secret("image", provider)
        except (media.MediaError, gateway.GatewayError) as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
            return
        reserved_day = None
        model = await self._selected_model(uid, "image", provider)
        if provider not in providers.catalog.IMAGE_PROVIDERS:
            await interaction.followup.send("That image provider is not enabled. Run /setup again.", ephemeral=True)
            return
        if provider == "cloudflare" and not personal and not shared:
            if not config.CLOUDFLARE_ACCOUNT_ID or not config.CLOUDFLARE_API_TOKEN:
                await interaction.followup.send("Connect your own Cloudflare key in /setup → Imagine, or ask the operator to set a shared default.", ephemeral=True)
                return
        elif provider == "zhipu" and not personal and not shared:
            await interaction.followup.send("Connect a Zhipu key in /setup → Imagine, or ask the operator to set a shared default.", ephemeral=True)
            return

        # Personal keys use the user's own provider quota. Shared owner/env
        # credentials and the anonymous Horde queue are capped per user/day.
        if not personal:
            reserved_day = await self._reserve_global_use(uid, "image")
            if not reserved_day:
                await interaction.followup.send(self._limit_message("image"), ephemeral=True)
                return

        fallback_credential = shared or (
            f"{config.CLOUDFLARE_ACCOUNT_ID}|{config.CLOUDFLARE_API_TOKEN}"
            if provider == "cloudflare" else "0000000000"
        )
        key_pool = personal or [fallback_credential]
        async def generate(credential):
            result = await invoke_image(
                self.bot.http_session, provider,
                ImageRequest(model=model, credential=credential, prompt=prompt.strip()),
            )
            return result
        try:
            try:
                async with self.bot.sem:
                    result = await self._run_with_credentials(provider, key_pool, generate)
            except Exception:
                if reserved_day:
                    await self._refund_global_use(uid, "image", reserved_day)
                raise
            data = result.content
            ext = media_extension(result.content_type)
            await interaction.followup.send(
                content=f"**Image generated · {provider.title()}** · {interaction.user.mention}\n{prompt[:900]}",
                file=discord.File(io.BytesIO(data), filename=f"ashenai-image.{ext}"),
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except media.MediaError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
        except gateway.GatewayError as exc:
            await interaction.followup.send(exc.user_message, ephemeral=True)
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
        try:
            personal = await self._personal_secret(uid, f"media_voice_{provider}")
            shared = None if personal else await self._global_secret("voice", provider)
        except media.MediaError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
            return
        reserved_day = None
        model = await self._selected_model(uid, "voice", provider)
        if provider not in providers.catalog.VOICE_PROVIDERS:
            await interaction.followup.send("That voice provider is not enabled. Run /setup again.", ephemeral=True)
            return
        environment_key = config.DEEPGRAM_API_KEY if provider == "deepgram" else None
        if not personal and not shared and not environment_key:
            provider_name = providers.catalog.VOICE_PROVIDERS[provider].name
            await interaction.followup.send(
                f"Connect your {provider_name} key in /setup under Great Sage Voice, or ask the operator to set a shared default.",
                ephemeral=True,
            )
            return
        fallback_credential = shared or environment_key
        key_pool = personal or [fallback_credential]
        if not personal:
            reserved_day = await self._reserve_global_use(uid, "voice")
            if not reserved_day:
                await interaction.followup.send(self._limit_message("voice"), ephemeral=True)
                return
        async def generate(credential):
            result = await invoke_voice(
                self.bot.http_session, provider,
                VoiceRequest(model=model, credential=credential, text=text.strip()),
            )
            return result
        try:
            try:
                async with self.bot.sem:
                    result = await self._run_with_credentials(provider, key_pool, generate)
            except Exception:
                if reserved_day:
                    await self._refund_global_use(uid, "voice", reserved_day)
                raise
            filename = "ashenai-speech." + media_extension(result.content_type)
            await interaction.followup.send(embed=_voice_response_embed(provider, model), file=discord.File(io.BytesIO(result.content), filename=filename))
        except media.MediaError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
        except gateway.GatewayError as exc:
            await interaction.followup.send(exc.user_message, ephemeral=True)
        except discord.HTTPException:
            log.exception("speech delivery failed user=%s provider=%s", uid, provider)
            await interaction.followup.send("The speech was generated, but Discord could not accept the attachment.", ephemeral=True)

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(MediaCog(bot))
