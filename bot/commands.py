"""All slash commands, context-menu actions and the @mention listener."""

import asyncio
import base64
import io
import json
import logging
import re
import time
import uuid
from pathlib import Path
from typing import Optional

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from bot import chat, dashboard_auth, voice as voice_settings
from bot.style_cog import STYLE_CHOICES, _LANGUAGE_PATTERN
from bot.command_registry import build_command_registry
from core.discord_invite import DISCORD_INVITE_PERMISSIONS, discord_invite_url
from core import (
    ai_policy,
    config,
    credentials,
    db,
    emoji_upload,
    gateway,
    global_route,
    history,
    icons,
    insights,
    insights_gif,
    keyguard,
    limits,
    models,
    personalities,
    provider_branding,
    providers,
    starter,
    vault,
)

log = logging.getLogger("ashen.commands")
EMBER = 0xE8590C

# Discord custom-emoji asset keys; resolve through core.icons at render time.
ICON_STATS = "chart"
ICON_CROWN = "star_fill"
ICON_ADD = "plus"
ICON_WEB = "globe"

PROVIDER_CHOICES = [app_commands.Choice(name=p, value=p) for p in gateway.PROVIDERS]


_PROVIDER_FALLBACK_EMOJI = provider_branding.PROVIDER_FALLBACK_EMOJI


_RUNTIME_EMOJI_FILE = Path("provider_emojis.json")
_EMOJI_ASSET_VERSION = "v7-media-provider-logo-assets"
BRAND_ICON_URL = "https://ashenai.freesrv.com/brand/ashenai-icon-on-dark-512.png"
BRAND_FOOTER = "AshenAI • Your Ultimate AI Companion"


def _brand_embed(title: str, description: str | None = None) -> discord.Embed:
    """Create a consistent AshenAI-orange embed using the official brand asset."""
    embed = discord.Embed(title=title, description=description, color=EMBER)
    embed.set_thumbnail(url=BRAND_ICON_URL)
    embed.set_footer(text=BRAND_FOOTER)
    return embed


def _load_runtime_provider_emojis() -> dict[str, str]:
    """Emoji IDs created at runtime by _sync_provider_emojis (if any)."""
    return provider_branding.load_runtime_emojis(_RUNTIME_EMOJI_FILE)


def _provider_emoji(provider: str):
    """Resolve the same uploaded branded Discord emoji for every setup category.

    Google AI Studio shares Gemini's branded application emoji. Missing assets
    remain blank rather than substituting Unicode or generic symbols.
    """
    provider = {"google": "gemini"}.get(provider, provider)
    emoji_id = provider_branding.get_provider_info(provider).get("emoji_id")
    if not emoji_id:
        emoji_id = _load_runtime_provider_emojis().get(provider)
    if emoji_id:
        try:
            numeric_id = int(emoji_id)
            if numeric_id <= 0:
                raise ValueError
            return discord.PartialEmoji(name=provider, id=numeric_id)
        except (TypeError, ValueError, OverflowError):
            log.warning("invalid cached provider emoji id provider=%s", provider)
    # Missing provider assets should not fall back to Unicode emoji.
    return None


def _normalize_model_id(model_name: str) -> str:
    """Collapse duplicated leading provider segments in model IDs."""
    normalized = "/".join(part.strip() for part in str(model_name).split("/"))
    parts = normalized.split("/")
    while len(parts) > 2 and parts[0].lower() == parts[1].lower():
        parts.pop(1)
    return "/".join(parts)


def _provider_model_label(provider: str, model_name: str) -> str:
    """Format a provider/model pair without duplicate provider text."""
    provider_key = str(provider).strip().lower()
    normalized = _normalize_model_id(model_name)
    if normalized.lower().startswith(f"{provider_key}/"):
        emoji = _provider_emoji(provider)
        return f"{emoji} {normalized}" if emoji else normalized
    return f"{provider_branding.provider_label(provider)} / {normalized}"


def _failure_hint(status: int | None, provider: str | None) -> str:
    """Concise next step for the most common recent failure status."""
    who = provider_branding.provider_label(provider) if provider else "The provider"
    if status == 503:
        return f"{who} is overloaded (503). Try `/settings model` for a free model or wait a moment."
    if status == 429:
        return f"{who} rate limit/quota (429). Switch to a free model with `/settings model`."
    if status == 402:
        return f"{who} has no credit (402). Switch to a free model with `/settings model`."
    if status in (401, 403):
        return "Your API key was rejected. Run `/settings panel` to reconnect it."
    if status == 404:
        return "That model was not found. Pick another with `/settings model`."
    if status in (502, 504):
        return f"The {who} gateway is unavailable ({status}). Try again shortly."
    return "Check your key with `/settings panel` and your model with `/settings model`."


PERSONA_CHOICES = [
    app_commands.Choice(name=k.replace("_", " ").title(), value=k)
    for k in personalities.PRESETS
] + [app_commands.Choice(name="Custom", value="custom")]
RETENTION_CHOICES = [
    app_commands.Choice(name="7 days", value=7),
    app_commands.Choice(name="30 days", value=30),
    app_commands.Choice(name="90 days", value=90),
    app_commands.Choice(name="forever", value=0),
]


def scope_for(channel_id: int) -> str:
    return f"ch:{channel_id}"


# ---------------- /settings panel ----------------


# Official key-creation pages. Only the currently selected provider is shown.
_PROVIDER_KEY_URLS = {
    "openrouter": "https://openrouter.ai/keys",
    "google": "https://aistudio.google.com/apikey",
    "gemini": "https://aistudio.google.com/apikey",
    "groq": "https://console.groq.com/keys",
    "openai": "https://platform.openai.com/api-keys",
    "anthropic": "https://console.anthropic.com/settings/keys",
    "deepseek": "https://platform.deepseek.com/api_keys",
    "mistral": "https://console.mistral.ai/api-keys/",
    "cohere": "https://dashboard.cohere.com/api-keys",
    "cloudflare": "https://dash.cloudflare.com/profile/api-tokens",
    "xai": "https://console.x.ai/",
    "together": "https://api.together.ai/settings/api-keys",
    "cerebras": "https://cloud.cerebras.ai/platform/",
    "meta": "https://llama.developer.meta.com/",
    "zhipu": "https://z.ai/manage-apikey/apikey-list",
    "aihorde": "https://aihorde.net/register",
    "deepgram": "https://console.deepgram.com/",
}


def _provider_key_link(provider: str) -> discord.ui.Button | None:
    """Build one official API-key link for the provider the user selected."""
    key = (provider or "").strip().lower()
    url = _PROVIDER_KEY_URLS.get(key)
    if not url:
        return None
    if key in {"google", "gemini"}:
        name = "Google AI Studio"
    else:
        name = provider_branding.get_provider_info(key).get("name", key.title())
    return discord.ui.Button(
        label=f"Get {name} API Key"[:80],
        style=discord.ButtonStyle.link,
        url=url,
    )


async def _replace_setup_card(interaction: discord.Interaction, view: discord.ui.LayoutView):
    """Show a private setup result, falling back if the source message vanished.

    Modal submissions may have no source message, and an ephemeral source can
    be deleted or expire before the modal completes. Components V2 layout
    views must be sent without legacy content/embed arguments.
    """
    source = getattr(interaction, "message", None)
    if source is not None:
        try:
            await source.edit(view=view)
            return
        except discord.NotFound:
            # The user may have dismissed/deleted the ephemeral setup card.
            pass
    await interaction.followup.send(view=view, ephemeral=True)


class SetupModal(discord.ui.Modal):
    def __init__(self, bot, provider: str, model: str | None = None):
        super().__init__(title=f"AshenAI setup: {provider}"[:45])
        self.bot, self.provider = bot, provider
        self.api_key = discord.ui.TextInput(
            label="API key",
            placeholder=("Cloudflare: 32_HEX_ACCOUNT_ID|API_TOKEN" if provider == "cloudflare" else "Paste your key (only you can see this window)"),
            min_length=8,
            max_length=300,
        )
        self.model = discord.ui.TextInput(
            label="Model name",
            default=model or models.default_free_model(provider) or "",
            placeholder="Exactly as written in your provider's docs",
            min_length=1,
            max_length=100,
        )
        self.free_tier_confirmation = None
        if models.free_tier_attestation(provider):
            self.free_tier_confirmation = discord.ui.TextInput(
                label="Confirm conditional Free tier",
                placeholder="Type FREE only if your provider dashboard confirms it",
                min_length=4,
                max_length=4,
                required=False,
            )
        self.paid_consent = discord.ui.TextInput(
            label="Paid / unverified model consent",
            placeholder="Type I AGREE to authorize this exact model (otherwise leave blank)",
            min_length=7,
            max_length=7,
            required=False,
        )
        self.add_item(self.api_key)
        self.add_item(self.model)
        if self.free_tier_confirmation is not None:
            self.add_item(self.free_tier_confirmation)
        self.add_item(self.paid_consent)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer()
        uid, provider = interaction.user.id, self.provider
        key, model = self.api_key.value.strip(), self.model.value.strip()
        from core import ai_policy
        billing_label = models.billing_label(provider, model)
        is_conditional_free = billing_label == "CONDITIONAL FREE" and bool(models.free_tier_attestation(provider))
        is_verified_free = billing_label == "FREE"
        conditional_free_attested = False
        grant_conditional_free_attestation = False
        grant_paid_model_consent = False
        if is_conditional_free:
            confirmation = getattr(self, "free_tier_confirmation", None)
            paid_consent = getattr(self, "paid_consent", None)
            if confirmation is not None and confirmation.value.strip().upper() == "FREE":
                grant_conditional_free_attestation = True
                conditional_free_attested = True
            elif paid_consent is not None and paid_consent.value.strip().upper() == "I AGREE":
                grant_paid_model_consent = True
            else:
                await _replace_setup_card(interaction, UnifiedSetupView(
                    self.bot, uid, mode="model", category="ai", provider=provider,
                    selected_model=model,
                    notice=(
                        f"{provider} / {model} is CONDITIONAL FREE. Type FREE only if your provider dashboard "
                        "confirms an eligible Free account, or type I AGREE if your account may be billed "
                        "and you authorize charges for this exact model."
                    )
                ))
                return
        elif not is_verified_free:
            consent = getattr(self, "paid_consent", None)
            if consent is None or consent.value.strip().upper() != "I AGREE":
                await _replace_setup_card(interaction, UnifiedSetupView(
                    self.bot, uid, mode="model", category="ai", provider=provider,
                    selected_model=model,
                    notice=(
                        f"{provider} / {model} is labelled {billing_label}. "
                        "It may incur provider charges. Reopen setup and type I AGREE in the consent field "
                        "to authorize this exact model; otherwise choose a verified Free model."
                    ),
                ))
                return
            grant_paid_model_consent = True
        already_authorized = await ai_policy.model_allowed_for_user(uid, provider, model)
        if not already_authorized and not (
            grant_conditional_free_attestation or grant_paid_model_consent
        ):
            await _replace_setup_card(interaction, UnifiedSetupView(
                self.bot, uid, mode="model", category="ai", provider=provider,
                selected_model=model,
                notice="This exact provider/model is not authorized. Choose a verified Free model or provide explicit consent."
            ))
            return
        billing_mode = "free" if is_verified_free or conditional_free_attested else "paid"
        try:
            existing_keys = await credentials.list_keys(uid, provider)
        except credentials.CredentialDecryptionError as exc:
            await _replace_setup_card(interaction, UnifiedSetupView(
                self.bot, uid, mode="model", category="ai", provider=provider,
                selected_model=model, notice=str(exc),
            ))
            return
        if any(item["key"] == key for item in existing_keys):
            await _replace_setup_card(interaction, UnifiedSetupView(
                self.bot, uid, mode="model", category="ai", provider=provider,
                selected_model=model,
                notice="That exact key is already saved. Use /settings keys to manage existing credentials.",
            ))
            return
        if len(existing_keys) >= credentials.MAX_KEYS_PER_PROVIDER:
            await _replace_setup_card(interaction, UnifiedSetupView(
                self.bot, uid, mode="model", category="ai", provider=provider,
                selected_model=model,
                notice=f"You already have the maximum of {credentials.MAX_KEYS_PER_PROVIDER} keys for this provider. Remove a retired key with /settings keys first.",
            ))
            return
        try:
            usage = await providers.chat.test_connection(
                self.bot.http_session, provider, model, key,
                billing_mode=billing_mode,
                free_tier_attested=conditional_free_attested,
            )
        except gateway.GatewayError as exc:
            await _replace_setup_card(interaction, UnifiedSetupView(
                self.bot, uid, mode="model", category="ai", provider=provider,
                selected_model=model,
                notice=f"Connection test failed. Nothing was saved. {exc.user_message}",
            ))
            return
        try:
            await credentials.add_key(uid, provider, key)
        except ValueError as exc:
            await _replace_setup_card(interaction, UnifiedSetupView(
                self.bot, uid, mode="model", category="ai", provider=provider,
                selected_model=model,
                notice=f"Key not saved. Your existing credentials were left unchanged. {exc}",
            ))
            return
        # Persist new authorization only after the real provider test and
        # encrypted key save succeed. Failed setup must not leave a consent grant.
        if grant_conditional_free_attestation:
            await ai_policy.set_free_tier_attestation(uid, provider, True)
        if grant_paid_model_consent:
            await ai_policy.set_paid_model_consent(uid, provider, model, True)
        now = int(time.time())
        await db.execute(
            "INSERT INTO users(user_id, provider, model, created_at) VALUES(?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET provider=excluded.provider, model=excluded.model",
            (uid, provider, model, now),
        )
        order_key = f"ai_provider_order:{uid}"
        order_row = await db.fetchone("SELECT value FROM meta WHERE key=?", (order_key,))
        try:
            provider_order = json.loads(order_row["value"]) if order_row and order_row["value"] else []
        except (TypeError, ValueError):
            provider_order = []
        if not isinstance(provider_order, list):
            provider_order = []
        provider_order = [provider] + [
            item for item in provider_order
            if isinstance(item, str) and item in gateway.PROVIDERS and item != provider
        ]
        await db.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (order_key, json.dumps(provider_order[:len(gateway.PROVIDERS)])),
        )
        await chat.record_usage(uid, provider, model, usage, "success")
        await insights.record_event(uid, "setup_completed")
        await _replace_setup_card(interaction, UnifiedSetupView(
            self.bot, uid, mode="done", category="ai", provider=provider,
            selected_model=model,
        ))

    async def on_error(self, interaction: discord.Interaction, error: Exception):
        log.error("setup modal failed: %s", type(error).__name__)
        try:
            await _replace_setup_card(interaction, UnifiedSetupView(
                self.bot, interaction.user.id, mode="model",
                category="ai", provider=self.provider,
                notice="Setup failed. Nothing was saved. Please check your details and try again.",
            ))
        except discord.HTTPException:
            log.exception("could not restore setup card after modal error")




class ExistingProviderAuthorizationModal(discord.ui.Modal):
    """Grant billing consent for a model/provider without replacing saved keys."""

    def __init__(self, setup_view, model: str):
        self.setup_view = setup_view
        self.model = model
        super().__init__(title="Authorize model change")
        self.confirmation = discord.ui.TextInput(
            label="Billing authorization",
            placeholder="Type FREE (eligible conditional tier) or I AGREE",
            min_length=4,
            max_length=7,
        )
        self.add_item(self.confirmation)

    async def on_submit(self, interaction: discord.Interaction):
        view = self.setup_view
        uid, provider, category = view.owner_id, view.provider, view.category
        answer = self.confirmation.value.strip().upper()
        try:
            if category == "ai":
                label = models.billing_label(provider, self.model)
                if label == "CONDITIONAL FREE" and answer == "FREE":
                    await ai_policy.set_free_tier_attestation(uid, provider, True)
                elif answer == "I AGREE":
                    await ai_policy.set_paid_model_consent(uid, provider, self.model, True)
                else:
                    await interaction.response.send_message(
                        "No authorization was saved. Type FREE only if your provider dashboard confirms an eligible Free tier, or type I AGREE to authorize charges for this exact model.",
                        ephemeral=True,
                    )
                    return
                allowed = await ai_policy.model_allowed_for_user(uid, provider, self.model)
            else:
                if answer != "I AGREE":
                    await interaction.response.send_message(
                        "No authorization was saved. Type I AGREE only if you authorize possible charges for this media provider.",
                        ephemeral=True,
                    )
                    return
                await ai_policy.set_paid_media_consent(uid, category, provider, True)
                allowed = await ai_policy.media_provider_allowed_for_user(uid, category, provider)
            if not allowed:
                await interaction.response.send_message(
                    "The provider policy still does not allow this selection. Your saved credential was not changed.",
                    ephemeral=True,
                )
                return
            await interaction.response.defer(ephemeral=True, thinking=True)
            await view._save_existing_model(
                interaction, self.model, authorization_confirmed=True
            )
        except Exception as exc:
            log.warning("existing provider model authorization failed category=%s provider=%s type=%s", category, provider, type(exc).__name__)
            if interaction.response.is_done():
                await interaction.followup.send(
                    "Authorization could not be saved. Your existing provider key and model selection were left unchanged.",
                    ephemeral=True,
                )
            else:
                await interaction.response.send_message(
                    "Authorization could not be saved. Your existing provider key and model selection were left unchanged.",
                    ephemeral=True,
                )



class CredentialSelect(discord.ui.Select):
    def __init__(self, parent):
        self.parent_view = parent
        options = []
        for index, item in enumerate(parent.keys[:25]):
            role = "Primary" if index == 0 else "Backup"
            kind = "Legacy / OAuth" if item["id"] == "legacy" else "Managed"
            created = time.strftime("%Y-%m-%d", time.gmtime(item["created_at"])) if item.get("created_at") else "Unknown date"
            options.append(discord.SelectOption(
                label="{} · {}".format(role, kind)[:100],
                value=item["id"],
                description="Added {}".format(created)[:100],
                default=item["id"] == parent.selected_id,
            ))
        super().__init__(
            placeholder="Select a saved credential",
            min_values=1,
            max_values=1,
            options=options,
        )

    async def callback(self, interaction: discord.Interaction):
        self.parent_view.selected_id = self.values[0]
        await interaction.response.edit_message(
            embed=self.parent_view.build_embed(), view=self.parent_view
        )


class ManageKeysView(discord.ui.View):
    """Private per-provider key rotation controls; never displays key material."""

    def __init__(self, bot, owner_id: int, provider: str, keys: list[dict], model: str | None = None):
        super().__init__(timeout=300)
        self.bot = bot
        self.owner_id = owner_id
        self.provider = provider
        self.keys = keys
        self.model = model
        self.selected_id = keys[0]["id"] if keys else None
        if keys:
            self.add_item(CredentialSelect(self))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "These credential controls belong to another user.", ephemeral=True
            )
            return False
        return True

    def build_embed(self) -> discord.Embed:
        lines = []
        for index, item in enumerate(self.keys):
            role = "Primary" if index == 0 else "Backup"
            kind = "Legacy / OAuth" if item["id"] == "legacy" else "Managed credential"
            created = time.strftime("%Y-%m-%d", time.gmtime(item["created_at"])) if item.get("created_at") else "Unknown"
            last_used = (
                time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(int(item["last_used"])))
                if item.get("last_used") else "Not recorded"
            )
            selected = " (selected)" if item["id"] == self.selected_id else ""
            lines.append("**{}. {}** · {}{}\n- Added: {} · Last used: {}".format(
                index + 1, role, kind, selected, created, last_used
            ))
        description = "\n\n".join(lines) or "No saved keys for this provider."
        description += "\n\n-# API keys are never displayed. Secrets stay encrypted at rest."
        return discord.Embed(
            title="{} · Saved keys".format(provider_branding.provider_label(self.provider)),
            description=description[:4000],
            color=EMBER,
        )

    async def _reload(self, interaction: discord.Interaction):
        keys = await credentials.list_keys(self.owner_id, self.provider)
        if not keys:
            await interaction.response.edit_message(
                content="No saved credentials remain for this provider.",
                embed=None,
                view=None,
            )
            return
        refreshed = ManageKeysView(
            self.bot, self.owner_id, self.provider, keys, self.model
        )
        await interaction.response.edit_message(
            embed=refreshed.build_embed(), view=refreshed
        )

    @discord.ui.button(label="Make primary", style=discord.ButtonStyle.success)
    async def make_primary(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.selected_id or self.selected_id == "legacy":
            await interaction.response.send_message(
                "Legacy credentials remain as compatibility fallbacks. Add a managed key to choose a new primary.",
                ephemeral=True,
            )
            return
        changed = await credentials.set_primary(
            self.owner_id, self.provider, self.selected_id
        )
        if not changed:
            await interaction.response.send_message(
                "That credential is no longer available. Refresh /settings keys and try again.",
                ephemeral=True,
            )
            return
        await self._reload(interaction)

    @discord.ui.button(label="Remove selected", style=discord.ButtonStyle.danger)
    async def remove_selected(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.selected_id:
            await interaction.response.send_message("Select a credential first.", ephemeral=True)
            return
        credential_id = self.selected_id
        removed = await credentials.remove_key(
            self.owner_id, self.provider, credential_id
        )
        if not removed:
            await interaction.response.send_message(
                "That credential could not be removed. Refresh /settings keys and try again.",
                ephemeral=True,
            )
            return
        if credential_id == "legacy" and self.provider == "openrouter":
            await db.execute(
                "DELETE FROM openrouter_oauth_sessions WHERE user_id=?",
                (self.owner_id,),
            )
            await db.execute(
                "DELETE FROM meta WHERE key IN (?,?)",
                (f"openrouter_oauth:{self.owner_id}", f"openrouter_oauth_auto:{self.owner_id}"),
            )
        remaining = await credentials.list_keys(self.owner_id, self.provider)
        if not remaining:
            await db.execute(
                "UPDATE users SET provider=NULL,model=NULL WHERE user_id=? AND provider=?",
                (self.owner_id, self.provider),
            )
            order_key = "ai_provider_order:{}".format(self.owner_id)
            row = await db.fetchone("SELECT value FROM meta WHERE key=?", (order_key,))
            try:
                order = json.loads(row["value"]) if row and row["value"] else []
            except (TypeError, ValueError):
                order = []
            order = [value for value in order if value != self.provider] if isinstance(order, list) else []
            await db.execute(
                "INSERT INTO meta(key,value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (order_key, json.dumps(order)),
            )
            await interaction.response.edit_message(
                content="The selected key was removed. No credentials remain for this provider.",
                embed=None,
                view=None,
            )
            return
        refreshed = ManageKeysView(
            self.bot, self.owner_id, self.provider, remaining, self.model
        )
        await interaction.response.edit_message(
            embed=refreshed.build_embed(), view=refreshed
        )

    @discord.ui.button(label="Add another key", style=discord.ButtonStyle.primary)
    async def add_backup(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(
            SetupModal(self.bot, self.provider, self.model)
        )


class SetupModelSelectView(discord.ui.View):
    """Model dropdown for the selected provider catalogue."""

    def __init__(self, bot, provider: str, owner_id: int, selected_model: str | None = None, model_names: list[str] | None = None):
        super().__init__(timeout=180)
        self.bot = bot
        self.provider = provider
        self.owner_id = owner_id
        self.selected_model = selected_model or models.default_free_model(provider)
        self.select = discord.ui.Select(
            placeholder="Choose a model",
            options=self.model_options(provider, self.selected_model, model_names),
        )
        self.select.callback = self.on_select
        self.add_item(self.select)
        key_link = _provider_key_link(provider)
        if key_link is not None:
            self.add_item(key_link)

    @staticmethod
    def model_options(provider: str, selected_model: str | None = None, model_names: list[str] | None = None) -> list[discord.SelectOption]:
        ordered: list[str] = []
        source = model_names if model_names is not None else list(dict.fromkeys(models.free_models(provider) + models.catalog(provider)))
        for model in source:
            if model not in ordered:
                ordered.append(model)
        default = selected_model or models.default_free_model(provider)
        return [
            discord.SelectOption(
                label=model[:100], value=model[:100],
                description=(f"[{models.billing_label(provider, model)}] " + models.model_description(provider, model))[:100],
                default=model == default,
            )
            for model in ordered[:25]
        ]

    async def on_select(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Please use your own /settings panel menu.", ephemeral=True)
            return
        selected = self.select.values[0] if self.select.values else self.selected_model
        await interaction.response.send_modal(SetupModal(self.bot, self.provider, model=selected))


# The provider catalogue is the single source of truth for media providers and models.
def _is_configured_owner(user_id: int) -> bool:
    try:
        return bool(config.OWNER_ID) and int(config.OWNER_ID) == int(user_id)
    except (TypeError, ValueError):
        return False


MEDIA_MODELS = {
    "image": {key: list(spec.models) for key, spec in providers.catalog.IMAGE_PROVIDERS.items()},
    "voice": {key: list(spec.models) for key, spec in providers.catalog.VOICE_PROVIDERS.items()},
}


def _provider_billing_label(provider: str) -> str:
    """Summarize the provider's catalog billing labels without hiding mixed plans."""
    labels = {models.billing_label(provider, model) for model in models.catalog(provider)}
    if not labels:
        return "UNVERIFIED"
    return next(iter(labels)) if len(labels) == 1 else "MIXED"


async def _setup_model_names_for_user(user_id: int, provider: str):
    """Return catalog model IDs; each is individually gated by billing consent in setup."""
    from core import ai_policy

    candidates = list(dict.fromkeys(models.catalog(provider)))
    notice = (
        "Models are labelled individually: FREE, CONDITIONAL FREE, PAID, or UNVERIFIED. "
        "Conditional Free routes require account-tier confirmation; paid or unverified models "
        "require explicit consent for that exact model before the key is tested or saved."
    )
    return candidates, notice


def _media_provider_gallery(service: str) -> list[discord.Embed]:
    """Build a branded provider gallery so every image/voice option is visible."""
    registry = (
        providers.catalog.IMAGE_PROVIDERS
        if service == "image"
        else providers.catalog.VOICE_PROVIDERS
    )
    label = "Imagine" if service == "image" else "Great Sage Voice"
    embeds: list[discord.Embed] = []
    for key, spec in registry.items():
        model_lines = "\n".join(
            f"• **{model}** — {description}"
            for model, description in spec.models[:4]
        )
        card = discord.Embed(
            title=spec.name,
            description=(
                f"{spec.description}\n\n"
                f"**Available models**\n{model_lines or 'Choose a model after selecting this provider.'}\n\n"
                "Select this provider from the menu below to configure and test your own API key."
            ),
            color=EMBER,
        )
        card.set_author(name=f"AshenAI • {label} Providers", icon_url=BRAND_ICON_URL)
        card.set_thumbnail(
            url=spec.logo_url or provider_branding.logo_url(key) or BRAND_ICON_URL
        )
        card.set_footer(text="Provider logo belongs to its respective owner • AshenAI Setup")
        embeds.append(card)
    return embeds[:9]


class MediaCredentialModal(discord.ui.Modal):
    """Test a selected media provider/model before saving credentials."""

    def __init__(self, service: str, provider: str, model: str, bot, *, global_default: bool = False, setup_context: dict | None = None):
        self.service, self.provider, self.model, self.bot = service, provider, model, bot
        self.global_default = global_default
        self.setup_context = setup_context or {"owner_id": None, "category": service, "provider": provider, "global_default": global_default}
        label = "Shared Default" if global_default else ("Image Generation" if service == "image" else "Great Sage Voice")
        provider_name = {
            "cloudflare": "Cloudflare Workers AI",
            "zhipu": "Z.AI",
            "aihorde": "AI Horde",
            "deepgram": "Deepgram",
            "fal": "fal.ai",
        }.get(provider, provider)
        super().__init__(title=f"{label}: {provider_name}"[:45])
        self.account_id = None
        self.api_key = None
        self.model_input = None
        if provider == "cloudflare":
            self.account_id = discord.ui.TextInput(
                label="Cloudflare Account ID", min_length=32, max_length=32,
                placeholder="32-character hexadecimal account ID",
            )
            self.api_key = discord.ui.TextInput(
                label="Cloudflare API token", min_length=8, max_length=300,
                placeholder="Workers AI Run permission · Workers Free for capped no-charge usage",
            )
            self.add_item(self.account_id)
            self.add_item(self.api_key)
        elif provider != "aihorde":
            label = {"zhipu": "Z.AI API key", "deepgram": "Deepgram API key", "fal": "fal.ai API key"}.get(provider, f"{provider} API key")
            self.api_key = discord.ui.TextInput(
                label=label, min_length=8, max_length=300,
                placeholder="Paste your API key; provider quota and billing depend on your account",
            )
            self.add_item(self.api_key)
        else:
            self.api_key = discord.ui.TextInput(
                label="AI Horde API key (optional)", min_length=0, max_length=300,
                required=False, placeholder="Leave blank to use the anonymous free queue",
            )
            self.add_item(self.api_key)
        self.paid_consent = discord.ui.TextInput(
            label="Paid / plan-dependent consent",
            placeholder="Type I AGREE to authorize this provider (otherwise leave blank)",
            min_length=7, max_length=7, required=False,
        )
        self.add_item(self.paid_consent)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        uid = interaction.user.id
        if self.global_default and (not config.OWNER_ID or uid != int(config.OWNER_ID)):
            await interaction.followup.send("Only the configured AshenAI owner can change shared media defaults.", ephemeral=True)
            return
        grant_media_consent = False
        if not self.global_default and not await ai_policy.media_provider_allowed_for_user(uid, self.service, self.provider):
            consent = getattr(self, "paid_consent", None)
            if consent is None or consent.value.strip().upper() != "I AGREE":
                await interaction.followup.send(
                    f"{self.provider} is labelled {ai_policy.media_billing_label(self.service, self.provider)}. "
                    "It may incur provider charges. Type I AGREE in this private setup form to authorize this provider for this media service.",
                    ephemeral=True,
                )
                return
            grant_media_consent = True
        storage_user_id = int(config.OWNER_ID) if self.global_default else uid
        storage_provider = (
            f"global_media_{self.service}_{self.provider}"
            if self.global_default else f"media_{self.service}_{self.provider}"
        )
        secret = (
            self.account_id.value.strip() + "|" + self.api_key.value.strip()
            if self.provider == "cloudflare"
            else (self.api_key.value.strip() if self.api_key else "")
        )
        # Never save credentials until the selected model has actually responded
        # with a valid image/audio payload.
        try:
            if self.service == "image":
                pseudonymous_user_id = vault.keyed_fingerprint(str(uid), "zai-image-user-v1")
                await providers.image.test_connection(
                    self.bot.http_session, self.provider, self.model, secret,
                    user_id=pseudonymous_user_id,
                )
            else:
                await providers.voice.test_connection(self.bot.http_session, self.provider, self.model, secret)
        except Exception as exc:
            from core.media import MediaError
            if isinstance(exc, MediaError):
                detail = str(exc)
            else:
                log.warning("media provider connection test failed service=%s provider=%s type=%s", self.service, self.provider, type(exc).__name__)
                detail = "The provider could not complete the test request. Check the key, account permissions, available quota, billing status, and try again."
            embed = _brand_embed(
                f"{icons.custom('x_circle', '❌')} Connection test failed",
                f"Nothing was saved.\n\n{detail}",
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return

        try:
            if secret:
                ciphertext, nonce = vault.encrypt(secret, storage_user_id, storage_provider)
                now = int(time.time())
                await db.execute(
                    "INSERT INTO user_keys(user_id, provider, ciphertext, nonce, key_version, created_at) "
                    "VALUES(?,?,?,?,?,?) ON CONFLICT(user_id, provider) DO UPDATE SET "
                    "ciphertext=excluded.ciphertext, nonce=excluded.nonce, "
                    "key_version=excluded.key_version, created_at=excluded.created_at",
                    (storage_user_id, storage_provider, ciphertext, nonce, vault.KEY_VERSION, now),
                )
            if self.global_default:
                await db.execute(
                    "INSERT INTO meta(key, value) VALUES(?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (f"media_global_provider:{self.service}", self.provider),
                )
                await db.execute(
                    "INSERT INTO meta(key, value) VALUES(?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (f"media_global_model:{self.service}", self.model),
                )
            else:
                await db.execute(
                    "INSERT INTO meta(key, value) VALUES(?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (f"media_provider:{self.service}:{uid}", self.provider),
                )
                await db.execute(
                    "INSERT INTO meta(key, value) VALUES(?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (f"media_model:{self.service}:{uid}", self.model),
                )
            if grant_media_consent:
                await ai_policy.set_paid_media_consent(
                    uid, self.service, self.provider, True
                )
        except Exception as exc:
            log.exception("media credential save failed user=%s type=%s", uid, type(exc).__name__)
            embed = _brand_embed(
                f"{icons.custom('x_circle', '❌')} Secure save failed",
                "The provider test worked, but credentials could not be saved. Your previous setup was left unchanged.",
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return
        embed = _brand_embed(
            f"{icons.custom('check_circle', '✅')} Connection successful",
            (
                f"**{self.provider.title()}** · {self.model} is now selected as "
                f"{'the shared default for everyone' if self.global_default else 'your personal provider'} "
                f"for **{self.service}**.\n\n"
                "Your Great Sage voice or image provider is ready to use."
            ),
        )
        await interaction.followup.send(embed=embed, ephemeral=True)

    async def on_error(self, interaction: discord.Interaction, error: Exception):
        log.error("media setup modal failed type=%s", type(error).__name__)
        embed = _brand_embed(
            f"{icons.custom('x_circle', '❌')} Media setup failed",
            "Something went wrong. Your credentials were not saved. Please try again.",
        )
        if interaction.response.is_done():
            await interaction.followup.send(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message(embed=embed, ephemeral=True)



class MediaModelSelectView(discord.ui.View):
    """Compact model picker with provider branding."""

    def __init__(self, service: str, provider: str, owner_id: int, bot, model_names: list[str] | None = None, *, global_default: bool = False):
        super().__init__(timeout=180)
        self.service, self.provider, self.owner_id, self.bot = service, provider, owner_id, bot
        self.global_default = bool(global_default and _is_configured_owner(owner_id))
        choices = MEDIA_MODELS[service][provider]
        if model_names is not None:
            choices = [choice for choice in choices if choice[0] in model_names]
        self.select = discord.ui.Select(
            placeholder="Choose a model or voice",
            options=[
                discord.SelectOption(label=model[:100], value=model, description=description[:100], default=index == 0)
                for index, (model, description) in enumerate(choices)
            ],
        )
        self.select.callback = self.on_select
        self.add_item(self.select)
        key_link = _provider_key_link(provider)
        if key_link is not None:
            self.add_item(key_link)

    async def on_select(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Please use your own /settings panel menu.", ephemeral=True)
            return
        model = self.select.values[0]
        await interaction.response.send_modal(MediaCredentialModal(
            self.service, self.provider, model, self.bot,
            global_default=self.global_default,
        ))


class MediaProviderPicker(discord.ui.View):
    """Branded provider buttons with visible artwork and provider-logo emojis.

    Discord select menus cannot render full provider images. The gallery embeds
    sent with this view show each provider's logo; buttons use the matching
    uploaded application emoji, with a recognizable fallback glyph.
    """

    _FALLBACK_MARKS = {
        "cloudflare": "☁️",
        "deepgram": "◉",
        "zhipu": "✧",
        "aihorde": "🎨",
    }

    def __init__(self, service: str, bot, owner_id: int, providers_list: list[str] | None = None):
        super().__init__(timeout=180)
        self.service, self.bot, self.owner_id = service, bot, owner_id
        registry = providers.catalog.IMAGE_PROVIDERS if service == "image" else providers.catalog.VOICE_PROVIDERS
        links = {
            "cloudflare": ("Cloudflare API", "https://dash.cloudflare.com/"),
            "zhipu": ("Z.AI API", "https://z.ai/manage-apikey/apikey-list"),
            "aihorde": ("AI Horde", "https://aihorde.net/register"),
            "deepgram": ("Deepgram", "https://console.deepgram.com/"),
        }
        available = []
        for key, spec in registry.items():
            if providers_list is not None and key not in providers_list:
                continue
            available.append((key, spec))
        for index, (key, spec) in enumerate(available):
            button = discord.ui.Button(
                label=spec.name[:80],
                style=discord.ButtonStyle.secondary,
                emoji=_provider_emoji(key) or self._FALLBACK_MARKS.get(key, "✦"),
                row=min(index, 4),
            )

            async def choose_provider(interaction: discord.Interaction, provider: str = key):
                await self._open_provider(interaction, provider)

            button.callback = choose_provider
            self.add_item(button)

        link_row = 3 if len(available) <= 3 else 4
        for key, _spec in available:
            if key in links:
                label, url = links[key]
                self.add_item(
                    discord.ui.Button(
                        label=label,
                        style=discord.ButtonStyle.link,
                        url=url,
                        row=link_row,
                    )
                )

    async def _open_provider(self, interaction: discord.Interaction, provider: str):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Please use your own /settings panel menu.", ephemeral=True)
            return
        service_label = "Image Generation" if self.service == "image" else "Great Sage Voice"
        registry = providers.catalog.IMAGE_PROVIDERS if self.service == "image" else providers.catalog.VOICE_PROVIDERS
        spec = registry.get(provider)
        if spec is None:
            await interaction.response.send_message("That provider is no longer available. Reopen /settings panel and try again.", ephemeral=True)
            return
        embed = _brand_embed(
            f"AshenAI • {service_label}",
            (
                f"**{spec.name}**\n{spec.description}\n"
                "Choose a model below. You'll enter your credential privately and AshenAI will test it before saving. "
                "Credentials are encrypted and failed tests do not replace your saved setup."
            ),
        )
        embed.set_thumbnail(url=spec.logo_url or provider_branding.logo_url(provider) or BRAND_ICON_URL)
        embed.set_author(name="AshenAI Setup", icon_url=BRAND_ICON_URL)
        await interaction.response.send_message(
            embed=embed,
            view=MediaModelSelectView(self.service, provider, self.owner_id, self.bot),
            ephemeral=True,
        )


class ProviderPicker(discord.ui.View):
    def __init__(self, bot, providers_list: list[str] | None = None, owner_id: int | None = None):
        """__init__ command."""
        super().__init__(timeout=180)
        self.bot = bot
        self.owner_id = owner_id
        self.provider_keys = providers_list or gateway.PROVIDERS
        self.select = discord.ui.Select(
            placeholder="Choose your AI provider",
            options=[
                discord.SelectOption(
                    label=provider_branding.get_provider_info(p).get("name", p.title())[:100],
                    value=p,
                    emoji=_provider_emoji(p),
                    description=provider_branding.get_provider_info(p).get("description", "")[:100] or None,
                )
                for p in self.provider_keys
            ],
        )
        self.select.callback = self.on_select
        self.add_item(self.select)
        image_button = discord.ui.Button(
            label="Set up Imagine API", style=discord.ButtonStyle.secondary,
            emoji=icons.emoji("image", "🖼️"),
        )
        image_button.callback = self.on_image_setup
        self.add_item(image_button)
        voice_button = discord.ui.Button(
            label="Set up Great Sage Voice API", style=discord.ButtonStyle.secondary,
            emoji=icons.emoji("spark", "🎙️"),
        )
        voice_button.callback = self.on_voice_setup
        self.add_item(voice_button)

    async def on_image_setup(self, interaction: discord.Interaction):
        embed = _brand_embed(
            f"{icons.custom('image', '🖼️')} AshenAI • Image Generation",
            "Choose a supported provider, select its model, and test the connection before saving your key. Provider quota and billing depend on your account plan.",
        )
        await interaction.response.send_message(
            embeds=[embed, *_media_provider_gallery("image")],
            view=MediaProviderPicker("image", self.bot, interaction.user.id),
            ephemeral=True,
        )

    async def on_voice_setup(self, interaction: discord.Interaction):
        await interaction.response.send_modal(
            MediaCredentialModal(
                "voice", "deepgram", "flux-cliff-en", self.bot
            )
        )

    async def on_error(
        self, interaction: discord.Interaction, error: Exception, item
    ) -> None:
        log.exception("provider picker failed error=%s", type(error).__name__)
        embed = _brand_embed(
            f"{icons.custom('x_circle', '❌')} Setup menu error",
            "Something went wrong. Run the setup command again in a moment.",
        )
        try:
            if interaction.response.is_done():
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed, ephemeral=True)
        except discord.HTTPException:
            log.exception("provider picker error reply failed")

    async def on_select(self, interaction: discord.Interaction):
        if self.owner_id is not None and interaction.user.id != self.owner_id:
            await interaction.response.send_message("Please use your own /settings panel menu.", ephemeral=True)
            return
        provider = self.select.values[0]
        if provider == "openrouter":
            # OpenRouter can be connected with a pasted API key or through the
            # local OpenRouter OAuth connection, so ask which one rather than opening the key modal.
            # OAuth state lives in `meta` and decides whether Disconnect shows.
            await interaction.response.defer(ephemeral=True)
            row = await db.fetchone(
                "SELECT 1 FROM meta WHERE key=?",
                (f"openrouter_oauth:{interaction.user.id}",),
            )
            # OAuth completion happens in the browser. Verify the remote
            # credential on the next /settings panel visit before showing Connected.
            try:
                oauth_key = await chat.load_oauth_key(interaction.user.id)
                if not oauth_key:
                    row = None
            except chat.UserError:
                row = None
            embed = _brand_embed(
                "AshenAI • OpenRouter",
                "Choose how you'd like to connect your OpenRouter account. You can paste a key or use the secure OAuth flow.",
            )
            await interaction.followup.send(
                embed=embed,
                view=OpenRouterPicker(self.bot, connected=bool(row)),
                ephemeral=True,
            )
            return
        model_names, notice = await _setup_model_names_for_user(interaction.user.id, provider)
        if model_names == []:
            await interaction.response.send_message(
                "No models are currently listed for this provider. Search the catalog or enter a custom model ID.",
                ephemeral=True,
            )
            return
        description = "Choose a model below. You can edit the model name in the private API-key window."
        if notice:
            description += "\n\n" + notice
        embed = _brand_embed(
            f"{icons.custom('logo_flame', '🔥')} AshenAI • {provider_branding.provider_label(provider)}",
            description,
        )
        embed.set_thumbnail(url=provider_branding.logo_url(provider) or BRAND_ICON_URL)
        await interaction.response.send_message(
            embed=embed,
            view=SetupModelSelectView(
                self.bot, provider, interaction.user.id, model_names=model_names
            ),
            ephemeral=True,
        )


class AIProviderPriorityView(discord.ui.View):
    """Let a user choose which of their saved free providers is primary."""

    def __init__(self, owner_id: int, provider_keys: list[str]):
        super().__init__(timeout=180)
        self.owner_id = owner_id
        self.provider_keys = provider_keys
        self.select = discord.ui.Select(
            placeholder="Choose your primary AI provider",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(
                    label=provider_branding.get_provider_info(key).get("name", key.title())[:100],
                    value=key,
                    description="Per-model consent-eligible provider"[:100],
                    emoji=_provider_emoji(key) or icons.emoji(key),
                )
                for key in provider_keys[:25]
            ],
        )
        self.select.callback = self.on_select
        self.add_item(self.select)

    async def on_select(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Please use your own /settings panel menu.", ephemeral=True)
            return
        provider = self.select.values[0]
        from core import ai_policy
        model = None
        if provider in gateway.PROVIDERS:
            for candidate_model in models.catalog(provider):
                if await ai_policy.model_allowed_for_user(self.owner_id, provider, candidate_model):
                    model = candidate_model
                    break
        if not model:
            await interaction.response.send_message(
                "That provider no longer has a model authorized for this account. Reopen /settings panel to review its billing label and consent.",
                ephemeral=True,
            )
            return
        order_key = f"ai_provider_order:{self.owner_id}"
        row = await db.fetchone("SELECT value FROM meta WHERE key=?", (order_key,))
        try:
            previous = json.loads(row["value"]) if row and row["value"] else []
        except (TypeError, ValueError):
            previous = []
        if not isinstance(previous, list):
            previous = []
        order = [provider] + [
            key for key in previous
            if isinstance(key, str) and key in self.provider_keys and key != provider
        ] + [key for key in self.provider_keys if key != provider and key not in previous]
        await db.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (order_key, json.dumps(order[:len(gateway.PROVIDERS)])),
        )
        await db.execute(
            "INSERT INTO users(user_id, provider, model, created_at) VALUES(?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET provider=excluded.provider, model=excluded.model",
            (self.owner_id, provider, model, int(time.time())),
        )
        await interaction.response.send_message(
            f"Primary provider set to **{provider_branding.provider_label(provider)} / {model}**. "
            "Other connected free-tier providers remain in automatic fallback order.",
            ephemeral=True,
        )


async def _setup_connected_providers(user_id: int, category: str) -> set[str]:
    """Return provider IDs with a saved per-user connection; never decrypt keys."""
    uid = int(user_id)
    if category == "ai":
        rows = await db.fetchall(
            "SELECT provider FROM user_keys WHERE user_id=? "
            "UNION SELECT provider FROM provider_credentials WHERE user_id=? AND enabled=1",
            (uid, uid),
        )
        connected = {
            str(row["provider"]) for row in rows
            if row["provider"] in gateway.PROVIDERS
        }
        if await chat.has_oauth_marker(uid):
            connected.add("openrouter")
        return connected

    if category not in {"image", "voice"}:
        return set()
    prefix = f"media_{category}_"
    rows = await db.fetchall(
        "SELECT provider FROM user_keys WHERE user_id=? AND provider LIKE ?",
        (uid, prefix + "%"),
    )
    connected = {
        str(row["provider"])[len(prefix):] for row in rows
        if str(row["provider"] or "").startswith(prefix)
    }
    selected = await db.fetchone(
        "SELECT value FROM meta WHERE key=?",
        (f"media_provider:{category}:{uid}",),
    )
    selected_provider = str(selected["value"]) if selected and selected["value"] else None
    registry = (
        providers.catalog.IMAGE_PROVIDERS if category == "image"
        else providers.catalog.VOICE_PROVIDERS
    )
    if selected_provider == "aihorde" or (
        selected_provider in connected and selected_provider in registry
    ):
        connected.add(selected_provider)
    return connected


async def _setup_connection_status(user_id: int) -> dict[str, str]:
    """Summarize saved setup state without decrypting or exposing credentials.

    This is a presence indicator, not a live health probe. A saved key can
    later expire or lose quota, so the UI deliberately avoids claiming that
    every stored connection is currently healthy.
    """
    ai_rows = await db.fetchall(
        "SELECT provider FROM user_keys WHERE user_id=? "
        "UNION SELECT provider FROM provider_credentials WHERE user_id=? AND enabled=1",
        (int(user_id), int(user_id)),
    )
    ai_providers = {
        str(row["provider"]) for row in ai_rows
        if row["provider"] in gateway.PROVIDERS
    }
    if await chat.has_oauth_marker(int(user_id)):
        ai_providers.add("openrouter")

    result = {
        "ai": (
            f"Already set up · {len(ai_providers)} provider(s) connected"
            if ai_providers else "Not set up · add an AI provider key"
        )
    }
    identity_row = await db.fetchone(
        "SELECT personality, custom_prompt FROM users WHERE user_id=?",
        (int(user_id),),
    )
    selected_identity = str(identity_row["personality"]) if identity_row and identity_row["personality"] else "great_sage"
    if selected_identity == "custom" and identity_row and identity_row["custom_prompt"]:
        identity_label = str(identity_row["custom_prompt"]).splitlines()[0].removeprefix("You are ").rstrip(".")
    else:
        identity_label = "Great Sage (default)" if selected_identity == "great_sage" else selected_identity.replace("_", " ").title()
    result["identity"] = f"Configured · {identity_label}"

    for service in ("image", "voice"):
        prefix = f"media_{service}_"
        rows = await db.fetchall(
            "SELECT provider FROM user_keys WHERE user_id=? AND provider LIKE ?",
            (int(user_id), prefix + "%"),
        )
        connected = {
            str(row["provider"])[len(prefix):] for row in rows
            if str(row["provider"] or "").startswith(prefix)
        }
        selected = await db.fetchone(
            "SELECT value FROM meta WHERE key=?",
            (f"media_provider:{service}:{int(user_id)}",),
        )
        selected_provider = str(selected["value"]) if selected and selected["value"] else None
        # AI Horde can be configured for anonymous queue access without a key.
        if selected_provider == "aihorde" or selected_provider in connected:
            connected.add(selected_provider)
        if connected:
            result[service] = (
                f"Already set up · {len(connected)} provider(s) configured"
            )
        else:
            result[service] = (
                "Not set up · choose an image provider"
                if service == "image"
                else "Not set up · configure Great Sage Voice"
            )
    return result


async def _load_user_consent_records(user_id: int) -> list[dict[str, str]]:
    """Load only this user's consent markers; never include credential material."""
    uid = int(user_id)
    records: list[dict[str, str]] = []
    rows = await db.fetchall(
        "SELECT key FROM meta WHERE key LIKE ? AND value='confirmed-v1'",
        (f"ai_paid_model_consent:v1:{uid}:%",),
    )
    prefix = f"ai_paid_model_consent:v1:{uid}:"
    for row in rows:
        raw = str(row["key"] or "")
        if not raw.startswith(prefix):
            continue
        provider, separator, model = raw[len(prefix):].partition(":")
        if separator and provider and model:
            records.append({"kind": "model", "provider": provider, "model": model})
    rows = await db.fetchall(
        "SELECT key FROM meta WHERE key LIKE ? AND value='confirmed-v1'",
        (f"ai_paid_media_consent:v1:{uid}:%",),
    )
    prefix = f"ai_paid_media_consent:v1:{uid}:"
    for row in rows:
        raw = str(row["key"] or "")
        if not raw.startswith(prefix):
            continue
        service, separator, provider = raw[len(prefix):].partition(":")
        if separator and service in {"image", "voice"} and provider:
            records.append({"kind": "media", "service": service, "provider": provider})
    rows = await db.fetchall(
        "SELECT key FROM meta WHERE key LIKE ? AND value='confirmed-v1'",
        (f"free_tier_attestation:{uid}:%",),
    )
    prefix = f"free_tier_attestation:{uid}:"
    for row in rows:
        raw = str(row["key"] or "")
        if raw.startswith(prefix):
            provider = raw[len(prefix):]
            if provider:
                records.append({"kind": "conditional_free", "provider": provider})
    return records[:75]


class ConsentManagementView(discord.ui.View):
    """Private review and revocation controls for the current user's billing consent."""

    PAGE_SIZE = 25

    def __init__(self, owner_id: int, records: list[dict[str, str]], page: int = 0):
        super().__init__(timeout=300)
        self.owner_id = int(owner_id)
        self.records = records
        page_count = max(1, (len(records) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        self.page = max(0, min(int(page), page_count - 1))
        self.selected_index = self.page * self.PAGE_SIZE
        start = self.page * self.PAGE_SIZE
        visible = records[start:start + self.PAGE_SIZE]
        if visible:
            options = []
            for index, item in enumerate(visible, start=start):
                if item["kind"] == "model":
                    label = f"{item['provider']} / {item['model']}"
                    description = "Exact paid or unverified model authorization"
                elif item["kind"] == "media":
                    label = f"{item['service'].title()} / {item['provider']}"
                    description = "Paid media-provider authorization"
                else:
                    label = f"{item['provider']} · Conditional Free"
                    description = "Account-tier Free attestation"
                options.append(discord.SelectOption(
                    label=label[:100], value=str(index),
                    description=description[:100], default=index == self.selected_index,
                ))
            select = discord.ui.Select(
                placeholder="Choose an authorization to review or revoke",
                min_values=1, max_values=1, options=options,
            )
            select.callback = self.on_select
            self.add_item(select)
            revoke = discord.ui.Button(
                label="Revoke selected authorization",
                style=discord.ButtonStyle.danger,
                row=1,
            )
            revoke.callback = self.on_revoke
            self.add_item(revoke)
        if page_count > 1:
            previous = discord.ui.Button(
                label="Previous", style=discord.ButtonStyle.secondary,
                row=1, disabled=self.page <= 0,
            )
            previous.callback = self.on_previous
            following = discord.ui.Button(
                label="Next", style=discord.ButtonStyle.secondary,
                row=1, disabled=self.page >= page_count - 1,
            )
            following.callback = self.on_next
            self.add_item(previous)
            self.add_item(following)

    def build_embed(self) -> discord.Embed:
        if not self.records:
            description = (
                "No paid-model, paid-media, or conditional-Free authorizations are saved. "
                "Verified Free models do not need paid consent."
            )
        else:
            start = self.page * self.PAGE_SIZE
            lines = []
            for item in self.records[start:start + self.PAGE_SIZE]:
                if item["kind"] == "model":
                    lines.append(f"• **{item['provider']} / {item['model']}** — paid/unverified model")
                elif item["kind"] == "media":
                    lines.append(f"• **{item['service'].title()} / {item['provider']}** — media provider")
                else:
                    lines.append(f"• **{item['provider']}** — conditional Free-tier attestation")
            description = "\n".join(lines)
            page_count = max(1, (len(self.records) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
            description += f"\n\nPage {self.page + 1} of {page_count}."
            description += (
                "\nRevoking takes effect on future requests. It does not cancel charges "
                "already incurred with the provider."
            )
        return discord.Embed(
            title="AshenAI · Your AI authorizations",
            description=description[:4000],
            color=EMBER,
        )

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await interaction.response.send_message(
            "These authorization controls belong to another user.", ephemeral=True
        )
        return False

    async def on_select(self, interaction: discord.Interaction):
        try:
            self.selected_index = max(
                self.page * self.PAGE_SIZE,
                min(self.page * self.PAGE_SIZE + self.PAGE_SIZE - 1,
                    int(interaction.data["values"][0])),
            )
            if self.selected_index >= len(self.records):
                raise ValueError("selection outside current page")
        except (TypeError, ValueError, IndexError):
            await interaction.response.send_message("Choose a valid authorization.", ephemeral=True)
            return
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def on_previous(self, interaction: discord.Interaction):
        self.page = max(0, self.page - 1)
        self.selected_index = self.page * self.PAGE_SIZE
        refreshed = ConsentManagementView(self.owner_id, self.records, self.page)
        await interaction.response.edit_message(embed=refreshed.build_embed(), view=refreshed)

    async def on_next(self, interaction: discord.Interaction):
        self.page += 1
        refreshed = ConsentManagementView(self.owner_id, self.records, self.page)
        await interaction.response.edit_message(embed=refreshed.build_embed(), view=refreshed)

    async def on_revoke(self, interaction: discord.Interaction):
        if not self.records:
            await interaction.response.send_message("There are no authorizations to revoke.", ephemeral=True)
            return
        item = self.records[self.selected_index]
        from core import ai_policy
        if item["kind"] == "model":
            await ai_policy.set_paid_model_consent(
                self.owner_id, item["provider"], item["model"], False
            )
            message = f"Revoked paid authorization for **{item['provider']} / {item['model']}**."
        elif item["kind"] == "media":
            await ai_policy.set_paid_media_consent(
                self.owner_id, item["service"], item["provider"], False
            )
            message = f"Revoked **{item['service']} / {item['provider']}** media authorization."
        else:
            await ai_policy.set_free_tier_attestation(
                self.owner_id, item["provider"], False
            )
            message = f"Revoked the conditional Free-tier attestation for **{item['provider']}**."
        records = await _load_user_consent_records(self.owner_id)
        refreshed = ConsentManagementView(self.owner_id, records, self.page)
        await interaction.response.edit_message(
            content=message, embed=refreshed.build_embed(), view=refreshed
        )


async def _remove_personal_media_connection(owner_id: int, service: str, provider: str):
    uid = int(owner_id)
    storage_provider = f"media_{service}_{provider}"
    await db.execute(
        "DELETE FROM user_keys WHERE user_id=? AND provider=?",
        (uid, storage_provider),
    )
    await db.execute(
        "DELETE FROM provider_credentials WHERE user_id=? AND provider=?",
        (uid, storage_provider),
    )
    await db.execute(
        "DELETE FROM meta WHERE key IN (?, ?)",
        (f"media_provider:{service}:{uid}", f"media_model:{service}:{uid}"),
    )


async def _revoke_shared_media_connection(owner_id: int, service: str):
    uid = int(owner_id)
    await db.execute(
        "DELETE FROM user_keys WHERE user_id=? AND provider GLOB ?",
        (uid, f"global_media_{service}_*"),
    )
    await db.execute(
        "DELETE FROM provider_credentials WHERE user_id=? AND provider GLOB ?",
        (uid, f"global_media_{service}_*"),
    )
    await db.execute(
        "DELETE FROM meta WHERE key IN (?, ?)",
        (f"media_global_provider:{service}", f"media_global_model:{service}"),
    )


class PersonalMediaRevokeConfirmView(discord.ui.View):
    """Confirm removal of the current user's saved image or voice connection."""

    def __init__(self, owner_id: int, service: str, provider: str):
        super().__init__(timeout=60)
        self.owner_id = int(owner_id)
        self.service = service
        self.provider = provider

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await interaction.response.send_message(
            "These connection controls belong to another user.", ephemeral=True
        )
        return False

    @discord.ui.button(label="Remove connection", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        await _remove_personal_media_connection(self.owner_id, self.service, self.provider)
        await interaction.response.edit_message(
            content="Your saved media connection and its provider/model selection were removed. Shared defaults may be used if available.",
            view=None,
        )

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(
            content="Connection removal cancelled.", view=None
        )


class CustomIdentityModal(discord.ui.Modal, title="Create custom AshenAI identity"):
    """Create a named, user-scoped identity without changing route settings."""

    identity_name = discord.ui.TextInput(
        label="Identity name", placeholder="e.g. Study Partner or Great Sage",
        min_length=1, max_length=50,
    )
    instructions = discord.ui.TextInput(
        label="Identity instructions", placeholder="Describe its personality, behavior and response style",
        style=discord.TextStyle.paragraph, min_length=1, max_length=900,
    )

    def __init__(self, bot, owner_id: int):
        super().__init__(timeout=300)
        self.bot = bot
        self.owner_id = int(owner_id)

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "This identity form belongs to the person who opened it.",
                ephemeral=True,
            )
            return
        name = self.identity_name.value.strip()
        instructions = self.instructions.value.strip()
        if not name or not instructions:
            await interaction.response.send_message(
                "Provide both an identity name and instructions.",
                ephemeral=True,
            )
            return
        prompt = f"You are {name}.\n\n{instructions}"[:1000]
        await db.execute(
            "INSERT INTO users(user_id, personality, custom_prompt, personality_custom, created_at) "
            "VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET "
            "personality='custom', custom_prompt=excluded.custom_prompt, personality_custom=1",
            (self.owner_id, "custom", prompt, 1, int(time.time())),
        )
        await interaction.response.send_message(
            view=UnifiedSetupView(
                self.bot, self.owner_id, mode="identity", category="identity",
                selected_model="custom", identity_label=name,
            ),
            ephemeral=True,
        )


# ---------------- /settings panel: unified category-driven setup ----------------


class UnifiedSetupView(discord.ui.LayoutView):
    """One owner-scoped Components V2 card for the complete private setup journey."""

    CATEGORY_META = {
        "identity": {
            "label": "AI Identity", "icon": "spark",
            "description": "Choose Great Sage as your default identity, switch to another built-in identity, or create your own named identity.",
            "placeholder": "Choose an AI identity",
        },
        "ai": {
            "label": "AI Chat Providers", "icon": "chat",
            "description": "Connect OpenRouter, Gemini, Groq, DeepSeek, OpenAI, and other chat providers.",
            "placeholder": "Choose your AI provider",
        },
        "image": {
            "label": "Image Generation", "icon": "image",
            "description": "Connect Cloudflare Workers AI, Z.AI, or AI Horde.",
            "placeholder": "Choose an image provider",
        },
        "voice": {
            "label": "Great Sage Voice", "icon": "spark",
            "description": "Connect Deepgram Flux Cliff, the currently supported Great Sage voice, for /speak.",
            "placeholder": "Choose a voice provider",
        },
    }

    def __init__(
        self, bot, owner_id: int, providers_list: list[str] | None = None, *,
        mode: str = "overview", category: str | None = None,
        provider: str | None = None, model_names: list[str] | None = None,
        selected_model: str | None = None, global_default: bool = False,
        notice: str | None = None, credential_saved: bool = True,
        provider_page: int = 0, setup_status: dict[str, str] | None = None,
        connected_providers: set[str] | None = None,
        identity_label: str | None = None,
    ):
        super().__init__(timeout=300)
        self.bot, self.owner_id = bot, owner_id
        self.providers_list = providers_list
        self.setup_status = setup_status or {}
        self.connected_providers = set(connected_providers or ())
        self.mode, self.category, self.provider = mode, category, provider
        self.model_names, self.selected_model = model_names, selected_model
        self.global_default = bool(
            global_default and category in {"image", "voice"}
            and _is_configured_owner(owner_id)
        )
        self.notice = notice
        self.credential_saved = credential_saved
        self.identity_label = identity_label
        self.provider_page = max(0, int(provider_page))
        self._custom_prefix = f"ashenai:setup:{owner_id}:{uuid.uuid4().hex[:12]}"
        self._build()

    def _custom_id(self, suffix: str) -> str:
        return f"{self._custom_prefix}:{suffix}"

    def _button(self, label: str, style, suffix: str, callback, *, emoji=None):
        button = discord.ui.Button(
            label=label, style=style, custom_id=self._custom_id(suffix), emoji=emoji
        )
        button.callback = callback
        return button

    def _category_options(self):
        return [
            discord.SelectOption(label="AI Identity", value="identity",
                                 description="Choose Great Sage or create a custom identity",
                                 emoji=icons.emoji("spark")),
            discord.SelectOption(label="AI Chat Providers", value="ai",
                                 description="OpenRouter, Gemini, Groq, DeepSeek, OpenAI, and more",
                                 emoji=icons.emoji("chat")),
            discord.SelectOption(label="Image Generation", value="image",
                                 description="Cloudflare Workers AI, Z.AI, and AI Horde",
                                 emoji=icons.emoji("image")),
            discord.SelectOption(label="Great Sage Voice", value="voice",
                                 description="Configure a supported /speak voice provider",
                                 emoji=icons.emoji("spark")),
        ]

    def _provider_keys(self):
        if self.category == "ai":
            return self.providers_list or gateway.PROVIDERS, None
        registry = (
            providers.catalog.IMAGE_PROVIDERS
            if self.category == "image" else providers.catalog.VOICE_PROVIDERS
        )
        return self.providers_list or list(registry), registry

    def _provider_options(self):
        keys, registry = self._provider_keys()
        options = []
        keys = list(keys)
        page_count = max(1, (len(keys) + 24) // 25)
        self.provider_page = min(self.provider_page, page_count - 1)
        start = self.provider_page * 25
        for key in keys[start:start + 25]:
            if registry is None:
                info = provider_branding.get_provider_info(key)
                label = info.get("name", key.title())
                description = info.get("description", "") or "AI chat provider"
            else:
                spec = registry[key]
                label, description = spec.name, spec.description
            connection_label = (
                "Already set up" if key in self.connected_providers else "Not set up"
            )
            description = f"{connection_label} · {description}"
            options.append(discord.SelectOption(
                label=label[:100], value=key,
                description=description[:100] or None,
                emoji=_provider_emoji(key) or icons.emoji(key),
            ))
        return options

    def _provider_page_count(self) -> int:
        keys, _registry = self._provider_keys()
        return max(1, (len(list(keys)) + 24) // 25)

    def _provider_page_controls(self):
        page_count = self._provider_page_count()
        if page_count <= 1:
            return []
        previous = self._button(
            f"Previous · {self.provider_page + 1}/{page_count}",
            discord.ButtonStyle.secondary, "providers-previous",
            lambda interaction: self.on_provider_page(interaction, -1),
        )
        following = self._button(
            f"Next · {self.provider_page + 2}/{page_count}",
            discord.ButtonStyle.secondary, "providers-next",
            lambda interaction: self.on_provider_page(interaction, 1),
        )
        previous.disabled = self.provider_page <= 0
        following.disabled = self.provider_page >= page_count - 1
        return [previous, following]

    def _model_choices(self):
        if self.category == "ai":
            source = models.free_models(self.provider) + models.catalog(self.provider)
            ordered = list(dict.fromkeys(source))
            if self.model_names is not None:
                ordered = [name for name in ordered if name in self.model_names]
            return [(name, f"[{models.billing_label(self.provider, name)}] {models.model_description(self.provider, name)}") for name in ordered[:25]]
        choices = MEDIA_MODELS.get(self.category, {}).get(self.provider, [])
        if self.model_names is not None:
            choices = [item for item in choices if item[0] in self.model_names]
        return choices[:25]

    def _build(self):
        self.clear_items()
        notice = discord.ui.TextDisplay(content=f"⚠️ {self.notice}") if self.notice else None

        if self.mode == "done":
            if self.category == "ai":
                name = provider_branding.get_provider_info(self.provider).get("name", self.provider.title())
            else:
                registry = providers.catalog.IMAGE_PROVIDERS if self.category == "image" else providers.catalog.VOICE_PROVIDERS
                name = registry[self.provider].name
            if self.notice and self.notice.startswith("Model updated."):
                body = (
                    f"### {name} · Model updated\n"
                    f"**Model:** {self.selected_model or 'Default'}\n"
                    f"{self.notice}\n"
                    "Your existing provider connection remains selected."
                )
            else:
                body = (
                    f"### ✅ {name} Connected\n"
                    f"**Model:** {self.selected_model or 'Default'}\n"
                    + (
                        "Your API key was tested and saved encrypted at rest.\n\n"
                        if self.credential_saved
                        else "The provider was tested using its anonymous/free access mode; no API key was stored.\n\n"
                    )
                    + "AshenAI is ready to use your connected provider."
                )
            self.add_item(discord.ui.Container(discord.ui.TextDisplay(content=body)))
            return

        if self.mode == "overview":
            discovery_line = (
                "**Provider catalog:** Updated automatically in the background. "
                "This menu shows supported integrations you can connect; unavailable research entries stay out of setup."
            )
            body = (
                f"### {icons.custom('spark', '')} AshenAI · Settings & Connections\n"
                "Manage your AI identity, provider/model, image generation, and Great Sage voice in one place.\n"
                "Choose a category below to configure your experience.\n\n"
                f"{icons.custom('spark', '')} **AI Identity**, Choose Great Sage by default or create a custom identity.\n"
                f"{icons.custom('chat', '')} **AI Chat Providers**, Connect OpenRouter, Gemini, Groq, DeepSeek, OpenAI, and more.\n"
                f"{icons.custom('image', '')} **Image Generation**, Create images with Cloudflare Workers AI, Zhipu, or AI Horde.\n"
                f"{icons.custom('spark', '')} **Great Sage Voice**, Set up Deepgram Flux Cliff for /speak.\n"
                f"{icons.custom('lock', '')} **Encrypted & Private**, Keys are tested before saving and stored encrypted at rest.\n\n"
                "**Your setup status**\n"
                f"- **AI Identity:** {self.setup_status.get('identity', 'Great Sage · Default')}\n"
                f"- **AI Chat:** {self.setup_status.get('ai', 'Checking saved connections…')}\n"
                f"- **Imagine:** {self.setup_status.get('image', 'Checking saved connections…')}\n"
                f"- **Great Sage Voice:** {self.setup_status.get('voice', 'Checking saved connections…')}\n"
                "-# Status checks saved configuration only; use the provider test to confirm live access. API keys are never displayed.\n\n"
                + discovery_line + "\n\n"
                "Select a category below to get started."
            )
            select = discord.ui.Select(
                custom_id=self._custom_id("category"),
                placeholder="Choose a setup category...",
                min_values=1, max_values=1, options=self._category_options(),
            )
            select.callback = self.on_category
            children = [discord.ui.TextDisplay(content=body)]
            if notice:
                children.append(notice)
            children.append(discord.ui.ActionRow(select))
            self.add_item(discord.ui.Container(*children))
            dashboard = discord.ui.Button(
                label="Open dashboard setup", style=discord.ButtonStyle.link,
                url="https://ashenai.freesrv.com/dashboard/providers.html",
            )
            self.add_item(discord.ui.ActionRow(dashboard))
            return

        if self.category not in self.CATEGORY_META:
            raise ValueError(f"Unsupported setup category: {self.category}")

        meta = self.CATEGORY_META[self.category]
        if self.category == "identity":
            selected = self.selected_model or "great_sage"
            label = self.identity_label or (
                "Great Sage (default)" if selected == "great_sage"
                else selected.replace("_", " ").title()
            )
            body = (
                f"### {icons.custom('spark', '')} AI Identity\n"
                f"**Current identity:** {label}\n\n"
                "Your identity controls AshenAI's personality, behavior, and response instructions. "
                "It is independent of your AI provider, model, saved API keys, and voice. "
                "Changing identity will not overwrite those settings."
            )
            options = [
                discord.SelectOption(
                    label=item.name[:100], value=item.value,
                    default=item.value == selected,
                )
                for item in PERSONA_CHOICES
            ]
            select = discord.ui.Select(
                custom_id=self._custom_id("identity-select"),
                placeholder="Choose an AI identity",
                min_values=1, max_values=1, options=options,
            )
            select.callback = self.on_identity_select
            create = self._button(
                "Create custom identity", discord.ButtonStyle.primary,
                "identity-create", self.on_custom_identity,
                emoji=icons.emoji("plus"),
            )
            back = self._button(
                "← Back", discord.ButtonStyle.secondary,
                "identity-back", self.on_back,
            )
            children = [discord.ui.TextDisplay(content=body)]
            if notice:
                children.append(notice)
            children.append(discord.ui.ActionRow(select))
            self.add_item(discord.ui.Container(*children))
            self.add_item(discord.ui.ActionRow(create, back))
            return

        if self.mode == "category":
            body = (
                f"### {icons.custom(meta['icon'], '')} {meta['label']}\n"
                f"{meta['description']}\n\n"
                "Your credential is tested before saving and encrypted at rest."
            )
            if self.global_default:
                body += (
                    "\n\n**Shared default mode is ON.** The configured owner's tested key "
                    "will be encrypted and used as the default for everyone."
                )
            if self.category == "voice":
                body += (
                    "\n\n**Fixed voice:** Deepgram Flux Cliff (English, masculine). "
                    "Voice, model and delivery are locked for consistency; there is no voice picker."
                )
                connect = self._button(
                    "Connect Great Sage Voice API", discord.ButtonStyle.primary,
                    "legacy-voice-connect", self.on_voice_connect,
                    emoji=icons.emoji("spark"),
                )
                logo_url = provider_branding.logo_url("deepgram") or BRAND_ICON_URL
                self.add_item(discord.ui.Section(
                    discord.ui.TextDisplay(content=body),
                    accessory=discord.ui.Thumbnail(
                        logo_url, description="Official Deepgram logo"
                    ),
                ))
                image_url = provider_branding.image_url("deepgram")
                if image_url:
                    self.add_item(discord.ui.MediaGallery(
                        discord.MediaGalleryItem(
                            image_url, description="Official Deepgram brand image"
                        )
                    ))
                self.add_item(discord.ui.ActionRow(connect))
                self.add_item(discord.ui.ActionRow(
                    self._button("← Back", discord.ButtonStyle.secondary,
                                 "legacy-back", self.on_back),
                ))
            else:
                select = discord.ui.Select(
                    custom_id=self._custom_id(f"{self.category}:provider"),
                    placeholder=meta["placeholder"], min_values=1, max_values=1,
                    options=self._provider_options(),
                )
                select.callback = self.on_provider
                self.add_item(discord.ui.Container(
                    discord.ui.TextDisplay(content=body), discord.ui.ActionRow(select)
                ))
                back = self._button("← Back", discord.ButtonStyle.secondary, "legacy-back", self.on_back)
                actions = [back]
                if self.category == "ai":
                    actions.append(self._button(
                        "Fallback order", discord.ButtonStyle.primary,
                        "ai-priority", self.on_manage_priority,
                        emoji=icons.emoji("list"),
                    ))
                self.add_item(discord.ui.ActionRow(*actions))
                page_controls = self._provider_page_controls()
                if page_controls:
                    self.add_item(discord.ui.ActionRow(*page_controls))
            if self.category in {"image", "voice"} and _is_configured_owner(self.owner_id):
                shared = self._button(
                    "Shared-key entry mode: ON" if self.global_default else "Enter shared-key setup mode",
                    discord.ButtonStyle.success if self.global_default else discord.ButtonStyle.secondary,
                    "legacy-shared-default", self.on_toggle_default,
                    emoji=icons.emoji("users"),
                )
                revoke = self._button(
                    "Revoke stored shared key", discord.ButtonStyle.danger,
                    "revoke-shared-default", self.on_revoke_shared_default,
                    emoji=icons.emoji("trash"),
                )
                self.add_item(discord.ui.ActionRow(shared, revoke))
            return

        if self.mode == "provider":
            select = discord.ui.Select(
                custom_id=self._custom_id(f"{self.category}:provider"),
                placeholder=meta["placeholder"],
                min_values=1, max_values=1, options=self._provider_options(),
            )
            select.callback = self.on_provider
            children = [discord.ui.TextDisplay(content=f"### {icons.custom(meta['icon'], '')} {meta['label']}\n{meta['description']}")]
            if notice:
                children.append(notice)
            children.append(discord.ui.ActionRow(select))
            self.add_item(discord.ui.Container(*children))
            back = self._button("← Back", discord.ButtonStyle.secondary, "back-overview", self.on_back_overview)
            actions = [back]
            self.add_item(discord.ui.ActionRow(*actions))
            page_controls = self._provider_page_controls()
            if page_controls:
                self.add_item(discord.ui.ActionRow(*page_controls))
            return

        if self.mode != "model" or not self.provider:
            raise ValueError(f"Unsupported setup mode: {self.mode}")

        if self.category == "ai":
            provider_name = provider_branding.get_provider_info(self.provider).get("name", self.provider.title())
        else:
            registry = providers.catalog.IMAGE_PROVIDERS if self.category == "image" else providers.catalog.VOICE_PROVIDERS
            provider_name = registry[self.provider].name
        emoji = _provider_emoji(self.provider)
        emoji_text = f"{emoji} " if emoji else ""
        body = (
            f"### {emoji_text}{provider_name} {'Manage connection' if self.credential_saved else 'Setup'}\n"
            + (
                "Already connected. Select a model to update it without re-entering your key; the saved credential stays encrypted and unchanged."
                if self.credential_saved else
                "Choose a model below, then connect your API key in the private form."
            )
        )
        if self.category == "ai":
            body += (
                "\n\nModels are labelled FREE, CONDITIONAL FREE, PAID, or UNVERIFIED. "
                "Conditional Free requires account-tier confirmation; paid and unverified "
                "models require consent for this exact provider/model."
            )
        children = [discord.ui.TextDisplay(content=body)]
        if notice:
            children.append(notice)
        choices = self._model_choices()
        if self.category == "ai" and self.model_names == []:
            children.append(discord.ui.TextDisplay(
                content="No models are currently listed for this provider. Search the catalog or enter a custom model ID."
            ))
        elif self.category == "ai" or len(choices) > 1:
            default = self.selected_model or (
                models.default_free_model(self.provider) if self.category == "ai"
                else (choices[0][0] if choices else None)
            )
            options = [
                discord.SelectOption(
                    label=model[:100], value=model[:100],
                    description=(description or "Provider model")[:100],
                    default=model == default,
                )
                for model, description in choices
            ]
            if not options:
                options = [discord.SelectOption(label="Enter a custom model in the key form", value="__custom__")]
            model_select = discord.ui.Select(
                custom_id=self._custom_id("model-select"),
                placeholder="Choose a model", min_values=1, max_values=1,
                options=options[:25],
            )
            model_select.callback = self.on_model_select
            children.append(discord.ui.ActionRow(model_select))
        else:
            enter = self._button(
                "Enter API Key", discord.ButtonStyle.primary,
                "enter-api-key", self.on_enter_api_key,
                emoji=icons.emoji("key"),
            )
            children.append(discord.ui.ActionRow(enter))
        if self.credential_saved:
            credential_actions = [
                self._button(
                    "Test connection", discord.ButtonStyle.success,
                    "test-connection", self.on_test_connection, emoji=icons.emoji("check"),
                ),
                self._button(
                    "Replace API key", discord.ButtonStyle.primary,
                    "enter-api-key", self.on_enter_api_key, emoji=icons.emoji("key"),
                ),
            ]
            if self.category == "ai":
                credential_actions.append(self._button(
                    "Manage saved keys", discord.ButtonStyle.secondary,
                    "manage-keys", self.on_manage_keys, emoji=icons.emoji("lock"),
                ))
            else:
                credential_actions.append(self._button(
                    "Remove connection", discord.ButtonStyle.danger,
                    "remove-media-connection", self.on_remove_media_connection,
                    emoji=icons.emoji("trash"),
                ))
            children.append(discord.ui.ActionRow(*credential_actions))
            if self.category == "ai":
                children.append(discord.ui.TextDisplay(
                    content="Manage, promote, or remove saved keys here. Model changes never replace your credentials."
                ))
        self.add_item(discord.ui.Container(*children))

        back = self._button("← Back", discord.ButtonStyle.secondary, "back-provider", self.on_back_provider)
        key_link = _provider_key_link(self.provider)
        actions = [back]
        if key_link is not None:
            actions.append(key_link)
        if self.category == "ai" and self.provider == "openrouter":
            actions.append(self._button(
                "Connect OAuth", discord.ButtonStyle.success,
                "openrouter-oauth-connect", self.on_openrouter_oauth,
                emoji=icons.emoji("link"),
            ))
            actions.append(self._button(
                "Disconnect OAuth", discord.ButtonStyle.danger,
                "openrouter-oauth-disconnect", self.on_openrouter_disconnect,
                emoji=icons.emoji("lock"),
            ))
        self.add_item(discord.ui.ActionRow(*actions))

    async def _owner(self, interaction):
        if interaction.user.id == self.owner_id:
            return True
        await interaction.response.send_message("Please use your own /settings panel menu.", ephemeral=True)
        return False

    async def on_manage_priority(self, interaction):
        if not await self._owner(interaction):
            return
        rows = await db.fetchall(
            "SELECT provider FROM user_keys WHERE user_id=? "
            "UNION SELECT provider FROM provider_credentials WHERE user_id=? AND enabled=1",
            (self.owner_id, self.owner_id),
        )
        configured = {str(row["provider"]) for row in rows if row["provider"]}
        if await chat.has_oauth_marker(self.owner_id):
            configured.add("openrouter")
        from core import ai_policy
        available = []
        for key in gateway.PROVIDERS:
            if key not in configured:
                continue
            for candidate_model in models.catalog(key):
                if await ai_policy.model_allowed_for_user(self.owner_id, key, candidate_model):
                    available.append(key)
                    break
        if not available:
            await interaction.response.send_message(
                "Connect a provider and authorize at least one model first. Open /settings panel → AI Chat Providers to configure models.",
                ephemeral=True,
            )
            return
        await interaction.response.send_message(
            "Choose your primary provider. AshenAI automatically tries other connected providers only when their selected models are already eligible and authorized for your account.",
            view=AIProviderPriorityView(self.owner_id, available),
            ephemeral=True,
        )

    async def on_identity_select(self, interaction):
        if not await self._owner(interaction):
            return
        chosen = interaction.data["values"][0]
        if chosen == "custom":
            await interaction.response.send_modal(
                CustomIdentityModal(self.bot, self.owner_id)
            )
            return
        await db.execute(
            "INSERT INTO users(user_id, personality, custom_prompt, personality_custom, created_at) "
            "VALUES(?,?,NULL,1,?) ON CONFLICT(user_id) DO UPDATE SET "
            "personality=excluded.personality, custom_prompt=NULL, personality_custom=1",
            (self.owner_id, chosen, int(time.time())),
        )
        label = "Great Sage (default)" if chosen == "great_sage" else chosen.replace("_", " ").title()
        await interaction.response.edit_message(view=UnifiedSetupView(
            self.bot, self.owner_id, mode="identity", category="identity",
            selected_model=chosen, identity_label=label,
        ))

    async def on_custom_identity(self, interaction):
        if not await self._owner(interaction):
            return
        await interaction.response.send_modal(
            CustomIdentityModal(self.bot, self.owner_id)
        )

    async def on_voice_connect(self, interaction):
        if not await self._owner(interaction):
            return
        await interaction.response.send_modal(MediaCredentialModal(
            "voice", "deepgram", "flux-cliff-en", self.bot,
            global_default=self.global_default,
            setup_context={
                "owner_id": self.owner_id, "category": "voice",
                "provider": "deepgram", "global_default": self.global_default,
            },
        ))

    async def on_back(self, interaction):
        if not await self._owner(interaction):
            return
        try:
            status = await _setup_connection_status(self.owner_id)
        except Exception as exc:  # noqa: BLE001 - navigation must remain available
            log.warning("setup status refresh failed: %s", type(exc).__name__)
            status = {}
        await interaction.response.edit_message(view=UnifiedSetupView(
            self.bot, self.owner_id, mode="overview", setup_status=status
        ))

    async def on_toggle_default(self, interaction):
        if not await self._owner(interaction):
            return
        if not _is_configured_owner(interaction.user.id):
            await interaction.response.send_message(
                "Only the configured AshenAI owner can set shared media defaults.",
                ephemeral=True,
            )
            return
        await interaction.response.edit_message(view=UnifiedSetupView(
            self.bot, self.owner_id, mode="category", category=self.category,
            global_default=not self.global_default,
        ))

    async def on_revoke_shared_default(self, interaction):
        if not await self._owner(interaction):
            return
        if not _is_configured_owner(interaction.user.id):
            await interaction.response.send_message(
                "Only the configured AshenAI owner can revoke shared media defaults.",
                ephemeral=True,
            )
            return
        await interaction.response.send_message(
            f"Confirm revocation of every stored shared {self.category} credential and its shared provider selection? "
            "This does not remove any environment-variable fallback configured on the host.",
            view=SharedMediaRevokeConfirmView(self.owner_id, self.category),
            ephemeral=True,
        )

    async def on_category(self, interaction):
        if not await self._owner(interaction):
            return
        category = interaction.data["values"][0]
        if category == "identity":
            row = await db.fetchone(
                "SELECT personality, custom_prompt FROM users WHERE user_id=?",
                (self.owner_id,),
            )
            selected = str(row["personality"]) if row and row["personality"] else "great_sage"
            label = None
            if selected == "custom" and row and row["custom_prompt"]:
                label = str(row["custom_prompt"]).splitlines()[0].removeprefix("You are ").rstrip(".")
            await interaction.response.edit_message(view=UnifiedSetupView(
                self.bot, self.owner_id, mode="identity", category="identity",
                selected_model=selected, identity_label=label,
            ))
            return
        connected = await _setup_connected_providers(self.owner_id, category)
        await interaction.response.edit_message(view=UnifiedSetupView(
            self.bot, self.owner_id, mode="provider", category=category,
            global_default=self.global_default, connected_providers=connected,
        ))

    async def on_back_overview(self, interaction):
        if not await self._owner(interaction):
            return
        try:
            status = await _setup_connection_status(self.owner_id)
        except Exception as exc:  # noqa: BLE001 - navigation must remain available
            log.warning("setup status refresh failed: %s", type(exc).__name__)
            status = {}
        await interaction.response.edit_message(view=UnifiedSetupView(
            self.bot, self.owner_id, mode="overview", setup_status=status
        ))

    async def on_back_provider(self, interaction):
        if not await self._owner(interaction):
            return
        connected = await _setup_connected_providers(self.owner_id, self.category)
        await interaction.response.edit_message(view=UnifiedSetupView(
            self.bot, self.owner_id, mode="provider", category=self.category,
            global_default=self.global_default, connected_providers=connected,
        ))

    async def on_provider_page(self, interaction, delta: int):
        if not await self._owner(interaction):
            return
        page = max(0, min(self._provider_page_count() - 1, self.provider_page + delta))
        await interaction.response.edit_message(view=UnifiedSetupView(
            self.bot, self.owner_id, providers_list=self.providers_list,
            mode=self.mode, category=self.category,
            global_default=self.global_default, notice=self.notice,
            provider_page=page, connected_providers=self.connected_providers,
        ))

    async def on_provider(self, interaction):
        if not await self._owner(interaction):
            return
        provider = interaction.data["values"][0]
        model_names, notice = (
            await _setup_model_names_for_user(self.owner_id, provider)
            if self.category == "ai" else (None, None)
        )
        connected = await _setup_connected_providers(self.owner_id, self.category)
        saved_model = None
        if provider in connected:
            if self.category == "ai":
                row = await db.fetchone("SELECT model FROM users WHERE user_id=? AND provider=?", (self.owner_id, provider))
                saved_model = str(row["model"]) if row and row["model"] else None
            else:
                row = await db.fetchone("SELECT value FROM meta WHERE key=?", (f"media_model:{self.category}:{self.owner_id}",))
                saved_model = str(row["value"]) if row and row["value"] else None
        await interaction.response.edit_message(view=UnifiedSetupView(
            self.bot, self.owner_id, mode="model", category=self.category,
            provider=provider, global_default=self.global_default,
            model_names=model_names, notice=notice, connected_providers=connected,
            credential_saved=provider in connected, selected_model=saved_model,
        ))


    async def on_openrouter_oauth(self, interaction):
        if not await self._owner(interaction):
            return
        await OpenRouterPicker(self.bot, connected=False).on_oauth(interaction)

    async def on_openrouter_disconnect(self, interaction):
        if not await self._owner(interaction):
            return
        await OpenRouterPicker(self.bot, connected=True).on_disconnect(interaction)

    async def on_model_select(self, interaction):
        if not await self._owner(interaction):
            return
        model = interaction.data["values"][0]
        model = None if model == "__custom__" else model
        if self.credential_saved and model:
            await self._save_existing_model(interaction, model)
            return
        await self._open_credential_modal(interaction, model)

    async def _save_existing_model(
        self, interaction, model: str, *, authorization_confirmed: bool = False
    ):
        """Update an existing provider selection without prompting for a secret."""
        if self.category == "ai":
            if not authorization_confirmed and not await ai_policy.model_allowed_for_user(self.owner_id, self.provider, model):
                await interaction.response.send_modal(
                    ExistingProviderAuthorizationModal(self, model)
                )
                return
            await db.execute(
                "INSERT INTO users(user_id, provider, model, created_at) VALUES(?,?,?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET provider=excluded.provider, model=excluded.model",
                (self.owner_id, self.provider, model, int(time.time())),
            )
        else:
            if not authorization_confirmed and not await ai_policy.media_provider_allowed_for_user(self.owner_id, self.category, self.provider):
                await interaction.response.send_modal(
                    ExistingProviderAuthorizationModal(self, model)
                )
                return
            await db.execute(
                "INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (f"media_provider:{self.category}:{self.owner_id}", self.provider),
            )
            await db.execute(
                "INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (f"media_model:{self.category}:{self.owner_id}", model),
            )
        completed = UnifiedSetupView(
            self.bot, self.owner_id, mode="done", category=self.category,
            provider=self.provider, selected_model=model, credential_saved=False,
            notice="Model updated. Your existing encrypted credential was kept unchanged.",
        )
        if interaction.response.is_done():
            await interaction.followup.send(view=completed, ephemeral=True)
        else:
            await interaction.response.edit_message(view=completed)

    async def on_test_connection(self, interaction):
        if not await self._owner(interaction):
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            if self.category == "ai":
                if not self.selected_model or not await ai_policy.model_allowed_for_user(
                    self.owner_id, self.provider, self.selected_model
                ):
                    await interaction.followup.send(
                        "Select an already-authorized model before testing this connection.",
                        ephemeral=True,
                    )
                    return
                saved = await credentials.list_keys(self.owner_id, self.provider)
                if not saved:
                    await interaction.followup.send(
                        "No managed API key is saved for this provider. OAuth-only connections must be reconnected through their OAuth control.",
                        ephemeral=True,
                    )
                    return
                label = models.billing_label(self.provider, self.selected_model)
                conditional_free_attested = (
                    label == "CONDITIONAL FREE"
                    and await ai_policy.has_free_tier_attestation(self.owner_id, self.provider)
                )
                billing_mode = "free" if label == "FREE" or conditional_free_attested else "paid"
                last_error = None
                for item in saved:
                    try:
                        await providers.chat.test_connection(
                            self.bot.http_session, self.provider, self.selected_model,
                            item["key"], billing_mode=billing_mode,
                            free_tier_attested=conditional_free_attested,
                        )
                        await interaction.followup.send(
                            f"Connection test passed for **{self.provider} / {self.selected_model}**. Your saved key was not changed.",
                            ephemeral=True,
                        )
                        return
                    except Exception as exc:
                        last_error = exc
                raise last_error or RuntimeError("No usable credential was found.")
            storage_provider = f"media_{self.category}_{self.provider}"
            row = await db.fetchone(
                "SELECT ciphertext, nonce FROM user_keys WHERE user_id=? AND provider=?",
                (self.owner_id, storage_provider),
            )
            secret = ""
            if row:
                secret = vault.decrypt(
                    row["ciphertext"], row["nonce"], self.owner_id, storage_provider
                )
            elif self.provider != "aihorde":
                await interaction.followup.send(
                    "No personal credential is saved for this provider. Connect or replace its key first.",
                    ephemeral=True,
                )
                return
            if self.category == "image":
                await providers.image.test_connection(
                    self.bot.http_session, self.provider, self.selected_model or "",
                    secret,
                    user_id=vault.keyed_fingerprint(str(self.owner_id), "zai-image-user-v1"),
                )
            else:
                await providers.voice.test_connection(
                    self.bot.http_session, self.provider, self.selected_model or "", secret
                )
            await interaction.followup.send(
                f"Connection test passed for **{self.provider} / {self.selected_model or 'Default'}**. Your saved credential was not changed.",
                ephemeral=True,
            )
        except Exception as exc:
            log.warning(
                "provider connection test failed category=%s provider=%s error=%s",
                self.category, self.provider, type(exc).__name__,
            )
            await interaction.followup.send(
                "Connection test failed. Your saved credential and model selection were left unchanged. Check the provider key, permissions, quota, and billing status.",
                ephemeral=True,
            )

    async def on_remove_media_connection(self, interaction):
        if not await self._owner(interaction):
            return
        await interaction.response.send_message(
            f"Remove your saved {self.category} connection for **{self.provider}**? This clears its stored credential and selected model.",
            view=PersonalMediaRevokeConfirmView(
                self.owner_id, self.category, self.provider
            ),
            ephemeral=True,
        )

    async def on_manage_keys(self, interaction):
        if not await self._owner(interaction):
            return
        if self.category != "ai":
            await interaction.response.send_message(
                "Use /settings panel to remove a saved image or voice credential.",
                ephemeral=True,
            )
            return
        try:
            saved = await credentials.list_keys(self.owner_id, self.provider)
        except credentials.CredentialDecryptionError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
        if not saved:
            await interaction.response.send_message(
                "No managed API keys are saved for this provider. An OAuth connection, if present, is managed with its provider controls.",
                ephemeral=True,
            )
            return
        manager = ManageKeysView(
            self.bot, self.owner_id, self.provider, saved, self.selected_model
        )
        await interaction.response.send_message(
            embed=manager.build_embed(), view=manager, ephemeral=True
        )

    async def on_enter_api_key(self, interaction):
        if not await self._owner(interaction):
            return
        choices = self._model_choices()
        model = self.selected_model or (choices[0][0] if choices else "")
        await self._open_credential_modal(interaction, model)

    async def _open_credential_modal(self, interaction, model):
        context = {
            "owner_id": self.owner_id, "category": self.category,
            "provider": self.provider, "global_default": self.global_default,
        }
        if self.category == "ai":
            await interaction.response.send_modal(
                SetupModal(self.bot, self.provider, model=model)
            )
        else:
            await interaction.response.send_modal(
                MediaCredentialModal(
                    self.category, self.provider, model or "", self.bot,
                    global_default=self.global_default,
                )
            )

    async def on_error(self, interaction, error, item):
        log.exception("single-card setup failed error=%s", type(error).__name__)
        try:
            message = "Something went wrong. Please try this setup step again."
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(message, ephemeral=True)
        except discord.HTTPException:
            log.exception("single-card setup error reply failed")


class SharedMediaRevokeConfirmView(discord.ui.View):
    """Explicit confirmation before deleting operator-owned shared media keys."""

    def __init__(self, owner_id: int, service: str):
        super().__init__(timeout=60)
        self.owner_id = int(owner_id)
        self.service = service

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id and _is_configured_owner(interaction.user.id):
            return True
        await interaction.response.send_message(
            "Only the configured AshenAI owner can revoke shared media credentials.",
            ephemeral=True,
        )
        return False

    @discord.ui.button(label="Confirm revoke", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        owner_id = int(config.OWNER_ID)
        await _revoke_shared_media_connection(owner_id, self.service)
        await interaction.response.edit_message(
            content=(
                f"Stored shared {self.service} credentials and the shared default selection have been revoked. "
                "Any matching environment-variable fallback remains configured on the host and must be removed there separately."
            ),
            view=None,
        )

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(
            content="Shared credential revocation cancelled.", view=None
        )


# ---------------- /settings panel: OpenRouter connection options ----------------


class OpenRouterPicker(discord.ui.View):
    """Second step of /settings panel once OpenRouter is picked.

    OpenRouter is the one provider that can be connected two ways: by pasting
    an API key, or by connecting OpenRouter OAuth directly through AshenAI. The
    disconnect action only appears once OAuth state exists, so a first-time
    user sees exactly two choices.
    """

    def __init__(self, bot, connected: bool):
        super().__init__(timeout=180)
        self.bot = bot

        paste = discord.ui.Button(
            label="Paste API key",
            style=discord.ButtonStyle.primary,
            emoji=icons.emoji("key", "🔑"),
        )
        paste.callback = self.on_paste_key
        self.add_item(paste)

        oauth = discord.ui.Button(
            label="Connect with OAuth",
            style=discord.ButtonStyle.success,
            emoji=icons.emoji("link", "🔗"),
        )
        oauth.callback = self.on_oauth
        self.add_item(oauth)

        key_link = _provider_key_link("openrouter")
        if key_link is not None:
            self.add_item(key_link)

        if connected:
            disconnect = discord.ui.Button(
                label="Disconnect OAuth",
                style=discord.ButtonStyle.danger,
                emoji=icons.emoji("trash", "🗑️"),
            )
            disconnect.callback = self.on_disconnect
            self.add_item(disconnect)

    async def on_paste_key(self, interaction: discord.Interaction):
        model_names, notice = await _setup_model_names_for_user(interaction.user.id, "openrouter")
        if model_names == []:
            await interaction.response.send_message(
                "No verified Free OpenRouter models are available. Search the catalog and approve any paid or unverified model individually.",
                ephemeral=True,
            )
            return
        description = "Choose a model for **OpenRouter**. You can review or edit it in the next step."
        if notice:
            description += "\n\n" + notice
        embed = _brand_embed("AshenAI • OpenRouter", description)
        await interaction.response.send_message(
            embed=embed,
            view=SetupModelSelectView(
                self.bot, "openrouter", interaction.user.id, model_names=model_names
            ),
            ephemeral=True,
        )

    async def on_oauth(self, interaction: discord.Interaction):
        """Ask AshenAI's local API for a PKCE session, then hand the user its auth link.

        The local API stores the PKCE verifier and state in the same host database.
        The bot only relays the returned authorization link.
        """
        await interaction.response.defer(ephemeral=True, thinking=True)

        gateway_url = dashboard_auth._openrouter_oauth_gateway_url()
        if not config.GATEWAY_AUTH_SECRET:
            await interaction.followup.send(
                icons.custom_prefix("x_circle", "❌")
                + "The built-in OAuth endpoint is not configured. Ask the bot owner to set GATEWAY_AUTH_SECRET.",
                ephemeral=True,
            )
            return

        uid = interaction.user.id
        try:
            async with self.bot.http_session.get(
                f"{gateway_url}/oauth/start",
                params={"userId": str(uid)},
                headers=chat.gateway_headers(),
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp:
                if resp.status != 200:
                    body = (await resp.text())[:300]
                    raise RuntimeError(f"AshenAI internal OAuth returned {resp.status}: {body}")
                data = await resp.json()
        except Exception as exc:  # noqa: BLE001 - any failure is user-facing here
            # Log only safe status details; credentials are never included.
            log.warning("oauth start failed for user %s: %s", uid, exc)
            await interaction.followup.send(
                icons.custom_prefix("x_circle", "❌")
                + "Couldn't reach the OAuth gateway. Try again in a moment, or "
                "choose **Paste API key**.",
                ephemeral=True,
            )
            return

        auth_url = data.get("authUrl")
        if not auth_url or not str(auth_url).startswith("https://"):
            await interaction.followup.send(
                icons.custom_prefix("x_circle", "❌")
                + "The gateway didn't return a usable authorization link. "
                "Choose **Paste API key** instead.",
                ephemeral=True,
            )
            return

        # Do not mark the account connected until the callback has persisted
        # a credential. The /settings panel provider picker verifies it on return.

        embed = _brand_embed(
            "AshenAI • Connect OpenRouter",
            (
                "1. Click **Sign in with OpenRouter**\n"
                "2. Authorize AshenAI on the OpenRouter site\n"
                "3. You'll be sent back to AshenAI automatically\n\n"
                "Your key is stored encrypted and is never shown in chat."
            ),
        )
        view = discord.ui.View(timeout=300)
        view.add_item(
            discord.ui.Button(
                label="Continue to OpenRouter",
                style=discord.ButtonStyle.url,
                url=auth_url,
            )
        )
        paste = discord.ui.Button(
            label="Use an API key instead",
            style=discord.ButtonStyle.secondary,
            emoji=icons.emoji("key", "🔑"),
        )
        paste.callback = self.on_paste_key
        view.add_item(paste)
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)

    async def on_disconnect(self, interaction: discord.Interaction):
        """Remove this user's local OAuth credential and local connection state."""
        uid = interaction.user.id
        try:
            removed = await chat.delete_oauth_key(uid, self.bot.http_session)
        except chat.UserError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return

        if not removed:
            await interaction.response.send_message(
                "No local OpenRouter OAuth credential was found to remove.",
                ephemeral=True,
            )
            return

        await db.execute(
            "DELETE FROM meta WHERE key=?", (f"openrouter_oauth:{uid}",)
        )
        for legacy in (
            f"openrouter_pkce_verifier:{uid}",
            f"openrouter_pkce_challenge:{uid}",
            f"openrouter_auth:{uid}",
            f"openrouter_oauth_auto:{uid}",
        ):
            await db.execute("DELETE FROM meta WHERE key=?", (legacy,))

        await interaction.response.send_message(
            icons.custom_prefix("lock", "🔓")
            + " Your OpenRouter OAuth credential and local connection state were removed. "
            "A separately pasted API key is untouched; use /settings revoke to remove that key.",
            ephemeral=True,
        )


# ---------------- /feedback ----------------


class StarterView(discord.ui.View):
    """Show the optional starter state and route users to safe setup choices."""

    def __init__(self, bot):
        super().__init__(timeout=180)
        self.bot = bot
        self.starter_available = starter.enabled()
        for item in self.children:
            if getattr(item, "custom_id", None) == "starter:consent":
                item.disabled = not self.starter_available
                if not self.starter_available:
                    item.label = "Starter currently off"

    @discord.ui.button(
        label="Continue with starter",
        style=discord.ButtonStyle.primary,
        emoji=icons.emoji("check_circle", "✅"),
        custom_id="starter:consent",
    )
    async def consent(self, interaction: discord.Interaction, _button):
        # Re-check at click time: configuration can change while this view is open.
        if not starter.enabled():
            await interaction.response.send_message(
                "The optional starter service is currently off. No starter access was enabled. "
                "Connect your own provider with `/settings panel`, or use the limited Discord-only "
                "OpenRouter free route when it is available.",
                ephemeral=True,
            )
            return
        await starter.set_consent(interaction.user.id)
        await interaction.response.send_message(
            "Starter consent saved. You can now use `/chat` with the configured daily allowance.",
            ephemeral=True,
        )

    @discord.ui.button(
        label="Connect my own provider",
        style=discord.ButtonStyle.secondary,
        emoji=icons.emoji("key", "🔑"),
        custom_id="starter:byok",
    )
    async def own_key(self, interaction: discord.Interaction, _button):
        await interaction.response.send_message(
            view=UnifiedSetupView(
                self.bot, interaction.user.id, mode="category", category="ai",
                notice="Choose a provider and model. Your key is tested before it is encrypted and saved.",
            ),
            ephemeral=True,
        )


class FeedbackModal(discord.ui.Modal):
    def __init__(self):
        """__init__ command."""
        super().__init__(title="Feedback (never paste API keys)")
        self.text = discord.ui.TextInput(
            label="Suggestion or bug report",
            style=discord.TextStyle.paragraph,
            placeholder="What worked, what broke, what you wish it did"
            + icons.custom("dots", "…"),
            min_length=3,
            max_length=1000,
        )
        self.add_item(self.text)

    async def on_submit(self, interaction: discord.Interaction):
        uid = interaction.user.id
        today = await db.fetchone(
            "SELECT COUNT(*) AS n FROM feedback WHERE user_id=? AND created_at>=?",
            (uid, limits.day_start()),
        )
        if today["n"] >= 5:
            await interaction.response.send_message(
                "You've sent 5 feedback messages today. Thanks! More tomorrow.",
                ephemeral=True,
            )
            return
        text = self.text.value.strip()
        await db.execute(
            "INSERT INTO feedback(user_id, text, created_at) VALUES(?,?,?)",
            (uid, text, int(time.time())),
        )
        await insights.record_event(uid, "feedback_given")
        if config.OWNER_ID:
            try:
                owner = interaction.client.get_user(config.OWNER_ID)
                if owner:
                    await owner.send(
                        icons.custom("chat", "💬")
                        + f" Feedback from {interaction.user} (`{uid}`):\n{text[:800]}"
                    )
            except discord.HTTPException:
                pass  # owner has DMs closed; the row is saved either way
        await interaction.response.send_message(
            icons.custom_prefix("check_circle", "✅")
            + "Thank you! Saved and sent to the bot owner.",
            ephemeral=True,
        )

    async def on_error(self, interaction: discord.Interaction, error: Exception):
        log.error("feedback modal failed: %s", type(error).__name__)
        msg = "Something went wrong and nothing was saved."
        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)


class AboutPageSelect(discord.ui.Select):
    def __init__(self, parent: "AboutLayoutView"):
        self.parent_view = parent
        options = [
            discord.SelectOption(
                label="Overview", value="overview",
                default=parent.page == "overview",
            ),
            discord.SelectOption(
                label="Credits", value="credits",
                default=parent.page == "credits",
            ),
        ]
        super().__init__(
            placeholder="Overview" if parent.page == "overview" else "Credits",
            min_values=1, max_values=1, options=options,
            custom_id="about:page",
        )

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.parent_view.owner_id:
            await interaction.response.send_message(
                "Only the person who ran /about can change this menu.",
                ephemeral=True,
            )
            return
        updated = AboutLayoutView(
            self.parent_view.stats,
            self.parent_view.owner_id,
            page=self.values[0],
        )
        await interaction.response.edit_message(view=updated)


class AboutLayoutView(discord.ui.LayoutView):
    """Components V2 About panel with an owner-restricted page selector."""
    # Least privilege: view/send/read, embeds/files, keyguard message deletion,
    # server channel/role setup, persona webhooks, and public auto-threads.
    ADD_BOT_PERMISSIONS = DISCORD_INVITE_PERMISSIONS
    ADD_BOT_URL = discord_invite_url()
    WEBSITE_URL = "https://ashenai.freesrv.com"

    def __init__(self, stats: dict[str, str], owner_id: int, page: str = "overview"):
        super().__init__(timeout=300)
        self.stats = dict(stats)
        self.owner_id = int(owner_id)
        self.developer_id = int(config.OWNER_ID or 0) or int(owner_id or 0)
        self.page = page if page in ("overview", "credits") else "overview"

        if self.page == "overview":
            ping = str(self.stats.get("Ping", "Unavailable")).removesuffix(" ms").removesuffix("ms")
            content = (
                f"### {icons.custom(ICON_STATS, '')} About AshenAI\n"
                f"Servers: **{self.stats.get('Servers', 'Unavailable')}**\n"
                f"Users: **{self.stats.get('Users', 'Unavailable')}**\n"
                f"User installs: **{self.stats.get('User installs', 'Unavailable')}**\n"
                f"Shards: **{self.stats.get('Shards', 'Unavailable')}**\n"
                f"Uptime: **{self.stats.get('Uptime', 'Unavailable')}**\n"
                f"Ping: **{ping}ms**"
            )
        else:
            owner_mention = f"https://discord.com/users/{self.developer_id}" if self.developer_id else "https://discord.com"
            content = (
                f"### {icons.custom('chart', '')} Credits\n\n"
                "**Development**\n"
                f"> **[xYkel]({owner_mention})** • {icons.custom(ICON_CROWN, '')} Founder & Main Developer\n\n"
                "**AshenAI Core Team**\n"
                "Maintainers and project contributors.\n\n"
                "**AI & Media Providers**\n"
                "OpenAI • Anthropic • Google • OpenRouter\n"
                "Cloudflare Workers AI • Z.AI • AI Horde"
            )

        container = discord.ui.Container(
            discord.ui.TextDisplay(content),
            discord.ui.ActionRow(AboutPageSelect(self)),
        )
        self.add_item(container)

        self.add_item(
            discord.ui.ActionRow(
                discord.ui.Button(
                    label="Add AshenAI",
                    style=discord.ButtonStyle.link,
                    url=self.ADD_BOT_URL,
                    emoji=icons.emoji(ICON_ADD),
                ),
                discord.ui.Button(
                    label="Website",
                    style=discord.ButtonStyle.link,
                    url=self.WEBSITE_URL,
                    emoji=icons.emoji(ICON_WEB),
                ),
            )
        )


# ---------------- /ask controls ----------------


class AskCompareModal(discord.ui.Modal, title="Compare AI models"):
    """Collect a comparison prompt without exposing a separate slash command."""

    def __init__(self, cog, owner_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.owner_id = int(owner_id)
        self.question = discord.ui.TextInput(
            label="Question", placeholder="Ask both models the same question",
            min_length=1, max_length=2000,
        )
        self.other_model = discord.ui.TextInput(
            label="Second model", placeholder="Exact provider model ID",
            min_length=1, max_length=100,
        )
        self.other_provider = discord.ui.TextInput(
            label="Second provider (optional)",
            placeholder="Leave blank to use your current provider",
            required=False, max_length=32,
        )
        self.add_item(self.question)
        self.add_item(self.other_model)
        self.add_item(self.other_provider)

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "This comparison form belongs to the person who opened it.",
                ephemeral=True,
            )
            return
        provider = self.other_provider.value.strip().lower() or None
        await self.cog.run_compare(
            interaction, self.question.value.strip(),
            self.other_model.value.strip(), provider,
        )


class AskPanelView(discord.ui.View):
    """Top-level /ask navigation: controls and options are kept separate."""

    def __init__(self, cog, owner_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.owner_id = int(owner_id)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "These /ask options belong to the person who opened them.",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(
        label="Controls", style=discord.ButtonStyle.secondary,
        custom_id="ashen:ask:controls",
    )
    async def controls(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(
            content="**/ask · Controls**\nManage your current channel conversation.",
            embed=None, view=AskControlsView(self.cog, self.owner_id),
        )

    @discord.ui.button(
        label="Options", style=discord.ButtonStyle.primary,
        custom_id="ashen:ask:options",
    )
    async def options(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(
            content="**/ask · Options**\nCompare answers across your authorized AI models.",
            embed=None, view=AskOptionsView(self.cog, self.owner_id),
        )


class AskControlsView(discord.ui.View):
    """Conversation controls nested under /ask → Controls."""

    def __init__(self, cog, owner_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.owner_id = int(owner_id)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "These conversation controls belong to the person who opened them.",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(
        label="Reset conversation", style=discord.ButtonStyle.danger,
        custom_id="ashen:ask:reset",
    )
    async def reset_conversation(self, interaction: discord.Interaction, button: discord.ui.Button):
        removed = await history.clear(self.owner_id, scope_for(interaction.channel_id))
        await interaction.response.edit_message(
            content=f"Conversation reset. Removed {removed} stored message(s) from this channel.",
            embed=None, view=AskPanelView(self.cog, self.owner_id),
        )

    @discord.ui.button(
        label="Back", style=discord.ButtonStyle.secondary,
        custom_id="ashen:ask:controls:back",
    )
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(
            content="**Ask AshenAI**\nChoose Controls to manage your conversation or Options to compare models.",
            view=AskPanelView(self.cog, self.owner_id),
        )


class AskOptionsView(discord.ui.View):
    """Model and response options nested under /ask → Options."""

    def __init__(self, cog, owner_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.owner_id = int(owner_id)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "These /ask options belong to the person who opened them.",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(
        label="Compare models", style=discord.ButtonStyle.primary,
        custom_id="ashen:ask:compare",
    )
    async def compare_models(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(AskCompareModal(self.cog, self.owner_id))

    @discord.ui.button(
        label="Back", style=discord.ButtonStyle.secondary,
        custom_id="ashen:ask:options:back",
    )
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(
            content="**Ask AshenAI**\nChoose Controls to manage your conversation or Options to compare models.",
            view=AskPanelView(self.cog, self.owner_id),
        )


# ---------------- the cog ----------------


class AshenCog(commands.Cog):
    settings = app_commands.Group(
        name="settings",
        description="AI connections, credentials, model consent, and personal preferences",
    )
    profile = app_commands.Group(
        name="profile",
        description="Create, list, and switch saved profiles",
        parent=settings,
    )
    personality_group = app_commands.Group(
        name="personality",
        description="Choose, build, and list saved personalities",
        parent=settings,
    )

    def __init__(self, bot):
        """__init__ command."""
        self.bot = bot

    async def cog_load(self):
        self.ctx_summary = app_commands.ContextMenu(
            name="Summarize with AshenAI", callback=self.summarize_ctx
        )
        self.ctx_translate = app_commands.ContextMenu(
            name="Translate to English", callback=self.translate_ctx
        )
        self.bot.tree.add_command(self.ctx_summary)
        self.bot.tree.add_command(self.ctx_translate)
        asyncio.create_task(self._sync_emoji_assets())

    async def _sync_emoji_assets(self) -> None:
        """Provider logos first, then the one-shot ai_* upload when no map exists."""
        await self._sync_provider_emojis()
        await self._sync_app_emojis()

    async def _sync_app_emojis(self) -> None:
        """Upload the bundled ai_* emoji and activate the map immediately.

        Runs only when `data/emoji_map.json` is missing, so it happens once per
        deployment; existing application emoji are reused. Failures log status
        codes or exception types only and leave the Unicode fallbacks in place.
        """
        try:
            await self.bot.wait_until_ready()
            session = getattr(self.bot, "http_session", None)
            app_id = getattr(self.bot, "application_id", None)
            if session is None or not app_id or not config.DISCORD_TOKEN:
                return
            await emoji_upload.sync(
                session=session,
                app_id=str(app_id),
                token=config.DISCORD_TOKEN,
            )
        except Exception as exc:  # noqa: BLE001 - cosmetic sync must not crash bot
            log.warning("app emoji sync failed: %s", type(exc).__name__)

    async def _sync_provider_emojis(self) -> None:
        """Create custom provider-logo emojis for all setup selectors.

        Prefer bundled PNG assets. Media providers without a bundled image use
        their catalogue logo URL, normalized to a transparent 128px PNG.
        """
        try:
            await self.bot.wait_until_ready()
            app_id = getattr(self.bot, "application_id", None)
            token = config.DISCORD_TOKEN
            session = getattr(self.bot, "http_session", None)
            if not app_id or not token or session is None:
                return
            headers = {"Authorization": f"Bot {token}"}
            base = f"https://discord.com/api/v10/applications/{app_id}/emojis"
            ids: dict[str, str] = dict(_load_runtime_provider_emojis())
            assets = Path(__file__).parent / "assets" / "provider_logos"
            supported_provider_logos = (
                set(gateway.PROVIDERS)
                | set(providers.catalog.IMAGE_PROVIDERS)
                | set(providers.catalog.VOICE_PROVIDERS)
            )
            # Google AI Studio uses the bundled Gemini logo under its canonical
            # asset name, but do not upload it when Google/Gemini is not enabled.
            if supported_provider_logos.intersection({"google", "gemini"}):
                supported_provider_logos.add("gemini")
            local_logo_keys = {
                path.stem for path in assets.glob("*.png")
                if path.is_file() and path.stem in supported_provider_logos
            }
            logo_sources: dict[str, str] = {}
            for catalogue in (
                providers.catalog.IMAGE_PROVIDERS,
                providers.catalog.VOICE_PROVIDERS,
            ):
                for key, spec in catalogue.items():
                    if key in supported_provider_logos and getattr(spec, "logo_url", None):
                        logo_sources[key] = spec.logo_url
            # PNG favicon endpoints for providers whose catalogue logo is SVG/ICO.
            logo_sources.update({
                key: url
                for key, url in {
                    "aihorde": "https://www.google.com/s2/favicons?domain=aihorde.net&sz=128",
                    "deepgram": "https://www.google.com/s2/favicons?domain=deepgram.com&sz=128",
                }.items()
                if key in supported_provider_logos
            })
            provider_logo_keys = sorted(local_logo_keys | set(logo_sources))
            if ids.get("_version") == _EMOJI_ASSET_VERSION and all(
                provider in ids for provider in provider_logo_keys
            ):
                return
            async with session.get(base, headers=headers) as resp:
                if resp.status != 200:
                    log.warning("provider emoji list failed status=%s", resp.status)
                    return
                payload = await resp.json()
                emoji_items = (
                    payload.get("items", []) if isinstance(payload, dict) else payload
                )
                if isinstance(emoji_items, list):
                    for emoji in emoji_items:
                        if (
                            isinstance(emoji, dict)
                            and emoji.get("name")
                            and emoji.get("id")
                        ):
                            ids[str(emoji["name"])] = str(emoji["id"])
            all_updated = True
            for provider in provider_logo_keys:
                if provider in local_logo_keys:
                    image_bytes = (assets / f"{provider}.png").read_bytes()
                else:
                    logo_url = logo_sources.get(provider)
                    if not logo_url or not logo_url.startswith("https://"):
                        all_updated = False
                        log.warning("provider logo source unavailable provider=%s", provider)
                        continue
                    try:
                        async with session.get(
                            logo_url,
                            timeout=aiohttp.ClientTimeout(total=15),
                            headers={"User-Agent": "AshenAI/1.0 provider-logo-sync"},
                        ) as logo_resp:
                            if logo_resp.status != 200:
                                all_updated = False
                                log.warning(
                                    "provider logo download failed provider=%s status=%s",
                                    provider, logo_resp.status,
                                )
                                continue
                            raw_logo = await logo_resp.read()
                        from PIL import Image
                        with Image.open(io.BytesIO(raw_logo)) as source:
                            source.load()
                            logo = source.convert("RGBA")
                            logo.thumbnail((112, 112), Image.Resampling.LANCZOS)
                            canvas = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
                            canvas.alpha_composite(
                                logo, ((128 - logo.width) // 2, (128 - logo.height) // 2)
                            )
                            output = io.BytesIO()
                            canvas.save(output, format="PNG", optimize=True)
                            image_bytes = output.getvalue()
                    except Exception as exc:  # noqa: BLE001 - one missing logo must not block other providers
                        all_updated = False
                        log.warning(
                            "provider logo processing failed provider=%s error=%s",
                            provider, type(exc).__name__,
                        )
                        continue
                image = "data:image/png;base64," + base64.b64encode(image_bytes).decode()
                existing_id = ids.get(provider)
                if existing_id:
                    async with session.delete(
                        f"{base}/{existing_id}", headers=headers
                    ) as resp:
                        if resp.status not in (200, 204, 404):
                            all_updated = False
                            log.warning(
                                "provider emoji update failed provider=%s status=%s",
                                provider,
                                resp.status,
                            )
                            continue
                    ids.pop(provider, None)
                async with session.post(
                    base,
                    json={"name": provider, "image": image},
                    headers=headers,
                ) as resp:
                    if resp.status in (200, 201):
                        created = await resp.json()
                        if created.get("id"):
                            ids[provider] = str(created["id"])
                        else:
                            all_updated = False
                    else:
                        all_updated = False
                        log.warning(
                            "provider emoji create failed provider=%s status=%s",
                            provider,
                            resp.status,
                        )
            if all_updated and all(provider in ids for provider in provider_logo_keys):
                ids["_version"] = _EMOJI_ASSET_VERSION
            else:
                ids.pop("_version", None)
            if ids:
                _RUNTIME_EMOJI_FILE.write_text(
                    json.dumps(ids, indent=2, sort_keys=True)
                )
        except Exception as exc:  # noqa: BLE001 - cosmetic sync must not crash bot
            log.warning("provider emoji sync failed: %s", type(exc).__name__)

    async def cog_unload(self):
        self.bot.tree.remove_command(
            "Summarize with AshenAI", type=discord.AppCommandType.message
        )
        self.bot.tree.remove_command(
            "Translate to English", type=discord.AppCommandType.message
        )

    async def allowed_here(self, interaction: discord.Interaction) -> bool:
        ch = interaction.channel
        cid = ch.parent_id if isinstance(ch, discord.Thread) else interaction.channel_id
        if await chat.channel_allowed(interaction.guild_id, cid):
            return True
        await interaction.response.send_message(
            "I'm restricted to a different channel on this server.", ephemeral=True
        )
        return False

    # ----- about -----

    @app_commands.command(name="about", description="About AshenAI, live bot statistics, and credits")
    async def about_cmd(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=False, thinking=True)
        guild_count = len(self.bot.guilds)
        user_count = 0
        try:
            row = await db.fetchone(
                "SELECT COUNT(DISTINCT user_id) AS total FROM users"
            )
            user_count = int(row["total"] or 0) if row else 0
        except Exception as exc:  # noqa: BLE001 - stats must not break /about
            log.warning("about user count unavailable: %s", type(exc).__name__)

        # Only display the install count when Discord actually supplies it.
        user_installs = None
        try:
            app_info = await self.bot.application_info()
            value = getattr(app_info, "approximate_user_install_count", None)
            if value is not None:
                user_installs = int(value)
        except (discord.HTTPException, AttributeError, TypeError, ValueError):
            pass

        shard_count = int(getattr(self.bot, "shard_count", None) or 1)
        uptime_seconds = max(0, int(time.time() - getattr(self.bot, "started_at", time.time())))
        hours, remainder = divmod(uptime_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        uptime = f"{hours}h {minutes}m {seconds}s"
        ping_ms = max(0, round(float(getattr(self.bot, "latency", 0.0) or 0.0) * 1000))
        installs_text = f"**{user_installs:,}**" if user_installs is not None else "**Unavailable**"

        stats = {
            "Servers": f"{guild_count:,}",
            "Users": f"{user_count:,}",
            "User installs": f"{user_installs:,}" if user_installs is not None else "Unavailable",
            "Shards": f"{shard_count:,}",
            "Uptime": uptime,
            "Ping": f"{ping_ms} ms",
        }
        view = AboutLayoutView(stats, interaction.user.id)
        await interaction.followup.send(
            view=view,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    # ----- setup & account -----

    @settings.command(
        name="consent", description="Review or revoke your AI model and media billing authorizations"
    )
    async def consent_cmd(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        records = await _load_user_consent_records(interaction.user.id)
        view = ConsentManagementView(interaction.user.id, records)
        await interaction.followup.send(
            embed=view.build_embed(), view=view, ephemeral=True
        )

    @settings.command(
        name="panel", description="Open your private AshenAI settings and connections hub"
    )
    async def settings_cmd(self, interaction: discord.Interaction):
        """Open the broader private hub for AI, image, and Great Sage connections."""
        try:
            await insights.record_event(interaction.user.id, "settings_opened")
        except Exception as exc:  # noqa: BLE001 - analytics must not block settings
            log.warning("settings event record failed: %s", type(exc).__name__)
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            status = await _setup_connection_status(interaction.user.id)
        except Exception as exc:  # noqa: BLE001 - settings must remain available
            log.warning("settings status lookup failed: %s", type(exc).__name__)
            status = {}
        view = UnifiedSetupView(
            self.bot, interaction.user.id, mode="overview", setup_status=status
        )
        await interaction.followup.send(view=view, ephemeral=True)

    @settings.command(
        name="voice", description="Configure your personal Great Sage speaking voice"
    )
    async def settings_voice_cmd(self, interaction: discord.Interaction):
        speed = await voice_settings.get_voice_speed(interaction.user.id)
        await interaction.response.send_message(
            embed=voice_settings.voice_settings_embed(speed),
            view=voice_settings.VoiceSettingsView(interaction.user.id, speed),
            ephemeral=True,
        )

    @settings.command(
        name="identity",
        description="Choose or customize AshenAI identity independently of provider and model",
    )
    @app_commands.choices(identity=PERSONA_CHOICES)
    @app_commands.describe(
        identity="Great Sage is the default; choose another built-in or custom identity",
        custom_name="Name for your custom identity; required for custom",
        custom_text="Custom identity instructions; required for custom",
    )
    async def identity_cmd(
        self,
        interaction: discord.Interaction,
        identity: Optional[app_commands.Choice[str]] = None,
        custom_name: Optional[app_commands.Range[str, 1, 50]] = None,
        custom_text: Optional[app_commands.Range[str, 1, 1000]] = None,
    ):
        uid = interaction.user.id
        if identity is None:
            row = await db.fetchone(
                "SELECT personality, custom_prompt FROM users WHERE user_id=?", (uid,)
            )
            selected = str(row["personality"]) if row and row["personality"] else "great_sage"
            if selected == "custom" and row and row["custom_prompt"]:
                label = str(row["custom_prompt"]).splitlines()[0].removeprefix("You are ").rstrip(".")
            else:
                label = "Great Sage (default)" if selected == "great_sage" else selected.replace("_", " ").title()
            embed = _brand_embed(
                "Your AshenAI identity",
                f"**Current identity:** {label}\n\n"
                "**Available identities:** " + ", ".join(item.name for item in PERSONA_CHOICES)
                + "\n\nChoose an identity with /settings identity. For custom, provide a name "
                "and your own instructions. Identity is independent of your AI provider, model, and voice.",
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        if identity.value == "custom" and (not custom_name or not custom_text):
            await interaction.response.send_message(
                "For a custom identity, provide both custom_name and custom_text.",
                ephemeral=True,
            )
            return
        chosen = identity.value
        if chosen == "custom":
            clean_name = custom_name.strip()
            prompt = f"You are {clean_name}.\n\n{custom_text.strip()}"[:1000]
        else:
            prompt = None
        await db.execute(
            "INSERT INTO users(user_id, personality, custom_prompt, personality_custom, created_at) "
            "VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET "
            "personality=excluded.personality, custom_prompt=excluded.custom_prompt, personality_custom=1",
            (uid, chosen, prompt, 1, int(time.time())),
        )
        label = custom_name.strip() if chosen == "custom" and custom_name else chosen.replace("_", " ").title()
        await interaction.response.send_message(
            f"AshenAI identity set to **{label}**. Your provider, model, and voice settings were left unchanged.",
            ephemeral=True,
        )

    @settings.command(
        name="keys", description="Manage, rotate or remove your saved provider API keys"
    )
    @app_commands.choices(provider=PROVIDER_CHOICES)
    async def keys_cmd(
        self, interaction: discord.Interaction, provider: app_commands.Choice[str]
    ):
        await interaction.response.defer(ephemeral=True, thinking=True)
        uid = interaction.user.id
        try:
            saved = await credentials.list_keys(uid, provider.value)
        except credentials.CredentialDecryptionError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
            return
        if not saved:
            await interaction.followup.send(
                "No saved keys for **{}**. Run /settings panel to connect one.".format(
                    provider_branding.provider_label(provider.value)
                ),
                ephemeral=True,
            )
            return
        row = await db.fetchone(
            "SELECT model FROM users WHERE user_id=? AND provider=?",
            (uid, provider.value),
        )
        view = ManageKeysView(
            self.bot, uid, provider.value, saved, row["model"] if row else None
        )
        await interaction.followup.send(
            embed=view.build_embed(), view=view, ephemeral=True
        )

    @settings.command(
        name="provider", description="Switch to a provider you already added a key for"
    )
    @app_commands.choices(name=PROVIDER_CHOICES)
    async def provider_cmd(
        self, interaction: discord.Interaction, name: app_commands.Choice[str]
    ):
        await interaction.response.defer(ephemeral=True)
        uid = interaction.user.id
        chosen = name.value
        from core import ai_policy
        selected_default = None
        for candidate_model in models.catalog(chosen):
            if await ai_policy.model_allowed_for_user(uid, chosen, candidate_model):
                selected_default = candidate_model
                break
        has_key = await db.fetchone(
            "SELECT 1 FROM user_keys WHERE user_id=? AND provider=? UNION ALL SELECT 1 FROM provider_credentials WHERE user_id=? AND provider=? AND enabled=1 LIMIT 1",
            (uid, chosen, uid, chosen),
        )

        oauth_key = None
        oauth_error: str | None = None
        if not has_key and chosen == "openrouter":
            # OAuth credentials are stored locally in encrypted SQLite.
            try:
                oauth_key = await chat.load_oauth_key(uid)
            except chat.UserError as exc:
                oauth_error = str(exc)

        if has_key:
            effective_provider = chosen
            effective_model = selected_default
            if selected_default:
                extra = (
                    f"{models.billing_label(chosen, selected_default)} model set to **{selected_default}**. "
                    "You can change it anytime with `/settings model`."
                )
            else:
                extra = (
                    "No model is currently authorized for this provider. Use /settings panel to confirm a conditional Free tier or explicitly approve a paid/unverified model."
                )
        elif chosen == "openrouter":
            effective_provider = "openrouter"
            effective_model = selected_default or "openrouter/free"
            if oauth_error:
                extra = f"Local OAuth check failed: {oauth_error}"
            elif oauth_key:
                extra = (
                    "Your connected OAuth key is ready. "
                    "Model set to **openrouter/free**."
                )
            else:
                extra = "You have no key for it yet: run `/settings panel`."
        elif selected_default:
            effective_provider = chosen
            effective_model = selected_default
            extra = (
                "You have no key for it yet: run `/settings panel`. "
                f"Model default: **{selected_default}** ({models.billing_label(chosen, selected_default)}). "
            )
        else:
            effective_provider = "openrouter"
            effective_model = "openrouter/free"
            extra = (
                "No currently authorized model is available on "
                f"**{provider_branding.provider_label(chosen)}**, so "
                "**openrouter/free** is the safe fallback. Run `/settings panel` to add a key "
                "for that provider or connect OpenRouter OAuth."
            )

        await db.execute(
            "INSERT INTO users(user_id, provider, model, created_at) VALUES(?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET provider=excluded.provider, model=excluded.model",
            (uid, effective_provider, effective_model, int(time.time())),
        )
        await interaction.followup.send(
            f"Provider set to **{provider_branding.provider_label(effective_provider)}**. {extra}",
            ephemeral=True,
        )

    @settings.command(name="model", description="View or set your current model")
    @app_commands.describe(
        name="Optional: model name exactly as in your provider's docs"
    )
    async def model_cmd(
        self,
        interaction: discord.Interaction,
        name: Optional[app_commands.Range[str, 1, 100]] = None,
    ):
        # Acknowledge first: Discord's initial-response deadline is ~3s, and a
        # DB/network lookup before responding can show up as
        # "application did not respond".
        await interaction.response.defer(ephemeral=True)
        try:
            from core import ai_policy
            if name is None:
                provider, model = await gateway.resolve_provider(interaction.user.id, billing_mode="paid")
                if provider and model and not await ai_policy.model_allowed_for_user(interaction.user.id, provider, model):
                    await interaction.followup.send(
                        f"Your saved model {provider}/{model} needs explicit consent. Use /settings panel to approve it or select a verified Free model.",
                        ephemeral=True,
                    )
                    return
                if provider != "openrouter":
                    oauth_key = await chat.maybe_migrate_existing_oauth(
                        interaction.user.id
                    )
                    if oauth_key:
                        provider, model = "openrouter", "openrouter/free"
                provider_emoji = _provider_emoji(provider)
                provider_mark = f"{provider_emoji} " if provider_emoji else ""
                view = discord.ui.LayoutView(timeout=300)
                view.add_item(discord.ui.Container(discord.ui.TextDisplay(content=(
                    "### 🤖 Active AI Configuration\n"
                    f"**Provider:** {provider_mark}`{provider_branding.provider_label(provider)}`\n"
                    f"**Model:** `{_normalize_model_id(model)}`\n\n"
                    "*Use `/settings panel` to change providers or `/settings model <name>` to switch models.*"
                ))))
                await interaction.followup.send(view=view, ephemeral=True)
                return

            clean = name.strip()
            if not clean:
                await interaction.followup.send(
                    "Give me a model name, or run `/settings model` with no argument to view yours.",
                    ephemeral=True,
                )
                return

            row = await db.fetchone(
                "SELECT provider FROM users WHERE user_id=?",
                (interaction.user.id,),
            )
            provider = row["provider"] if row and row["provider"] else None
            note = ""
            if provider and not await ai_policy.model_allowed_for_user(
                interaction.user.id, provider, clean
            ):
                await interaction.followup.send(
                    f"{provider}/{clean} is labelled {models.billing_label(provider, clean)} and is not authorized. "
                    "Use /settings panel to provide explicit consent for this exact model, or choose a verified Free model.",
                    ephemeral=True,
                )
                return

            await db.execute(
                "INSERT INTO users(user_id, model, created_at) VALUES(?,?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET model=excluded.model",
                (interaction.user.id, clean, int(time.time())),
            )
            provider_label = provider_branding.provider_label(provider) if provider else "your provider"
            provider_emoji = _provider_emoji(provider) if provider else None
            provider_mark = f"{provider_emoji} " if provider_emoji else ""
            view = discord.ui.LayoutView(timeout=300)
            view.add_item(discord.ui.Container(discord.ui.TextDisplay(content=(
                "### 🤖 Active AI Configuration\n"
                f"**Provider:** {provider_mark}`{provider_label}`\n"
                f"**Model:** `{_normalize_model_id(clean)}`\n\n"
                "*Use `/settings panel` to change providers or `/settings model <name>` to switch models.*"
            ))))
            await interaction.followup.send(view=view, ephemeral=True)
        except Exception as exc:  # noqa: BLE001 - user-facing lookup failure
            log.warning(
                "model lookup/update failed for user %s: %s",
                interaction.user.id,
                type(exc).__name__,
            )
            await interaction.followup.send(
                "Couldn't load or update your current model selection. Try again in a moment.",
                ephemeral=True,
            )

    @model_cmd.autocomplete("name")
    async def model_autocomplete(self, interaction: discord.Interaction, current: str):
        """Real model names for your current provider; favorites first (guide A4)."""
        uid = interaction.user.id
        row = await db.fetchone("SELECT provider FROM users WHERE user_id=?", (uid,))
        provider = row["provider"] if row and row["provider"] else None
        if not provider:
            # Informational only: chat still requires /settings panel before anything works.
            return [
                app_commands.Choice(
                    name="Run /settings panel first to pick a provider",
                    value=(current or "gpt-4o-mini")[:100],
                )
            ]
        favs = await models.favorites(uid, provider)
        names = models.search(provider, current, favs)
        # An empty list lets the user type any name -- new models appear before
        # the catalog does, and typed names are always accepted by /settings model.
        return [app_commands.Choice(name=n[:100], value=n[:100]) for n in names[:25]]

    @settings.command(name="revoke", description="Delete a saved API key")
    @app_commands.choices(provider=PROVIDER_CHOICES)
    async def revoke_cmd(
        self, interaction: discord.Interaction, provider: app_commands.Choice[str]
    ):
        n = await db.execute(
            "DELETE FROM user_keys WHERE user_id=? AND provider=?",
            (interaction.user.id, provider.value),
        )
        n += await db.execute(
            "DELETE FROM provider_credentials WHERE user_id=? AND provider=?",
            (interaction.user.id, provider.value),
        )
        label = provider_branding.provider_label(provider.value)
        msg = (
            icons.custom("trash", "🗑️") + f" Your **{label}** key was deleted."
            if n
            else f"You had no **{label}** key saved."
        )
        await interaction.response.send_message(msg, ephemeral=True)

    @app_commands.command(
        name="deletedata",
        description="Delete ALL your keys, history, usage and characters",
    )
    @app_commands.describe(confirm="Type DELETE (capitals) to confirm")
    async def deletedata_cmd(self, interaction: discord.Interaction, confirm: str):
        if confirm.strip() != "DELETE":
            await interaction.response.send_message(
                "Nothing deleted. Type DELETE exactly to confirm.", ephemeral=True
            )
            return
        uid = interaction.user.id
        # Reuse the privacy center's complete deletion path so /deletedata and
        # the button-based flow cannot drift apart.
        from bot.privacy_cog import delete_user_data

        oauth_deleted = await delete_user_data(uid, self.bot)
        if oauth_deleted is True:
            detail = " Local data and the OpenRouter OAuth credential were deleted."
        elif oauth_deleted is False:
            detail = (
                " Local data was deleted, but OpenRouter OAuth removal could not be confirmed. "
                "Reconnect OpenRouter through /settings panel → OpenRouter → Connect with OAuth."
            )
        else:
            detail = " Local data was deleted; no OpenRouter OAuth credential was present."
        await interaction.response.send_message(
            icons.custom_prefix("check_circle", "✅") + detail,
            ephemeral=True,
        )

    @personality_group.command(
        name="set", description="Change how the AI talks to you"
    )
    @app_commands.choices(preset=PERSONA_CHOICES)
    @app_commands.describe(
        preset="A style",
        custom_text="Only for 'custom': your own instructions (max 1000 chars)",
    )
    async def personality_cmd(
        self,
        interaction: discord.Interaction,
        preset: app_commands.Choice[str],
        custom_text: Optional[app_commands.Range[str, 1, 1000]] = None,
    ):
        if preset.value == "custom" and not custom_text:
            await interaction.response.send_message(
                "For 'custom' also fill in `custom_text`.", ephemeral=True
            )
            return
        await db.execute(
            "INSERT INTO users(user_id, personality, custom_prompt, personality_custom, created_at) "
            "VALUES(?,?,?,1,?) ON CONFLICT(user_id) DO UPDATE SET "
            "personality=excluded.personality, custom_prompt=excluded.custom_prompt, "
            "personality_custom=1",
            (interaction.user.id, preset.value, custom_text, int(time.time())),
        )
        await interaction.response.send_message(
            f"Personality set to **{preset.value}**. This overrides any server default personality.",
            ephemeral=True,
        )

    @settings.command(
        name="retention",
        description="How long to keep your chat history (auto-deleted daily)",
    )
    @app_commands.choices(days=RETENTION_CHOICES)
    async def retention_cmd(
        self, interaction: discord.Interaction, days: app_commands.Choice[int]
    ):
        uid = interaction.user.id
        await db.execute(
            "INSERT INTO users(user_id, retention_days, created_at) VALUES(?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET retention_days=excluded.retention_days",
            (uid, days.value, int(time.time())),
        )
        if days.value == 0:
            await interaction.response.send_message(
                icons.custom("doc", "🗄️")
                + " Your chat history is now kept forever (until you delete it with `/deletedata`).",
                ephemeral=True,
            )
            return
        removed = await history.purge_user(uid)
        await interaction.response.send_message(
            icons.custom("doc", "🗄️")
            + f" History kept for **{days.value} days**, older messages deleted automatically every day. "
            f"Removed {removed} old message(s) now.",
            ephemeral=True,
        )

    @settings.command(
        name="budget",
        description="Monthly token budget (an estimate) that stops runaway spending",
    )
    @app_commands.describe(
        tokens="Tokens per month, e.g. 500000. Leave empty to only show status.",
        clear="Remove your monthly token budget",
        paid_auto_failover="Allow automatic fallback to paid/unknown models you already approved",
        max_output_tokens="Maximum output tokens per request (128–8192)",
    )
    async def budget_cmd(
        self,
        interaction: discord.Interaction,
        tokens: Optional[app_commands.Range[int, 1, 1_000_000_000]] = None,
        clear: Optional[bool] = None,
        paid_auto_failover: Optional[bool] = None,
        max_output_tokens: Optional[app_commands.Range[int, 128, 8192]] = None,
    ):
        uid = interaction.user.id
        if clear:
            await db.execute(
                "INSERT INTO users(user_id, monthly_token_budget, created_at) VALUES(?,NULL,?) "
                "ON CONFLICT(user_id) DO UPDATE SET monthly_token_budget=NULL",
                (uid, int(time.time())),
            )
            budget_status_line = "Your monthly budget has been removed. Only daily caps apply."
            used_tokens = await limits.month_tokens(uid)
        elif tokens:
            await db.execute(
                "INSERT INTO users(user_id, monthly_token_budget, created_at) VALUES(?,?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET monthly_token_budget=excluded.monthly_token_budget",
                (uid, int(tokens), int(time.time())),
            )
            budget_status_line = f"**Budget set:** ~{int(tokens):,} tokens/month. I warn at 80% and stop at 100%."
            used_tokens = await limits.month_tokens(uid)
        else:
            row = await db.fetchone(
                "SELECT monthly_token_budget FROM users WHERE user_id=?", (uid,)
            )
            budget = int(row["monthly_token_budget"]) if row and row["monthly_token_budget"] else 0
            used_tokens = await limits.month_tokens(uid)
            budget_status_line = (
                f"**Budget:** {used_tokens:,} of ~{budget:,} estimated tokens used this month."
                if budget else
                "No monthly budget is set. Daily caps still apply."
            )
        from core import ai_policy
        if paid_auto_failover is not None:
            await ai_policy.set_paid_auto_failover(uid, bool(paid_auto_failover))
        auto_failover_enabled = await ai_policy.has_paid_auto_failover(uid)
        if max_output_tokens is not None:
            await limits.set_max_output_tokens(uid, int(max_output_tokens))
        output_cap = await limits.configured_max_output_tokens(uid)
        content = (
            "### 💰 Monthly Token Budget\n"
            f"{budget_status_line}\n"
            f"**This month so far:** `{used_tokens:,}` reported/estimated tokens\n"
            f"**Max output per request:** `{output_cap:,}` tokens\n"
            f"**Paid auto-failover:** {'Enabled' if auto_failover_enabled else 'Off (default)'}\n\n"
            "*Use `/settings budget tokens=500000` to set your monthly token limit, or "
            "`/settings budget max_output_tokens=1024` to cap each response. "
            "Use `/settings budget paid_auto_failover:true` only if you want automatic fallback "
            "to paid or unverified models that you have separately approved.*\n"
            "*Missing provider usage is conservatively estimated from text. This is not a currency-denominated bill cap.*"
        )
        view = discord.ui.LayoutView(timeout=300)
        view.add_item(discord.ui.Container(discord.ui.TextDisplay(content=content)))
        await interaction.response.send_message(view=view, ephemeral=True)

    # ----- chatting -----

    @app_commands.command(
        name="ask", description="Ask AshenAI or open conversation controls and model options"
    )
    @app_commands.describe(
        question="Your question. Leave blank to open reset and model-comparison controls."
    )
    async def ask_cmd(
        self,
        interaction: discord.Interaction,
        question: Optional[app_commands.Range[str, 1, 4000]] = None,
    ):
        if question is None:
            embed = _brand_embed(
                "Ask AshenAI",
                "Send a question with /ask for a one-shot answer. Use the controls below "
                "to reset this channel's conversation or compare two AI models.",
            )
            await interaction.response.send_message(
                embed=embed, view=AskPanelView(self, interaction.user.id), ephemeral=True,
            )
            return
        if not await self.allowed_here(interaction):
            return
        await interaction.response.defer()
        await chat.answer(
            self.bot, interaction.user.id, "", chat.followup_sender(interaction),
            user_text=question, one_shot=True,
        )

    @app_commands.command(
        name="chat", description="Chat with memory (remembered per channel)"
    )
    async def chat_cmd(
        self,
        interaction: discord.Interaction,
        message: app_commands.Range[str, 1, 4000],
    ):
        if not await self.allowed_here(interaction):
            return
        await interaction.response.defer()
        send = chat.followup_sender(interaction)
        scope = scope_for(interaction.channel_id)
        thinking = None
        ch = interaction.channel
        # A1: in a normal channel with the switch on, continue the chat in a thread.
        if (
            interaction.guild_id
            and isinstance(ch, discord.TextChannel)
            and await self.auto_thread_on(interaction.guild_id)
        ):
            try:
                thinking = await interaction.followup.send(
                    icons.custom("ai_dots", "<:ai_dots:1580214565113692170>") + " Thinking",
                    wait=True,
                )
                thread = await thinking.create_thread(
                    name=message[:50], auto_archive_duration=1440
                )
                scope = scope_for(thread.id)

                async def send(content, ephemeral=False, **kw):  # noqa: F811 - thread wrapper
                    return await thread.send(content)
            except discord.HTTPException:
                # Missing permissions or archived: fall back to the channel, never fail the request.
                log.info(
                    "auto-thread failed in guild %s; replying in channel",
                    interaction.guild_id,
                )
        await chat.answer(
            self.bot,
            interaction.user.id,
            scope,
            send,
            user_text=message,
            thinking=thinking,
        )

    @app_commands.command(
        name="reset", description="Clear your conversation history in this channel"
    )
    async def reset_cmd(self, interaction: discord.Interaction):
        """Clear only this user's history for the current channel."""
        removed = await history.clear(
            interaction.user.id, scope_for(interaction.channel_id)
        )
        await interaction.response.send_message(
            f"Conversation reset. Removed {removed} stored message(s) from this channel.",
            ephemeral=True,
        )

    @app_commands.command(
        name="compare", description="Compare two authorized AI models side by side"
    )
    @app_commands.describe(
        question="The same question to send to both models",
        other_model="Exact model ID for the second model",
        other_provider="Provider for the second model (defaults to your current provider)",
    )
    async def compare_cmd(
        self,
        interaction: discord.Interaction,
        question: app_commands.Range[str, 1, 2000],
        other_model: app_commands.Range[str, 1, 100],
        other_provider: Optional[str] = None,
    ):
        """Compare the active model with another explicitly authorized model."""
        await self.run_compare(
            interaction, question.strip(), other_model.strip(),
            other_provider.strip().lower() if other_provider else None,
        )

    async def auto_thread_on(self, guild_id: int) -> bool:
        row = await db.fetchone(
            "SELECT auto_thread FROM guild_settings WHERE guild_id=?", (guild_id,)
        )
        return bool(row and row["auto_thread"])

    async def run_compare(
        self, interaction: discord.Interaction, question: str,
        other_model: str, other_provider: str | None = None,
    ):
        if other_provider and other_provider not in gateway.PROVIDERS:
            await interaction.response.send_message(
                "That provider is not in AshenAI's supported provider catalog.",
                ephemeral=True,
            )
            return
        if not await self.allowed_here(interaction):
            return
        await interaction.response.defer()
        uid = interaction.user.id
        try:
            blocked = await limits.check(uid)
            if blocked:
                raise chat.UserError(blocked)
            a = await chat.load_setup(uid)
            prov_b = (other_provider or a["provider"]).strip().lower()
            from core import ai_policy
            if not await ai_policy.model_allowed_for_user(uid, prov_b, other_model.strip()):
                raise chat.UserError(
                    f"{prov_b} / {other_model.strip()} is not authorized for this account. "
                    "Approve this exact model in /settings panel before comparing models."
                )
            key_b = (
                a["key"]
                if prov_b == a["provider"]
                else await chat.load_key(uid, prov_b)
            )
        except chat.UserError as e:
            await interaction.followup.send(
                icons.custom("warn", "⚠️") + f" {e}", ephemeral=True
            )
            return
        system_prompt, _has_lore = await chat.build_system(
            self.bot, uid, scope_for(interaction.channel_id), a
        )
        msgs = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": question},
        ]
        compare_output_cap, compare_reservation = await limits.reserve_personal_budget(
            uid, msgs, request_count=2
        )
        if compare_output_cap <= 0 or not compare_reservation:
            await interaction.followup.send(
                icons.custom("warn", "⚠️")
                + " Your remaining daily or monthly token budget cannot cover both comparison requests. "
                "Review /settings budget or try again after it resets.",
                ephemeral=True,
            )
            return

        async def run(provider, model, key):
            request_source = (
                a.get("request_source", "personal_byok")
                if provider == a["provider"]
                else ("personal_openrouter" if provider == "openrouter" else "personal_byok")
            )
            route_state = {"provider": provider, "model": model}
            route = {
                "provider": provider,
                "model": model,
                "keys": [key],
                "billing_mode": a.get("billing_mode", "free"),
                "request_source": request_source,
                "user_id": uid,
                "consent_user_id": uid,
                "max_tokens": compare_output_cap,
            }
            try:
                async with self.bot.sem:
                    text, usage = await gateway.complete_route(
                        self.bot.http_session, route, msgs, route_state
                    )
                usage = limits.complete_usage(usage, msgs, text)
                return (
                    text.strip() or "(empty reply)",
                    {
                        "provider": provider,
                        "model": route_state.get("model", model),
                        "usage": usage,
                        "status": "success",
                        "request_source": route_state.get("request_source", request_source),
                    },
                )
            except gateway.GatewayError as e:
                return (
                    icons.custom("x_circle", "❌") + f" {e.user_message}",
                    {
                        "provider": provider,
                        "model": route_state.get("model", model),
                        "usage": None,
                        "status": "failed",
                        "error_status": e.status,
                        "request_source": route_state.get("request_source", request_source),
                    },
                )

        (ta, usage_a), (tb, usage_b) = await asyncio.gather(
            run(a["provider"], a["model"], a["key"]),
            run(prov_b, other_model.strip(), key_b),
        )
        await chat.record_usage_batch(uid, [usage_a, usage_b], compare_reservation)
        embeds = [
            discord.Embed(
                title=f"{provider_branding.provider_label(a['provider'])} / {a['model']}"[
                    :250
                ],
                description=ta[:2800],
                color=EMBER,
            ),
            discord.Embed(
                title=f"{provider_branding.provider_label(prov_b)} / {other_model.strip()}"[
                    :250
                ],
                description=tb[:2800],
                color=0x495057,
            ),
        ]
        await interaction.followup.send(
            content=f"**Q:** {question[:300]}", embeds=embeds
        )

    @app_commands.command(name="usage", description="See your usage and daily limits")
    async def usage_cmd(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        uid = interaction.user.id
        n, t = await limits.today(uid)
        week = int(time.time()) - 7 * 86400
        rows = await db.fetchall(
            "SELECT provider, model, COUNT(*) AS n, SUM(input_tokens) AS i, SUM(output_tokens) AS o "
            "FROM usage WHERE user_id=? AND created_at>=? AND status='success' GROUP BY provider, model "
            "ORDER BY n DESC LIMIT 10",
            (uid, week),
        )
        rated = await db.fetchall(
            "SELECT provider, model, AVG(rating) AS avg, COUNT(*) AS n FROM ratings "
            "WHERE user_id=? GROUP BY provider, model ORDER BY avg DESC, n DESC LIMIT 5",
            (uid,),
        )

        model_lines = []
        for row in rows:
            tokens = (
                "n/a"
                if row["i"] is None and row["o"] is None
                else f"{(row['i'] or 0) + (row['o'] or 0):,}"
            )
            model_lines.append(
                f"- {_provider_model_label(str(row['provider']), str(row['model']))} — "
                f"{row['n']:,} request{'s' if row['n'] != 1 else ''} • {tokens} tokens"
            )
        models_7d_list = "\n".join(model_lines) or "No successful requests in the last 7 days."

        rating_lines = []
        for row in rated:
            face = (
                icons.custom("check", "👍")
                if row["avg"] > 0
                else icons.custom("x", "👎")
            )
            rating_lines.append(
                f"- {face} {_provider_model_label(str(row['provider']), str(row['model']))} — "
                f"{row['avg']:+.1f} from {row['n']} rating(s)"
            )
        ratings_list = "\n".join(rating_lines) or "No ratings yet."

        starter_line = ""
        if starter.enabled():
            st = await starter.status(uid)
            starter_line = (
                f"\n**Starter today:** {st['user_used']}/{st['user_limit']} used • "
                f"{st['user_left']} left (shared {st['global_used']}/{st['global_limit']})"
            )

        content = (
            "### 📊 Your AI Usage\n"
            f"**Today:** {n}/{config.DAILY_REQUEST_CAP} requests • "
            f"{t:,}/{config.DAILY_TOKEN_CAP:,} tokens"
            f"{starter_line}\n\n"
            "**Last 7 Days**\n"
            f"{models_7d_list}\n\n"
            "**Your Ratings (Private)**\n"
            f"{ratings_list}\n\n"
            "*Tokens appear only when reported by your provider.*"
        )
        view = discord.ui.LayoutView(timeout=300)
        view.add_item(discord.ui.Container(discord.ui.TextDisplay(content=content)))
        await interaction.followup.send(view=view, ephemeral=True)

    @app_commands.command(
        name="export",
        description="Get a Markdown file of your conversation in this channel",
    )
    async def export_cmd(self, interaction: discord.Interaction):
        uid = interaction.user.id
        scope = scope_for(interaction.channel_id)
        text = await history.export_markdown(uid, scope)
        if not text:
            await interaction.response.send_message(
                "Nothing to export yet in this channel. Start with `/chat`.",
                ephemeral=True,
            )
            return
        data = text.encode("utf-8")
        if len(data) > 7_500_000:  # stay well under Discord's upload cap
            text = text[:7_000_000] + "\n\n(truncated: too large for one file)"
            data = text.encode("utf-8")
        await interaction.response.send_message(
            icons.custom("doc", "📄") + " Your conversation, yours to keep:",
            file=discord.File(io.BytesIO(data), filename="ashenai-chat.md"),
            ephemeral=True,
        )

    # ----- server settings -----

    # ----- insights -----

    @app_commands.command(
        name="topmodels",
        description="Your top models by request count and success rate",
    )
    async def topmodels_cmd(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        uid = interaction.user.id
        rows = await db.fetchall(
            "SELECT provider, model, COUNT(*) AS n, "
            "SUM(CASE WHEN status='success' THEN 1 ELSE 0 END) AS s, "
            "COALESCE(SUM(CASE WHEN status='success' THEN input_tokens + output_tokens ELSE 0 END),0) AS t "
            "FROM usage WHERE user_id=? GROUP BY provider, model ORDER BY n DESC LIMIT 10",
            (uid,),
        )
        count = len(rows)
        model_lines = []
        for row in rows:
            success_pct = round(row["s"] / row["n"] * 100) if row["n"] else 0
            model_lines.append(
                f"- {_provider_model_label(str(row['provider']), str(row['model']))} — "
                f"{row['n']:,} request{'s' if row['n'] != 1 else ''} • {success_pct}% • "
                f"{(row['t'] or 0):,} tokens"
            )
        body = "\n".join(model_lines) if model_lines else "No successful requests yet. Use the /settings panel command to get started."
        content = f"### 🏆 Top {count} Models\n{body}"
        view = discord.ui.LayoutView(timeout=300)
        view.add_item(discord.ui.Container(discord.ui.TextDisplay(content=content)))
        await interaction.followup.send(view=view, ephemeral=True)

    @app_commands.command(
        name="insights",
        description="Your animated usage dashboard (counts only, never your messages)",
    )
    async def insights_cmd(self, interaction: discord.Interaction):
        uid = interaction.user.id
        summary = await insights.user_summary(uid)
        series = await insights.daily_counts(uid, 14)

        # Pillow rendering is CPU work: keep it off the Discord event loop.
        await interaction.response.defer(ephemeral=True, thinking=True)
        success = summary["success_rate"] if summary["success_rate"] is not None else 0
        gif_buffer = await asyncio.to_thread(
            insights_gif.render_insights_gif,
            series,
            summary["requests"],
            success,
            summary["streak"],
        )
        image_file = discord.File(gif_buffer, filename="insights.gif")

        most_used_model = summary["top_model"] or "n/a"
        busiest_hour = (
            "n/a"
            if summary["busiest_hour"] is None
            else f'{summary["busiest_hour"]:02d}:00 UTC'
        )
        if summary["models"]:
            top_models_list = "\n".join(
                f"- **{_provider_model_label(str(model['provider']), str(model['model']))}** "
                f"— {model['n']:,} request{'s' if model['n'] != 1 else ''}"
                for model in summary["models"][:5]
            )
        else:
            top_models_list = "No model activity yet."
        breakdown = (
            f"**Most used:** `{_normalize_model_id(most_used_model)}`\n"
            f"**Busiest hour:** `{busiest_hour}` • "
            f"**Reported tokens:** `{summary['tokens']:,}`\n\n"
            f"**Top Models**\n{top_models_list}"
        )
        total_requests = summary["requests"]
        failure_rate = summary["failed"] / total_requests if total_requests else 0.0
        if failure_rate > 0.20:
            breakdown += (
                "\n\nMore than 1 in 5 requests failed. Check your key and model "
                "name with `/settings panel` and `/settings model`."
            )

        gallery = discord.ui.MediaGallery(
            discord.MediaGalleryItem(
                media="attachment://insights.gif",
                description="Animated 14-day usage and activity dashboard",
            )
        )
        view = discord.ui.LayoutView(timeout=300)
        view.add_item(
            discord.ui.Container(
                gallery,
                discord.ui.TextDisplay(content=breakdown),
            )
        )
        await interaction.followup.send(
            view=view,
            file=image_file,
            ephemeral=True,
        )

    @app_commands.command(
        name="ownerstats", description="Owner only: bot health and growth (counts only)"
    )
    async def ownerstats_cmd(self, interaction: discord.Interaction):
        if not config.OWNER_ID or interaction.user.id != config.OWNER_ID:
            await interaction.response.send_message(
                "This command is for the bot owner.", ephemeral=True
            )
            return
        s = await insights.owner_summary(7)
        f = s["funnel"]
        p50 = "n/a" if s["p50_ms"] is None else f"{s['p50_ms'] / 1000:.1f}s"
        p95 = "n/a" if s["p95_ms"] is None else f"{s['p95_ms'] / 1000:.1f}s"
        err = "n/a" if s["error_rate"] is None else f"{s['error_rate']}%"
        mem = insights.memory_mb()
        lines = [
            "**Last 7 days**",
            f"Active users: {s['active_users']}  |  Requests: {s['requests']}  |  Error rate: {err}",
            f"Speed (successful replies): median {p50}, slowest 5% {p95}",
            "Funnel: started setup "
            + str(f["setup_started"])
            + " "
            + icons.custom("arrow_right", "→")
            + " finished "
            + str(f["setup_completed"])
            + " "
            + icons.custom("arrow_right", "→")
            + " chatted "
            + str(f["chatted"])
            + " "
            + icons.custom("arrow_right", "→")
            + " came back on another day "
            + str(f["returned"]),
            f"Memory in use by the bot: {mem if mem is not None else 'n/a'} MB",
        ]
        if starter.enabled():
            st = await starter.owner_stats()
            lines.append(
                f"Starter today: {st['requests']} requests, {st['failures']} failed, "
                f"{st['people']} people; limit hits {st['user_hits']} person / "
                f"{st['global_hits']} shared; converted {st['converted']}"
            )
        lines.append("")
        for p in s["by_provider"][:6]:
            lines.append(f"-# {p['provider']}: {p['n']} requests, {p['failed']} failed")
        await interaction.response.send_message("\n".join(lines), ephemeral=True)

    # ----- global provider controls (owner only) -----

    @app_commands.command(
        name="global_status",
        description="View bot and global OpenRouter status (owner only)",
    )
    async def global_status_cmd(self, interaction: discord.Interaction):
        if config.OWNER_ID is None or interaction.user.id != config.OWNER_ID:
            await interaction.response.send_message(
                "This command is for the bot owner.", ephemeral=True
            )
            return
        await self._send_status(interaction)

    @app_commands.command(
        name="set_global_request_limit",
        description="Set global daily request limit (owner only)",
    )
    @app_commands.describe(limit="New daily shared-route request cap (1–10,000,000)")
    async def set_global_request_limit_cmd(
        self, interaction: discord.Interaction, limit: int
    ):
        if config.OWNER_ID is None or interaction.user.id != config.OWNER_ID:
            await interaction.response.send_message(
                "This command is for the bot owner.", ephemeral=True
            )
            return
        try:
            value = await global_route.set_limit("requests", limit)
        except ValueError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
        await interaction.response.send_message(
            f"Shared Discord free-route request cap set to **{value:,} requests per UTC day**. "
            "The change is active immediately and persists across restarts.",
            ephemeral=True,
        )

    @app_commands.command(
        name="set_global_token_limit",
        description="Set global daily token budget (owner only)",
    )
    @app_commands.describe(limit="New daily shared-route token cap (1–10,000,000)")
    async def set_global_token_limit_cmd(
        self, interaction: discord.Interaction, limit: int
    ):
        if config.OWNER_ID is None or interaction.user.id != config.OWNER_ID:
            await interaction.response.send_message(
                "This command is for the bot owner.", ephemeral=True
            )
            return
        try:
            value = await global_route.set_limit("tokens", limit)
        except ValueError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
        await interaction.response.send_message(
            f"Shared Discord free-route token budget set to **{value:,} tokens per UTC day**. "
            "The change is active immediately and persists across restarts.",
            ephemeral=True,
        )

    @app_commands.command(
        name="toggle_free_mode",
        description="Legacy compatibility: confirm the global route remains free-only",
    )
    @app_commands.describe(enabled="This value is ignored; the shared Discord route is permanently free-only")
    async def toggle_free_mode_cmd(
        self, interaction: discord.Interaction, enabled: bool
    ):
        if config.OWNER_ID is None or interaction.user.id != config.OWNER_ID:
            await interaction.response.send_message(
                "This command is for the bot owner.", ephemeral=True
            )
            return
        await interaction.response.send_message(
            "The operator-owned Discord route is permanently **free-only**. "
            "This setting cannot be disabled, and the requested change was not applied. "
            "Users who want paid models must explicitly consent to each model and use their own provider key.",
            ephemeral=True,
        )

    @commands.Cog.listener()
    async def on_guild_remove(self, guild: discord.Guild):
        await db.execute("DELETE FROM guild_settings WHERE guild_id=?", (guild.id,))

    # ----- health & feedback (A8) -----

    @app_commands.command(
        name="status", description="Bot, gateway, and owner-global status"
    )
    async def status_cmd(self, interaction: discord.Interaction):
        await self._send_status(interaction)

    async def _send_status(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        started = getattr(interaction.client, "started_at", time.time())
        secs = max(0, int(time.time() - started))
        days, rem = divmod(secs, 86400)
        hours, rem = divmod(rem, 3600)
        mins = rem // 60
        uptime = f"{days}d {hours}h {mins}m" if days else f"{hours}h {mins}m"

        today = await db.fetchone(
            "SELECT COUNT(*) AS n, SUM(CASE WHEN status='failed' THEN 1 ELSE 0 END) AS f "
            "FROM usage WHERE created_at>=?",
            (limits.day_start(),),
        )
        try:
            top_failure = await db.fetchone(
                "SELECT error_status, provider, COUNT(*) AS n FROM usage "
                "WHERE status='failed' AND created_at>=? "
                "GROUP BY error_status, provider ORDER BY n DESC LIMIT 1",
                (limits.day_start(),),
            )
        except Exception:  # noqa: BLE001 - hint is best-effort on old DBs
            top_failure = None

        try:
            my_provider, my_model = await gateway.resolve_provider(interaction.user.id)
        except Exception:  # noqa: BLE001 - status must still answer
            my_provider, my_model = None, None

        busy = len(getattr(interaction.client, "busy", ()))
        gateway_health = gateway.health_snapshot()
        tracked = int(gateway_health.get("tracked_credentials", 0))
        providers_health = gateway_health.get("providers", {})
        cooling = sum(
            int(item.get("cooling_keys", 0))
            for item in providers_health.values()
        )
        failed = int(today["f"] or 0)
        provider_label = (
            provider_branding.provider_label(my_provider)
            if my_provider else "Not configured"
        )
        provider_emoji = _provider_emoji(my_provider) if my_provider else None
        provider_mark = f"{provider_emoji} " if provider_emoji else ""

        content = (
            "### 📡 AshenAI • System & Gateway Status\n"
            f"**Uptime:** {uptime} • **Replies in flight:** {busy}\n"
            f"**Requests today:** {int(today['n'] or 0)} ({failed} failed)\n"
            f"**Gateway:** AshenAI Nexus ready · {tracked} credentials tracked · {cooling} cooling\n"
            f"**Your provider:** {provider_mark}`{provider_label}` • "
            f"`{_normalize_model_id(str(my_model or '—'))}`"
        )
        if failed:
            top_status = top_failure["error_status"] if top_failure else None
            top_provider = top_failure["provider"] if top_failure else None
            hint = _failure_hint(top_status, top_provider)
            detail = (
                f" Top failure: HTTP {top_status} on "
                f"{provider_branding.provider_label(top_provider) if top_provider else 'unknown'}."
                if top_status else ""
            )
            content += f"\n\n**Hint:**{detail} {hint}"

        # The public /status card is user-scoped. Global Discord routing limits
        # and configuration are visible only to the configured bot owner.
        if config.OWNER_ID is not None and interaction.user.id == config.OWNER_ID:
            global_provider = str(config.OPENROUTER_DEFAULT_PROVIDER or "openrouter")
            global_model = _normalize_model_id(
                str(config.OPENROUTER_DEFAULT_MODEL or "openrouter/free")
            )
            if global_model.lower().startswith("openrouter/openrouter/") or global_model.lower() == "openrouter/openrouter":
                global_model = "openrouter/free"
            try:
                route_usage = await global_route.usage_snapshot()
            except Exception:  # noqa: BLE001 - status must remain available during DB recovery
                log.warning("global route usage snapshot unavailable", exc_info=True)
                route_usage = {
                    "requests": None,
                    "tokens": None,
                    "reported_tokens": None,
                    "estimated_tokens": None,
                    "reserved_tokens": None,
                    "request_limit": config.OPENROUTER_GLOBAL_REQUEST_CAP,
                    "token_limit": config.OPENROUTER_GLOBAL_TOKEN_CAP,
                    "concurrent_limit": max(1, config.OPENROUTER_GLOBAL_CONCURRENT),
                }
            requests_used = "unavailable" if route_usage["requests"] is None else f"{route_usage['requests']:,}"
            tokens_used = "unavailable" if route_usage["tokens"] is None else f"{route_usage['tokens']:,}"
            reported_tokens = "unavailable" if route_usage["reported_tokens"] is None else f"{route_usage['reported_tokens']:,}"
            estimated_tokens = "unavailable" if route_usage["estimated_tokens"] is None else f"{route_usage['estimated_tokens']:,}"
            reserved_tokens = "unavailable" if route_usage["reserved_tokens"] is None else f"{route_usage['reserved_tokens']:,}"
            content += (
                "\n\n**Owner-only: Global Discord Free Route**\n"
                f"• **Provider:** `{provider_branding.provider_label(global_provider)}` "
                f"(`{global_model}`)\n"
                "• **Free-only mode:** `permanently enabled`\n"
                f"• **Requests today:** `{requests_used}/{route_usage['request_limit']:,}`\n"
                f"• **Token budget used/reserved:** `{tokens_used}/{route_usage['token_limit']:,}`\n"
                f"• **Provider-reported tokens:** `{reported_tokens}` • **Estimated/charged:** `{estimated_tokens}` • **Outstanding reservations:** `{reserved_tokens}`\n"
                f"• **Concurrency:** `{route_usage['concurrent_limit']}`\n"
                f"• **Daily caps:** `{route_usage['request_limit']:,}` requests • "
                f"`{route_usage['token_limit']:,}` tokens • "
                f"`{route_usage['concurrent_limit']}` concurrent\n"
                "-# Requests reserve an estimated input budget and cap output to the remaining allowance; final provider usage settles the reservation. "
                "This shared route is Discord-only; dashboard inference uses each user's own keys."
            )

        view = discord.ui.LayoutView(timeout=300)
        view.add_item(discord.ui.Container(discord.ui.TextDisplay(content=content)))
        await interaction.followup.send(view=view, ephemeral=True)

    @app_commands.command(
        name="feedback", description="Send a suggestion or bug report to the bot owner"
    )
    async def feedback_cmd(self, interaction: discord.Interaction):
        await interaction.response.send_modal(FeedbackModal())

    @app_commands.command(name="help", description="Browse AshenAI commands and features")
    async def help_cmd(self, interaction: discord.Interaction):
        """Show the interactive Components V2 command center."""
        await interaction.response.send_message(
            view=HelpLayoutView(interaction.user.id, bot=self.bot), ephemeral=True
        )

    # ----- starter allowance (disabled by default) -----

    @settings.command(
        name="starter", description="Check whether the optional shared starter service is available"
    )
    async def starter_cmd(self, interaction: discord.Interaction):
        s = await starter.status(interaction.user.id)
        embed = discord.Embed(title="Optional starter service", color=EMBER)
        if not s["enabled"]:
            embed.description = (
                "The optional starter service is currently **off**. Connect any provider with `/settings panel`; "
                "the operator-managed OpenRouter free-only Discord fallback may be available "
                "when configured and within its limits."
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        embed.description = (
            f"**{s['user_left']} of {s['user_limit']}** starter messages left today.\n"
            f"Shared capacity: **{s['global_left']}/{s['global_limit']}** left.\n"
            "Resets at 00:00 UTC. Starter messages go to services chosen by the bot owner "
            + icons.custom("bullet", "—")
            + " do not share private information."
        )
        if s["consent"]:
            await interaction.response.send_message(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message(
                embed=embed, ephemeral=True, view=StarterView(self.bot)
            )

    @settings.command(
        name="mode", description="View starter availability and provider setup options"
    )
    async def mode_cmd(self, interaction: discord.Interaction):
        status = await starter.status(interaction.user.id)
        if not status["enabled"]:
            starter_state = "off — the backend is not configured and enabled"
        elif status["consent"]:
            starter_state = "available — consent is saved"
        else:
            starter_state = "available — consent is not yet saved"
        embed = discord.Embed(
            title="AshenAI chat setup",
            color=EMBER,
            description=(
                f"Optional starter backend: **{starter_state}**.\n"
                "Your configured personal provider takes priority. If no personal route is configured, "
                "eligible Discord requests may use the operator-managed OpenRouter free-only fallback "
                "when available and within its caps. The starter backend is separate and only used "
                "when enabled and accepted.\n\n"
                "Use /settings panel to connect providers. Billing labels and exact consent are per model; `/settings consent` reviews or revokes approvals."
            ),
        )
        await interaction.response.send_message(
            embed=embed, ephemeral=True, view=StarterView(self.bot)
        )

    # ----- context menus -----

    async def _ctx_run(
        self,
        interaction: discord.Interaction,
        message: discord.Message,
        instruction: str,
    ):
        text = (message.content or "").strip()
        if not text:
            await interaction.response.send_message(
                "That message has no text I can read.", ephemeral=True
            )
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        prompt = f"{instruction}\n\n---\n{text[: config.MAX_INPUT_CHARS]}"
        await chat.answer(
            self.bot,
            interaction.user.id,
            "",
            chat.followup_sender(interaction, ephemeral=True),
            user_text=prompt,
            one_shot=True,
        )

    async def summarize_ctx(
        self, interaction: discord.Interaction, message: discord.Message
    ):
        await self._ctx_run(
            interaction,
            message,
            "Summarize the following message in a few short bullet points.",
        )

    async def translate_ctx(
        self, interaction: discord.Interaction, message: discord.Message
    ):
        await self._ctx_run(
            interaction,
            message,
            "Translate the following message into English. Reply with only the translation.",
        )

    # ----- @mention / reply / DM chat -----

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not self.bot.user:
            return
        if (
            message.guild
            and keyguard.looks_like_secret(message.content)
            and await chat.keyguard_enabled(message.guild.id)
        ):
            deleted = False
            try:
                await message.delete()
                deleted = True
            except discord.HTTPException:
                pass
            removed = " and I removed it" if deleted else ""
            try:
                await message.channel.send(
                    icons.custom("lock", "🔒")
                    + f" {message.author.mention}, that looked like a secret key{removed}. If it was real, "
                    "**delete it at your provider now** and make a new one. Use `/settings panel` to give me a key privately.",
                    allowed_mentions=discord.AllowedMentions(users=[message.author]),
                )
            except discord.HTTPException:
                pass
            return
        is_dm = isinstance(message.channel, discord.DMChannel)
        mentioned = self.bot.user in message.mentions
        replied = False
        ref = message.reference.resolved if message.reference else None
        if isinstance(ref, discord.Message) and ref.author.id == self.bot.user.id:
            replied = True
        if not (is_dm or mentioned or replied):
            return
        if message.guild:
            ch = message.channel
            cid = ch.parent_id if isinstance(ch, discord.Thread) else ch.id
            if not await chat.channel_allowed(message.guild.id, cid):
                return
        text = message.content
        for tag in (f"<@{self.bot.user.id}>", f"<@!{self.bot.user.id}>"):
            text = text.replace(tag, "")
        text = text.strip()
        if not text:
            return
        if len(text) > config.MAX_INPUT_CHARS:
            await message.reply(
                f"That's too long (max {config.MAX_INPUT_CHARS} characters).",
                mention_author=False,
            )
            return
        await chat.answer(
            self.bot,
            message.author.id,
            scope_for(message.channel.id),
            chat.reply_sender(message),
            user_text=text,
        )


    # ---------------- nested profile and preference controls ----------------

    @settings.command(name="personalize", description="Open your private profile and preferences center")
    async def personalize_cmd(self, interaction: discord.Interaction):
        from bot.profile_center import PersonalizationCenterView, personalization_embed

        await interaction.response.send_message(
            embed=personalization_embed(),
            view=PersonalizationCenterView(),
            ephemeral=True,
        )

    @settings.command(name="style", description="Set your preferred reply length")
    @app_commands.choices(length=STYLE_CHOICES)
    @app_commands.describe(length="Short, normal, or detailed replies")
    async def style_cmd(
        self, interaction: discord.Interaction, length: app_commands.Choice[str]
    ):
        value = length.value
        if value not in {"short", "normal", "detailed"}:
            await interaction.response.send_message(
                "Choose short, normal, or detailed.",
                ephemeral=True,
            )
            return
        await db.execute(
            "INSERT INTO users(user_id, reply_length, created_at) VALUES(?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET reply_length=excluded.reply_length",
            (interaction.user.id, value, int(time.time())),
        )
        await interaction.response.send_message(
            f"Reply style saved as **{value}** and will apply to future chats.",
            ephemeral=True,
        )

    @settings.command(name="language", description="Set your preferred reply language")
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
            (interaction.user.id, value, int(time.time())),
        )
        await interaction.response.send_message(
            f"Reply language saved as **{value}** and will apply to future chats.",
            ephemeral=True,
        )

    @profile.command(name="list", description="List your saved profiles")
    async def profile_list(self, interaction: discord.Interaction):
        rows = await db.fetchall(
            "SELECT name, provider, model, personality, created_at "
            "FROM profiles WHERE user_id=? ORDER BY name COLLATE NOCASE",
            (interaction.user.id,),
        )
        if not rows:
            await interaction.response.send_message(
                "You have no saved profiles. Create one with /settings profile create.",
                ephemeral=True,
            )
            return
        bullet = icons.custom("bullet", "•")
        lines = ["**Your profiles:**"]
        for row in rows:
            created = time.strftime("%Y-%m-%d", time.gmtime(row["created_at"]))
            lines.append(
                f"{bullet} **{row['name']}** — {row['provider']}/{row['model']} "
                f"({row['personality']}) · saved {created}"
            )
        await interaction.response.send_message("\n".join(lines), ephemeral=True)

    @profile.command(name="use", description="Switch to one of your saved profiles")
    @app_commands.describe(name="The profile to activate")
    async def profile_use(self, interaction: discord.Interaction, name: str):
        uid = interaction.user.id
        row = await db.fetchone(
            "SELECT provider, model, personality, custom_prompt FROM profiles "
            "WHERE user_id=? AND name=?",
            (uid, name.strip()),
        )
        if not row:
            await interaction.response.send_message(
                f"No profile named {name}. Use /settings profile list to see your profiles.",
                ephemeral=True,
            )
            return
        await db.execute(
            "INSERT INTO users(user_id, provider, model, personality, custom_prompt, created_at) "
            "VALUES(?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET "
            "provider=excluded.provider, model=excluded.model, "
            "personality=excluded.personality, custom_prompt=excluded.custom_prompt",
            (
                uid,
                row["provider"],
                row["model"],
                row["personality"],
                row["custom_prompt"],
                int(time.time()),
            ),
        )
        await interaction.response.send_message(
            f"Switched to {name} ({row['provider']}/{row['model']}).",
            ephemeral=True,
        )

    @profile.command(name="create", description="Save a provider, model, and personality")
    @app_commands.describe(
        name="Profile name",
        provider="Provider name",
        model="Model name",
        personality="Personality preset",
        custom_prompt="Optional custom prompt",
    )
    async def profile_create(
        self,
        interaction: discord.Interaction,
        name: app_commands.Range[str, 1, 40],
        provider: app_commands.Range[str, 1, 40],
        model: app_commands.Range[str, 1, 100],
        personality: str = "friendly",
        custom_prompt: app_commands.Range[str, 1, 1000] | None = None,
    ):
        await db.execute(
            "INSERT OR REPLACE INTO profiles(user_id, name, provider, model, "
            "personality, custom_prompt, created_at) VALUES(?,?,?,?,?,?,?)",
            (
                interaction.user.id,
                name.strip(),
                provider.strip().lower(),
                model.strip(),
                personality.strip(),
                custom_prompt.strip() if custom_prompt else None,
                int(time.time()),
            ),
        )
        await interaction.response.send_message(
            f"Profile {name.strip()} created. Use /settings profile use to activate it.",
            ephemeral=True,
        )

    @personality_group.command(name="build", description="Build a custom AI personality")
    async def build_personality_cmd(self, interaction: discord.Interaction):
        from bot.personality_cog import PersonalityBuilderModal

        await interaction.response.send_modal(PersonalityBuilderModal())

    @personality_group.command(name="list", description="List your saved personalities")
    async def list_personalities_cmd(self, interaction: discord.Interaction):
        rows = await db.fetchall(
            "SELECT name, created_at FROM user_personalities WHERE user_id=?",
            (interaction.user.id,),
        )
        if not rows:
            await interaction.response.send_message(
                "You have no saved personalities.",
                ephemeral=True,
            )
            return
        lines = ["**Your personalities:**"]
        bullet = icons.custom("bullet", "•")
        for row in rows:
            lines.append(f"{bullet} **{row['name']}** (saved <t:{row['created_at']}:R>)")
        await interaction.response.send_message("\n".join(lines), ephemeral=True)


class HelpLayoutView(discord.ui.LayoutView):
    """Interactive Components V2 command center."""
    WEBSITE_URL = "https://ashenai.freesrv.com"
    COMMANDS_URL = "https://ashenai.freesrv.com/commands.html"
    SUPPORT_URL = "https://discord.gg/q98Cx96pA"
    # Existing /help hero artwork is a PNG, not an animated GIF.
    BANNER_URL = "https://ashenai.freesrv.com/brand/ashenai-social-preview-1200x630.png"
    CATEGORIES = {
        "ai": ("AI & Conversation", "chat", "Chat, questions, model comparisons, and battles.",
            "`/chat` remembered channel chat\n`/ask` one-shot question and private controls (reset or compare models)\n`/arena` anonymous model face-off\nMention AshenAI or message it directly in DMs."),
        "media": ("Media & Creativity", "image", "Image generation, Great Sage voice, and creative tools.",
            "`/imagine` generate an image\n`/speak` Great Sage voice\n`/settings voice` change speaking speed\nShared image and voice keys allow 10 generations per user, per service, per UTC day; personal keys use the provider account quota. Configure or manage connections in `/settings panel`. Video generation is not offered.\n`/toolbox`, `/explain-error`, `/review`, `/regex`, and `/sql` developer tools."),
        "settings": ("Settings & Profiles", "gear", "Providers, per-model billing labels and consent, identity, voice, models, and budgets.",
            "`/settings panel` configure and manage AI, image, and voice connections\n`/settings identity` choose Great Sage or create a named custom AI identity\n`/settings voice` adjust your personal Great Sage speaking speed\n`/settings keys` manage up to five keys per provider\n`/settings provider` switch provider  |  `/settings model` choose model\nBilling labels and consent are handled per model and media provider; use `/settings consent` to review approvals\n`/settings personalize` private profile and preferences center\n`/settings personality set`, `/settings personality build`, `/settings personality list`\n`/settings style` reply length  |  `/settings language` reply language\n`/settings budget` monthly token budget  |  `/settings retention` history retention\n`/settings profile create`, `/settings profile list`, `/settings profile use` saved presets\n`/settings starter` and `/settings mode` show optional starter availability and setup options."),
        "games": ("Games & Challenges", "star", "Quizzes, trivia, arena battles, and prefix games.",
            "`/quiz` timed quizzes (the former `/trivia` shortcut is consolidated here)\n`/arena` model battle  |  `/leaderboard` server scores\nPrefix games: `ash mine`, `ash battle`, `ash lottery`, `ash hunt`, `ash slots`."),
        "actions": ("Ash Actions", "heart", "78 animated reactions, including hug, dance, and wave.",
            "Use `ash hug @member`, `ash dance`, or `ash wave`.\n78 reaction actions with animated GIFs, including hugs, pats, cuddles, dances, greetings, expressions, and playful reactions.\nRun `ash help` for the full action directory."),
        "moderation": ("Server & Moderation", "shield", "Warnings, timeouts, bans, message cleanup, slowmode and case history.",
            "`/server panel` private server settings center and guided setup\n`/server allowhere` and `/server allowanywhere` channel restrictions\n`/server autothread` create chat threads automatically\n`/server keyguard` detect and remove pasted API keys\n`/server lore set/clear`, `/server channelpersona set/clear`, `/server qotd set/off`\n`/mod panel` private moderation command center\n`/mod warn` record a member warning\n`/mod timeout` and `/mod untimeout` manage timeouts\n`/mod kick`, `/mod ban`, and `/mod unban` manage membership\n`/mod purge` remove recent messages  |  `/mod slowmode` adjust channel slowmode\n`/mod history` member cases  |  `/mod logs` recent server cases"),
        "privacy": ("Memory & Privacy", "bookmark", "Notes, reminders, chat resets, and data controls.",
            "`/memory` save and review personal notes and reminders\n`/ask` controls → reset this channel's AI conversation\n`/privacy` data controls  |  `/export` export chat\n`/settings revoke` remove a saved provider key  |  `/deletedata` delete your data."),
        "insights": ("Status & Insights", "chart", "Bot status, provider health, usage, and top models.",
            "`/about` AshenAI information and credits\n`/status` bot and provider status  |  `/usage` usage and limits\n`/insights` usage insights  |  `/topmodels` your top models."),
        "support": ("Support & Feedback", "help", "Bug reports, suggestions, and community support.",
            "`/feedback` send a suggestion or bug report\nUse the Support button below to visit the AshenAI support server."),
    }
    def __init__(self, owner_id: int, page: str = "overview", *, bot=None):
        super().__init__(timeout=300)
        self.owner_id = int(owner_id)
        self.bot = bot
        self.registry = build_command_registry(bot) if bot is not None else None
        self.page = page if page in self.CATEGORIES or page == "overview" else "overview"
        self._build()

    def _category_body(self, category: str, fallback: str) -> str:
        if self.registry is None:
            return fallback
        entries = [item for item in self.registry["commands"] if item["category"] == category]
        if not entries:
            return "No commands are currently registered in this category."
        lines = []
        for item in entries[:24]:
            label = "/" + item["name"] if item["kind"] == "application" else "ash " + item["name"].removeprefix("ash ")
            description = item["description"]
            if item["owner_only"]:
                description += " · Bot owner only"
            elif item["guild_only"]:
                description += " · Server only"
            lines.append(label + " — " + description)
        if len(entries) > 24:
            lines.append("…and " + str(len(entries) - 24) + " more. See the Commands page for the full list.")
        return "\n".join(lines)[:3600]

    def _build(self):
        self.clear_items()
        if self.page == "overview":
            lines = [
                f"### {icons.custom('logo_flame', '')} AshenAI, Help",
                "Hi! I'm **AshenAI**, your AI companion, creative studio, games, and server toolkit.",
                "Quick start: `/settings panel` to get connected, `/chat` to start talking, or `/help` to browse.", "",
                f"{icons.custom('chat', '')} **AI & Conversation**, Chat, ask questions, compare models, and run model battles.",
                f"{icons.custom('image', '')} **Media & Creativity**, the Media & Creativity category for images, Great Sage voice, setup, and usage limits.",
                f"{icons.custom('gear', '')} **Settings & Profiles**, `/settings panel` for providers and keys, `/settings personalize` for profiles and reply preferences.",
                f"{icons.custom('star', '')} **Games & Challenges**, Quizzes, trivia, arena battles, and prefix minigames.",
                f"{icons.custom('heart', '')} **Ash Actions**, 78 animated reaction GIFs (`ash hug`, `ash dance`, `ash wave`).",
                f"{icons.custom('shield', '')} **Server & Moderation**, Guided server setup, channel locks, auto-threads, and keyguard.",
                f"{icons.custom('bookmark', '')} **Memory & Privacy**, Personal notes, reminders, chat resets, and data exports.",
                f"{icons.custom('chart', '')} **Status & Insights**, Bot info, provider health, token usage, and top models.",
                f"{icons.custom('help', '')} **Support & Feedback**, Send bug reports, suggestions, and access the support server.",
                "", "Select a category below to view commands.",
            ]
            text = "\n".join(lines)
            gallery = discord.ui.MediaGallery(discord.MediaGalleryItem(
                media=discord.UnfurledMediaItem(url=self.BANNER_URL),
                description="AshenAI official hero artwork"))
        else:
            label, asset, _, fallback = self.CATEGORIES[self.page]
            body = self._category_body(self.page, fallback)
            text = f"### {icons.custom(asset, '')} {label}\n{body}"
            gallery = None

        options = [discord.SelectOption(
            label="Overview", value="overview",
            description="All AshenAI features at a glance.",
            emoji=icons.emoji("logo_flame"), default=self.page == "overview")]
        for key, (label, asset, description, _) in self.CATEGORIES.items():
            options.append(discord.SelectOption(
                label=label, value=key, description=description[:100],
                emoji=icons.emoji(asset), default=self.page == key))
        select = discord.ui.Select(placeholder="Choose a category...",
                                   min_values=1, max_values=1, options=options)
        select.callback = self.on_category
        parts = [discord.ui.TextDisplay(content=text)]
        if gallery is not None:
            parts.append(gallery)
        parts.append(discord.ui.ActionRow(select))
        self.add_item(discord.ui.Container(*parts))
        self.add_item(discord.ui.ActionRow(
            discord.ui.Button(label="Website", style=discord.ButtonStyle.link, url=self.WEBSITE_URL),
            discord.ui.Button(label="Commands", style=discord.ButtonStyle.link, url=self.COMMANDS_URL),
            discord.ui.Button(label="Support", style=discord.ButtonStyle.link, url=self.SUPPORT_URL)))

    async def on_category(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "This help menu belongs to another user. Run /help to open your own.",
                ephemeral=True)
            return
        await interaction.response.edit_message(
            view=HelpLayoutView(self.owner_id, interaction.data["values"][0], bot=self.bot))

    async def on_error(self, interaction: discord.Interaction, error: Exception, item):
        log.exception("help layout failed error=%s", type(error).__name__)
        try:
            if interaction.response.is_done():
                await interaction.followup.send("The help menu encountered an error. Run /help again.", ephemeral=True)
            else:
                await interaction.response.send_message("The help menu encountered an error. Run /help again.", ephemeral=True)
        except discord.HTTPException:
            log.exception("help layout error reply failed")




class CatchupView(discord.ui.View):
    """View for /catchup estimate confirmation."""

    def __init__(self, channel_id: int, count: int, estimated_chars: int):
        """__init__ command."""
        super().__init__(timeout=60)
        self.channel_id = channel_id
        self.count = count
        self.estimated_chars = estimated_chars
        self.confirmed = False

    @discord.ui.button(label="Confirm", style=discord.ButtonStyle.primary)
    async def confirm(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        self.confirmed = True
        # Read the actual messages
        messages = []
        async for msg in interaction.channel.history(limit=self.count):
            if msg.author.bot:
                continue
            # Format as "name: text"
            name = msg.author.display_name
            text = (msg.content or "").strip().replace("\n", " ")
            if text:
                messages.append(f"{name}: {text[:500]}")
        # Budget check
        total_chars = sum(
            len(m.split(": ", 1)[1] if ": " in m else m)
            for m in messages
            if ": " in m or m
        )
        # Build summary
        summary_lines = messages[:20]  # show first 20
        summary = "\n".join(summary_lines)
        if len(messages) > 20:
            summary += f"\n... and {len(messages) - 20} more messages."
        # Send summary
        try:
            await interaction.response.edit_message(
                content=(
                    icons.custom("doc", "📜")
                    + f" **Catch-up summary** (of {total_chars} chars)\n\n"
                    f"{summary}\n\n"
                    f"_Summarized from {self.count} messages (excluding bots)._"
                ),
                view=None,
            )
        except discord.HTTPException:
            # If edit failed (e.g., already deleted), try followup
            try:
                await interaction.followup.send(
                    icons.custom("doc", "📜")
                    + f" **Catch-up summary** (of {total_chars} chars)\n\n{summary}",
                    ephemeral=True,
                )
            except discord.HTTPException:
                pass
        self.stop()

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(
            content=icons.custom("x_circle", "❌") + " Catch-up summary cancelled.",
            view=None,
        )
        self.stop()


# --- Model Selector View ---




class ModelSelectorView(discord.ui.View):
    """Interactive model selector with provider branding emojis."""

    def __init__(self, catalog, current_model, user_id):
        super().__init__(timeout=300)
        self.catalog = catalog
        self.current_model = current_model
        self.user_id = user_id
        self.page = 0
        self.per_page = 10
        self.options = self._build_options()

    def _provider_emoji(self, provider):
        return _provider_emoji(provider.lower())

    def _model_desc(self, provider, m_id):
        descs = {
            "openrouter/auto": "Automatic selection",
            "openai/gpt-4o-mini": "GPT-4o Mini (OpenAI)",
            "openai/gpt-4o": "GPT-4o (OpenAI)",
            "openai/gpt-4.1": "GPT-4.1 (OpenAI)",
            "anthropic/claude-sonnet-4.5": "Claude Sonnet 4.5 (Anthropic)",
            "meta-llama/llama-3.3-70b-instruct": "Llama 3.3 70B (Meta)",
            "deepseek/deepseek-chat": "DeepSeek Chat",
        }
        return descs.get(f"{provider} {m_id}", f"{provider} model")[:40]

    def _all_models(self):
        all_models = []
        for provider, models in self.catalog.items():
            for m_id in models:
                all_models.append((provider, m_id))
        # Provider is a tie-breaker so ordering remains deterministic.
        return sorted(set(all_models), key=lambda x: (x[1].casefold(), x[0].casefold()))

    def _build_options(self):
        all_models = self._all_models()
        start = self.page * self.per_page
        page_models = all_models[start : start + self.per_page]
        options = []
        for provider, m_id in page_models:
            label = f"{provider} {m_id}"
            value = m_id
            options.append(
                discord.SelectOption(
                    label=label[:90],
                    value=value,
                    emoji=self._provider_emoji(provider),
                    description=self._model_desc(provider, m_id)[:50],
                    default=m_id == self.current_model,
                )
            )
        return options

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "This model selector belongs to another user.", ephemeral=True
            )
            return False
        return True

    async def on_select(self, interaction):
        selected_value = self.children[0].values[0]
        from core import db

        await db.execute(
            "INSERT INTO users(user_id, model, created_at) VALUES(?,?,?)"
            "ON CONFLICT(user_id) DO UPDATE SET model=excluded.model",
            (self.user_id, selected_value, int(time.time())),
        )
        self.current_model = selected_value
        self.options = self._build_options()
        self.children[0].options = self.options
        embed = discord.Embed(
            title=icons.custom("check_circle", "✅") + " Model Selected",
            description=f"Your model is now set to **{selected_value}**",
            color=EMBER,
        )
        await interaction.response.edit_message(embed=embed, view=self)

    async def on_previous(self, interaction):
        if self.page > 0:
            self.page -= 1
            self.options = self._build_options()
            self.children[0].options = self.options
        embed = discord.Embed(
            title=icons.custom("doc", "📚") + " Model Catalog",
            description=f"Page {self.page + 1} - Browse models",
            color=EMBER,
        )
        self.children[
            0
        ].placeholder = f"Select model (page {self.page + 1})"  # , view=self
        await interaction.response.edit_message(embed=embed, view=self)

    async def on_next(self, interaction):
        total_models = len(self._all_models())
        max_pages = max(1, (total_models + self.per_page - 1) // self.per_page)
        if self.page < max_pages - 1:
            self.page += 1
            self.options = self._build_options()
            self.children[0].options = self.options
        embed = discord.Embed(
            title=icons.custom("doc", "📚") + " Model Catalog",
            description=f"Page {self.page + 1} - Browse models",
            color=EMBER,
        )
        self.children[
            0
        ].placeholder = f"Select model (page {self.page + 1})"  # , view=self
        await interaction.response.edit_message(embed=embed, view=self)

    async def on_refresh(self, interaction):
        from core import gateway

        await interaction.response.defer()
        refreshed = await gateway.fetch_model_catalog(interaction.client.http_session)
        if refreshed:
            self.catalog = refreshed
            description = "Live catalog refreshed."
        else:
            description = "Live catalog unavailable; the current list was kept."
        self.options = self._build_options()
        self.children[0].options = self.options
        embed = discord.Embed(
            title=icons.custom("doc", "📚") + " Model Catalog",
            description=description,
            color=EMBER,
        )
        self.children[0].placeholder = f"Select model (page {self.page + 1})"
        await interaction.edit_original_response(embed=embed, view=self)

    @discord.ui.button(
        label="Prev",
        emoji=icons.emoji("arrow_left", "◀"),
        style=discord.ButtonStyle.secondary,
    )
    async def previous_button(self, interaction, button):
        await self.on_previous(interaction)

    @discord.ui.button(
        label="Next",
        emoji=icons.emoji("arrow_right", "▶"),
        style=discord.ButtonStyle.secondary,
    )
    async def next_button(self, interaction, button):
        await self.on_next(interaction)

    @discord.ui.button(
        label="Refresh",
        emoji=icons.emoji("refresh", "🔄"),
        style=discord.ButtonStyle.success,
    )
    async def refresh_button(self, interaction, button):
        await self.on_refresh(interaction)

    @discord.ui.button(
        label="Set Model",
        emoji=icons.emoji("check_circle", "✅"),
        style=discord.ButtonStyle.primary,
    )
    async def set_model_button(self, interaction, button):
        select = self.children[0]
        if select.values:
            selected = select.values[0]
            await self.on_select(interaction)
        else:
            await interaction.response.send_message(
                "No model selected.", ephemeral=True
            )




async def setup(bot):
    await bot.add_cog(AshenCog(bot))
