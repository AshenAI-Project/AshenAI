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

log = logging.getLogger("ashen.media")



def _voice_response_embed(provider: str, model: str, speed: float = 1.0) -> discord.Embed:
    """Build a branded voice response with verified provider assets."""
    info = provider_branding.get_provider_info(provider)
    provider_name = str(info.get("name") or provider.title())
    embed = discord.Embed(
        title="AshenAI · Great Sage Voice",
        description=(
            f"**Provider:** {provider_name}\n"
            f"**Model:** {model}\n"
            f"**Speaking speed:** {speed:.2f}x\n\n"
            "Your generated speech is attached below."
        ),
        color=0xF59E0B,
    )
    logo = provider_branding.logo_url(provider)
    if logo:
        embed.set_thumbnail(url=logo)
    image = provider_branding.image_url(provider)
    if image:
        embed.set_image(url=image)
    embed.set_footer(text="Great Sage identity · Personal delivery settings")
    return embed


async def _great_sage_speed(user_id: int) -> float:
    """Load a validated per-user speed; unavailable preferences use the safe default."""
    try:
        row = await db.fetchone(
            "SELECT value FROM meta WHERE key=?",
            (f"great_sage_speed:{user_id}",),
        )
    except Exception as exc:  # noqa: BLE001 - voice should remain usable if preferences are unavailable
        log.warning(
            "Great Sage preference lookup failed user=%s error=%s; using default speed",
            user_id,
            type(exc).__name__,
        )
        return 1.0
    try:
        speed = float(row["value"]) if row and row["value"] is not None else 1.0
    except (TypeError, ValueError):
        return 1.0
    return round(speed, 2) if 0.5 <= speed <= 1.5 else 1.0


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
        reserved = await db.reserve_media_usage(
            user_id, service, day, global_limit, self.USER_DAILY_LIMIT
        )
        return day if reserved else None

    async def _refund_global_use(
        self, user_id: int, service: str, usage_date: str
    ) -> None:
        # Refund both counters atomically against the UTC day originally reserved.
        await db.execute_transaction([
            (
                "UPDATE global_media_usage SET uses=MAX(0, uses-1) "
                "WHERE user_id=? AND service=? AND usage_date=?",
                (user_id, service, usage_date),
            ),
            (
                "UPDATE global_media_usage SET uses=MAX(0, uses-1) "
                "WHERE user_id=0 AND service=? AND usage_date=?",
                (service, usage_date),
            ),
        ])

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
                    "`/mediareset` for this provider, then reconnect it in `/settings`."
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
            raise media.MediaError("Your saved media API key could not be decrypted. Run `/mediareset` for this provider, then reconnect it in `/settings`.") from exc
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

    async def _run_personal_image_with_failover(
        self,
        user_id: int,
        primary_provider: str,
        primary_model: str,
        prompt: str,
        primary_keys: list[str],
    ):
        """Try only this user's authorized image providers after definitive rejection.

        Network timeouts and 5xx responses are intentionally terminal because
        the provider may already have accepted and billed the image job.
        Shared operator credentials and anonymous queues are never fallback
        targets for a personal-key request.
        """
        retryable = {401, 402, 403, 429}
        routes = [(primary_provider, primary_model, primary_keys)]
        for candidate in providers.catalog.IMAGE_PROVIDERS:
            if candidate == primary_provider:
                continue
            try:
                keys = await self._personal_secret(
                    user_id, f"media_image_{candidate}"
                )
            except media.MediaError as exc:
                log.warning(
                    "image fallback key unavailable user=%s provider=%s error=%s",
                    user_id, candidate, type(exc).__name__,
                )
                continue
            if not keys:
                continue
            if not await ai_policy.media_provider_allowed_for_user(
                user_id, "image", candidate
            ):
                continue
            candidate_model = await self._selected_model(
                user_id, "image", candidate
            )
            if candidate_model:
                routes.append((candidate, candidate_model, keys))

        last_error = None
        for index, (candidate, candidate_model, keys) in enumerate(routes):
            async def generate(credential):
                return await invoke_image(
                    self.bot.http_session,
                    candidate,
                    ImageRequest(
                        model=candidate_model,
                        credential=credential,
                        prompt=prompt,
                        user_id=vault.keyed_fingerprint(
                            str(user_id), "zai-image-user-v1"
                        ),
                    ),
                )
            try:
                result = await self._run_with_credentials(
                    candidate, keys, generate
                )
                if candidate != primary_provider:
                    log.info(
                        "image request failed over user=%s from=%s to=%s",
                        user_id, primary_provider, candidate,
                    )
                return result, candidate, candidate_model
            except (media.MediaError, gateway.GatewayError) as exc:
                last_error = exc
                status = getattr(exc, "status", None)
                if status not in retryable or index == len(routes) - 1:
                    raise
                log.warning(
                    "image provider rejected request user=%s provider=%s status=%s; trying next authorized personal provider",
                    user_id, candidate, status,
                )
        if last_error:
            raise last_error
        raise media.MediaError("No authorized personal image provider is available.")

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
            return selected
        shared = await db.fetchone(
            "SELECT value FROM meta WHERE key=?",
            (f"media_global_provider:{service}",),
        )
        if shared and shared["value"] in registry:
            selected = str(shared["value"])
            return selected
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
                selected = str(row["value"])
                spec = registry.get(provider)
                if spec and selected in {model for model, _label in spec.models}:
                    return selected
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
                selected = str(shared["value"])
                spec = registry.get(provider)
                if spec and selected in {model for model, _label in spec.models}:
                    return selected
        spec = registry.get(provider)
        return spec.models[0][0] if spec and spec.models else ""

    @app_commands.command(name="mediareset", description="Reset personal or owner-managed image and voice API credentials")
    @app_commands.choices(service=[
        app_commands.Choice(name="Image · fal.ai FLUX Schnell", value="media_image_fal"),
        app_commands.Choice(name="Image · Cloudflare Workers AI", value="media_image_cloudflare"),
        app_commands.Choice(name="Image · Z.AI GLM-Image (Paid)", value="media_image_zhipu"),
        app_commands.Choice(name="Image · AI Horde", value="media_image_aihorde"),
        app_commands.Choice(name="Voice · Deepgram Flux Cliff (Great Sage)", value="media_voice_deepgram"),
        app_commands.Choice(name="Legacy voice key · Cloudflare (remove only)", value="media_voice_cloudflare"),
        app_commands.Choice(name="Legacy voice key · Google (remove only)", value="media_voice_google"),
        app_commands.Choice(name="OWNER · Revoke shared fal.ai image key", value="global_media_image_fal"),
        app_commands.Choice(name="OWNER · Revoke shared Cloudflare image key", value="global_media_image_cloudflare"),
        app_commands.Choice(name="OWNER · Revoke shared Z.AI image key", value="global_media_image_zhipu"),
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
    @app_commands.describe(
        prompt="Describe the image you want AshenAI to create",
        style="Optional art direction; your scene description remains intact",
    )
    @app_commands.choices(style=[
        app_commands.Choice(name="Photorealistic", value="photorealistic"),
        app_commands.Choice(name="Anime", value="anime"),
        app_commands.Choice(name="Cinematic", value="cinematic"),
        app_commands.Choice(name="Digital illustration", value="illustration"),
    ])
    @app_commands.checks.cooldown(1, 45.0, key=lambda interaction: interaction.user.id)
    async def imagine_cmd(
        self,
        interaction: discord.Interaction,
        prompt: app_commands.Range[str, 3, 1000],
        style: app_commands.Choice[str] | None = None,
    ):
        await interaction.response.defer(thinking=True)
        uid = interaction.user.id
        try:
            image_prompt = media.compose_image_prompt(prompt, style.value if style else None)
        except media.MediaError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
            return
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
            await interaction.followup.send("That image provider is not enabled. Run /settings → Image Generation again.", ephemeral=True)
            return
        if personal and not await ai_policy.media_provider_allowed_for_user(uid, "image", provider):
            await interaction.followup.send(
                f"{provider} is not verified as a no-charge image route for this account. "
                "Approve this provider in /settings → Image Generation before using its personal key. "
                "Shared operator keys remain separate and subject to the shared daily limit.",
                ephemeral=True,
            )
            return
        if provider == "cloudflare" and not personal and not shared:
            if not config.CLOUDFLARE_ACCOUNT_ID or not config.CLOUDFLARE_API_TOKEN:
                await interaction.followup.send("Connect your own Cloudflare key in /settings → Image Generation, or ask the operator to set a shared default.", ephemeral=True)
                return
        elif provider == "zhipu" and not personal and not shared:
            await interaction.followup.send("Connect a Z.AI key in /settings → Image Generation, or ask the operator to set a shared default.", ephemeral=True)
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
            return await invoke_image(
                self.bot.http_session, provider,
                ImageRequest(
                    model=model, credential=credential, prompt=image_prompt,
                    user_id=vault.keyed_fingerprint(str(uid), "zai-image-user-v1"),
                ),
            )
        used_provider, used_model = provider, model
        try:
            try:
                async with self.bot.sem:
                    if personal:
                        result, used_provider, used_model = await self._run_personal_image_with_failover(
                            uid, provider, model, image_prompt, personal
                        )
                    else:
                        result = await self._run_with_credentials(provider, key_pool, generate)
            except Exception:
                if reserved_day:
                    await self._refund_global_use(uid, "image", reserved_day)
                raise
            data = result.content
            ext = media_extension(result.content_type)
            await interaction.followup.send(
                content=f"**Image generated · {used_provider.title()}** · {interaction.user.mention}\n{prompt[:900]}",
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
        speed = await _great_sage_speed(uid)
        if provider not in providers.catalog.VOICE_PROVIDERS:
            await interaction.followup.send("That voice provider is not enabled. Run /settings → Great Sage Voice again.", ephemeral=True)
            return
        if personal and not await ai_policy.media_provider_allowed_for_user(uid, "voice", provider):
            await interaction.followup.send(
                f"{provider} is not verified as a no-charge voice route for this account. "
                "Approve this provider in /settings → Great Sage Voice before using its personal key. "
                "Shared Great Sage Voice keys remain separate and subject to the shared daily limit.",
                ephemeral=True,
            )
            return
        environment_key = config.DEEPGRAM_API_KEY if provider == "deepgram" else None
        if not personal and not shared and not environment_key:
            provider_name = providers.catalog.VOICE_PROVIDERS[provider].name
            await interaction.followup.send(
                f"Connect your {provider_name} key in /settings under Great Sage Voice, or ask the operator to set a shared default.",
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
                VoiceRequest(model=model, credential=credential, text=text.strip(), speed=speed),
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
            await interaction.followup.send(embed=_voice_response_embed(provider, model, speed), file=discord.File(io.BytesIO(result.content), filename=filename))
        except media.MediaError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
        except gateway.GatewayError as exc:
            await interaction.followup.send(exc.user_message, ephemeral=True)
        except discord.HTTPException:
            log.exception("speech delivery failed user=%s provider=%s", uid, provider)
            await interaction.followup.send("The speech was generated, but Discord could not accept the attachment.", ephemeral=True)

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(MediaCog(bot))
