"""The heart of the bot: limits -> key -> history -> gateway -> streamed Discord reply -> usage."""

import asyncio
import json
import logging
import os
import time

import aiohttp
import discord

from core import (
    config,
    db,
    gateway,
    history,
    icons,
    limits,
    personalities,
    provider_branding,
    splitter,
    vault,
    credentials,
)

from core.providers.universal import ChatStreamEvent, stream_chat_chain

log = logging.getLogger("ashen.chat")

LIMIT = 1850  # stay under Discord's 2000-character message cap
EDIT_EVERY = 1.4  # seconds between live edits (Discord rate-limits edits)
LOADING_AMBER = 0xF59E0B
LOADING_FRAMES = ("◌", "◔", "◑", "◕")


_ROUTE_FAILURE_HINTS = {
    401: "the provider rejected its credential",
    402: "the provider account has no available credit or quota",
    403: "the provider denied access to this model or account",
    404: "the selected model was not available",
    408: "the provider request timed out",
    429: "the provider rate limit or quota was reached",
    500: "the provider returned an internal error",
    502: "the provider's upstream service failed",
    503: "the provider was temporarily unavailable",
    504: "the provider's upstream request timed out",
}


def _route_fallback_notice(route_state: dict) -> str:
    """Explain a successful automatic route change without exposing credentials."""
    failure = route_state.get("last_failure")
    if not isinstance(failure, dict):
        return ""
    failed_provider = str(failure.get("provider") or "").strip()
    failed_model = str(failure.get("model") or "").strip()
    current_provider = str(route_state.get("provider") or "").strip()
    current_model = str(route_state.get("model") or "").strip()
    if not failed_provider or not failed_model:
        return ""
    if (failed_provider, failed_model) == (current_provider, current_model):
        return ""
    try:
        status = int(failure.get("status"))
    except (TypeError, ValueError):
        status = 0
    reason = _ROUTE_FAILURE_HINTS.get(status, "the route could not complete the request")
    label = provider_branding.provider_label(failed_provider)
    return (
        f"\n-# Automatic fallback: {label} / {failed_model} failed because {reason}. "
        "AshenAI switched to another authorized route. Review /setup → AI Provider "
        "if this keeps happening."
    )


def loading_embed(frame: int, label: str = "Generating your answer") -> discord.Embed:
    """Build AshenAI's compact amber loading card."""
    indicator = LOADING_FRAMES[frame % len(LOADING_FRAMES)]
    embed = discord.Embed(
        title=f"{indicator}  AshenAI is thinking",
        description=label,
        color=LOADING_AMBER,
    )
    embed.set_footer(text="AshenAI • live generation")
    return embed


async def animate_loading(message, stop: asyncio.Event, stopped: asyncio.Event, label: str) -> None:
    """Pulse an amber loading card until the first token, stop, or message removal."""
    frame = 0
    while not stop.is_set() and not stopped.is_set():
        try:
            await message.edit(embed=loading_embed(frame, label))
        except (discord.HTTPException, AttributeError):
            return
        frame += 1
        try:
            await asyncio.wait_for(stopped.wait(), timeout=0.85)
        except asyncio.TimeoutError:
            continue


class UserError(Exception):
    """A problem the user can fix. The message is safe to show them."""


# ---------- helpers ----------


def followup_sender(interaction: discord.Interaction, ephemeral: bool = False):
    async def send(content: str, ephemeral: bool = ephemeral, **kw):
        return await interaction.followup.send(
            content, ephemeral=ephemeral, wait=True, **kw
        )

    return send


def reply_sender(message: discord.Message):
    async def send(content: str, ephemeral: bool = False, **kw):
        return await message.reply(content, mention_author=False, **kw)

    return send


async def report_gateway_error(send, thinking, message: str) -> None:
    """Show a provider/gateway failure only to the invoking user when possible.

    Slash follow-ups support ephemeral messages; reply contexts (DMs/mentions)
    cannot be made private to one user in a guild channel, so the send
    abstraction decides. The public placeholder is removed on success and
    reused as a fallback if the private send fails.
    """
    content = f"{icons.custom('x_circle', '❌')} {message}"
    try:
        await send(content, ephemeral=True)
    except Exception:  # noqa: BLE001 - fall back to the placeholder message
        if thinking is not None:
            try:
                await thinking.edit(content=content, view=None)
            except discord.HTTPException:
                pass
        return
    if thinking is not None:
        try:
            await thinking.delete()
        except discord.HTTPException:
            pass


async def channel_allowed(guild_id, channel_id) -> bool:
    if guild_id is None:
        return True
    row = await db.fetchone(
        "SELECT allowed_channel_id FROM guild_settings WHERE guild_id=?", (guild_id,)
    )
    return (
        not row
        or row["allowed_channel_id"] is None
        or row["allowed_channel_id"] == channel_id
    )


async def load_keys(user_id: int, provider: str, preferred: str | None = None) -> list[str]:
    """Return this user's eligible provider keys, preferred credential first."""
    try:
        entries = await credentials.list_keys(user_id, provider)
    except credentials.CredentialDecryptionError as exc:
        raise UserError(str(exc)) from exc
    keys = [entry["key"] for entry in entries]
    if preferred and preferred not in keys:
        keys.insert(0, preferred)
    elif preferred:
        keys.remove(preferred)
        keys.insert(0, preferred)
    if not keys:
        raise UserError(
            f"No API key saved for **{provider_branding.provider_label(provider)}**. "
            "Run `/setup`."
        )
    return keys


async def load_key(user_id: int, provider: str) -> str:
    """Compatibility helper for non-chat features that currently use one key."""
    return (await load_keys(user_id, provider))[0]


def gateway_headers() -> dict[str, str]:
    """Authorization for same-host internal OAuth routes; empty if not configured."""
    secret = config.GATEWAY_AUTH_SECRET
    return {"Authorization": f"Bearer {secret}"} if secret else {}


def oauth_key_error(status: int) -> str | None:
    """Distinct, secret-safe user message for an internal OAuth request failure.

    None means 'no key stored yet' — the caller may fall back to a pasted key.
    """
    if status in (401, 403):
        return (
            "AshenAI gateway rejected its internal OAuth request. "
            "Ask the bot owner to check the internal OAuth configuration."
        )
    if status >= 500:
        return "AshenAI internal OAuth is unavailable right now. Ask the bot owner if it persists."
    if status == 404:
        return None
    return f"AshenAI internal OAuth returned HTTP {status}. Try again in a moment."


async def load_oauth_key(user_id: int, provider: str = "openrouter") -> str | None:
    """Load an OAuth-connected key from this same host's encrypted SQLite store."""
    row = await db.fetchone(
        "SELECT ciphertext,nonce FROM user_keys WHERE user_id=? AND provider=?",
        (user_id, provider),
    )
    if not row:
        return None
    try:
        return vault.decrypt(row["ciphertext"], row["nonce"], user_id, provider)
    except Exception as exc:
        log.warning("OAuth credential decryption failed for user %s provider=%s: %s", user_id, provider, type(exc).__name__)
        raise UserError("Your saved OAuth credential could not be decrypted. Reconnect it using /setup.") from exc

async def delete_oauth_key(
    user_id: int, session: aiohttp.ClientSession | None = None
) -> bool:
    """Remove only the legacy OAuth credential, preserving separately pasted BYOK keys."""
    marker = await db.fetchone(
        "SELECT 1 FROM meta WHERE key=?",
        (f"openrouter_oauth:{user_id}",),
    )
    if not marker:
        return False
    removed = await db.execute(
        "DELETE FROM user_keys WHERE user_id=? AND provider='openrouter'",
        (user_id,),
    )
    await db.execute("DELETE FROM openrouter_oauth_sessions WHERE user_id=?", (user_id,))
    await db.execute(
        "DELETE FROM meta WHERE key IN (?,?)",
        (f"openrouter_oauth:{user_id}", f"openrouter_oauth_auto:{user_id}"),
    )
    remaining = await db.fetchone(
        "SELECT 1 FROM user_keys WHERE user_id=? AND provider=? "
        "UNION SELECT 1 FROM provider_credentials "
        "WHERE user_id=? AND provider=? AND enabled=1 LIMIT 1",
        (user_id, "openrouter", user_id, "openrouter"),
    )
    if not remaining:
        await db.execute(
            "UPDATE users SET provider=NULL,model=NULL WHERE user_id=? AND provider='openrouter'",
            (user_id,),
        )
    return bool(removed)


async def has_oauth_marker(user_id: int) -> bool:
    marker = await db.fetchone(
        "SELECT 1 FROM meta WHERE key=?",
        (f"openrouter_oauth:{user_id}",),
    )
    if not marker:
        return False
    credential = await db.fetchone(
        "SELECT 1 FROM user_keys WHERE user_id=? AND provider='openrouter'",
        (user_id,),
    )
    return bool(credential)


async def mark_oauth_connected(user_id: int) -> None:
    """Record OAuth state and auto-select the OpenRouter free-only route for this user."""
    now = int(time.time())
    await db.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (f"openrouter_oauth:{user_id}", str(now)),
    )
    await db.execute(
        "INSERT INTO users(user_id, provider, model, created_at) "
        "VALUES(?, 'openrouter', 'openrouter/free', ?) "
        "ON CONFLICT(user_id) DO UPDATE SET provider='openrouter', model='openrouter/free'",
        (user_id, now),
    )


async def maybe_migrate_existing_oauth(user_id: int) -> str | None:
    """Migrate an already-connected OAuth user to the OpenRouter free-only route once.

    Users who connected before auto-setup existed may still have another
    provider selected. If their gateway credential is now available, switch
    them to ``openrouter/free`` and remember that this one-time migration has
    happened, so a later explicit provider choice is not overridden again.
    """
    auto = await db.fetchone(
        "SELECT value FROM meta WHERE key=?",
        (f"openrouter_oauth_auto:{user_id}",),
    )
    if auto:
        return None

    connected = await db.fetchone(
        "SELECT value FROM meta WHERE key=?",
        (f"openrouter_oauth:{user_id}",),
    )
    if not connected:
        return None

    try:
        oauth_key = await load_oauth_key(user_id)
    except UserError:
        # Do not break an otherwise usable non-OpenRouter setup because the
        # optional one-time migration could not reach the gateway.
        log.warning("oauth migration check failed for user %s", user_id)
        return None
    if not oauth_key:
        return None

    await mark_oauth_connected(user_id)
    await db.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (f"openrouter_oauth_auto:{user_id}", str(int(time.time()))),
    )
    return oauth_key


async def fallback_free_setup(user_id: int, current_provider: str) -> dict | None:
    """OpenRouter free fallback after a whole provider is exhausted.

    Used when the selected provider/model returns 402/429/503 before any
    output. Preference order for the fallback key: the user's connected
    OAuth key, their locally saved OpenRouter key, then the owner's global
    OpenRouter key. Returns None for OpenRouter itself (the gateway already
    tries every free OpenRouter route) or when no fallback key exists.
    """
    if current_provider == "openrouter":
        return None

    key: str | None = None
    if await has_oauth_marker(user_id):
        try:
            key = await load_oauth_key(user_id)
        except UserError:
            log.warning("oauth fallback lookup failed for user %s", user_id)
            key = None
    if not key:
        try:
            key = await load_key(user_id, "openrouter")
        except UserError:
            key = None
    request_source = "personal_openrouter" if key else "global_free"
    if not key:
        key = os.getenv("OPENROUTER_API_KEY", config.OPENROUTER_API_KEY)
    if not key:
        return None
    return {"provider": "openrouter", "model": "openrouter/free", "key": key, "request_source": request_source}


async def maybe_starter_setup(user_id: int) -> dict | None:
    """Return a starter setup only when enabled, configured and within caps."""
    from core import starter

    if not starter.enabled():
        return None
    blocked = await starter.check(user_id)
    if blocked:
        raise UserError(blocked[1])
    return {
        "provider": starter.PROVIDER,
        "model": config.STARTER_MODEL or "auto",
        "system": "",
        "key": config.STARTER_KEY,
        "starter": True,
    }


def check_starter_input(setup: dict, user_text: str) -> None:
    """Starter messages are capped; personal/BYOK keys keep the normal limit."""
    if setup.get("starter") and user_text and len(user_text) > config.STARTER_MAX_INPUT:
        raise UserError(
            f"Starter messages can be up to {config.STARTER_MAX_INPUT:,} characters. "
            "Use /setup with your own key for longer messages."
        )


def history_limit(setup: dict) -> int:
    """Shorter memory on the shared starter route (Launch Plan C3)."""
    return config.STARTER_HISTORY if setup.get("starter") else config.HISTORY_LIMIT


async def configured_provider_fallbacks(
    user_id: int,
    primary_provider: str,
    primary_model: str | None = None,
    primary_key: str | None = None,
    task_hint: str = "general",
) -> list[dict]:
    """Build Discord fallback routes using the shared consent-aware selector."""
    from core import ai_policy, models as model_catalog, routing
    from core.gateway import PROVIDERS

    if primary_provider not in PROVIDERS or not primary_model:
        return []
    order_key = f"ai_provider_order:{user_id}"
    order_row = await db.fetchone("SELECT value FROM meta WHERE key=?", (order_key,))
    try:
        ordered = json.loads(order_row["value"]) if order_row and order_row["value"] else []
    except (KeyError, TypeError, ValueError):
        ordered = []
    if not isinstance(ordered, list):
        ordered = []

    rows = await db.fetchall(
        "SELECT provider FROM user_keys WHERE user_id=? "
        "UNION SELECT provider FROM provider_credentials WHERE user_id=? AND enabled=1",
        (user_id, user_id),
    )
    configured = {str(row["provider"]) for row in rows if row["provider"]}
    if await has_oauth_marker(user_id):
        configured.add("openrouter")

    candidates = await routing.authorized_model_candidates(
        user_id, primary_provider, primary_model, configured, ordered,
        per_provider_limit=3, task_hint=task_hint,
    )
    if not candidates:
        return []
    try:
        primary_keys = await load_keys(user_id, primary_provider, primary_key)
    except (UserError, KeyError, TypeError, ValueError):
        primary_keys = [primary_key] if primary_key else []

    routes = []
    for provider, model in candidates[1:]:
        if provider == primary_provider:
            keys = primary_keys
        else:
            try:
                preferred = await load_oauth_key(user_id) if provider == "openrouter" else None
                keys = await load_keys(user_id, provider, preferred)
            except UserError:
                continue
        if not keys:
            continue
        routes.append({
            "provider": provider,
            "model": model,
            "keys": keys,
            "billing_mode": "paid",
            "request_source": "personal_openrouter" if provider == "openrouter" else "personal_byok",
            "consent_user_id": int(user_id),
            "free_tier_attested": bool(
                model_catalog.free_tier_attestation(provider)
                and await ai_policy.has_free_tier_attestation(user_id, provider)
            ),
        })
    return routes


async def load_setup(
    user_id: int, guild_id: int | None = None, task_hint: str = "general"
) -> dict:
    from core.gateway import resolve_provider
    from core import models as model_catalog

    # Server owner BYOK takes priority. Fallbacks are explicit per-server settings.
    if guild_id is not None:
        server = await db.fetchone(
            """SELECT ai_provider, ai_model, ai_owner_id, allow_personal_fallback, allow_global_free
               FROM guild_settings WHERE guild_id=?""",
            (guild_id,),
        )
        if server and (server["ai_provider"] or server["allow_global_free"]):
            provider = server["ai_provider"]
            owner_id = server["ai_owner_id"]
            if provider and not owner_id:
                if server["allow_personal_fallback"]:
                    return await load_setup(user_id, task_hint=task_hint)
                if not server["allow_global_free"]:
                    raise UserError("This server's provider owner is missing. Ask a server manager to reconnect the provider or enable an allowed fallback.")
            if provider and owner_id:
                try:
                    key = await load_key(int(owner_id), provider)
                except UserError:
                    if server["allow_personal_fallback"]:
                        return await load_setup(user_id, task_hint=task_hint)
                    if not server["allow_global_free"]:
                        raise UserError("This server's configured provider key is unavailable. Ask a server manager to reconnect it or enable an allowed fallback.")
                    provider = None
                else:
                    from core import ai_policy
                    server_model = str(server["ai_model"] or "")
                    if not server_model or not await ai_policy.model_allowed_for_user(
                        int(owner_id), provider, server_model
                    ):
                        if server["allow_personal_fallback"]:
                            return await load_setup(user_id, task_hint=task_hint)
                        if not server["allow_global_free"]:
                            raise UserError(
                                "This server's provider model is not authorized by the key owner. "
                                "Ask the server owner to approve that exact model in /setup or choose an eligible Free model."
                            )
                        provider = None
                    else:
                        user_row = await db.fetchone(
                            "SELECT personality, custom_prompt FROM users WHERE user_id=?", (user_id,)
                        )
                        personality = user_row["personality"] if user_row and user_row["personality"] else None
                        custom_prompt = user_row["custom_prompt"] if user_row and user_row["custom_prompt"] else None
                        return {
                            "provider": provider,
                            "model": server_model,
                            "request_source": "server_byok",
                            "billing_mode": "paid",
                            "consent_user_id": int(owner_id),
                            "system": personalities.get(personality, custom_prompt) if personality or custom_prompt else "",
                            "key": key,
                        }
            if server["allow_global_free"]:
                import os
                global_key = os.getenv("OPENROUTER_API_KEY", config.OPENROUTER_API_KEY)
                if not global_key:
                    raise UserError("This server allows the shared free route, but the global OpenRouter key is not configured.")
                user_row = await db.fetchone(
                    "SELECT personality, custom_prompt FROM users WHERE user_id=?", (user_id,)
                )
                personality = user_row["personality"] if user_row and user_row["personality"] else None
                custom_prompt = user_row["custom_prompt"] if user_row and user_row["custom_prompt"] else None
                return {
                    "provider": "openrouter", "model": "openrouter/free",
                    "request_source": "global_free",
                    "system": personalities.get(personality, custom_prompt) if personality or custom_prompt else "",
                    "key": global_key,
                }

    from core import ai_policy
    # Keep the gateway permissive internally, but gate every selected model
    # against this user's exact model consent before any provider request.
    billing_mode = "paid"
    provider, model = await resolve_provider(user_id, billing_mode=billing_mode)
    if not provider:
        starter_setup = await maybe_starter_setup(user_id)
        if starter_setup is not None:
            return starter_setup
        raise UserError(
            "No AI provider configured. Use /setup to configure a personal provider,"
        )

    oauth_key: str | None = None
    request_source = "personal_byok"
    if provider != "openrouter":
        oauth_key = await maybe_migrate_existing_oauth(user_id)
        if oauth_key:
            provider, model = "openrouter", "openrouter/free"

    if provider and model and not await ai_policy.model_allowed_for_user(user_id, provider, model):
        raise UserError(
            f"The selected model {model!r} on {provider} is not authorized for this account. "
            "Choose a verified Free model or explicitly approve this exact model in /setup."
        )

    # OpenRouter always prefers the user's own OAuth credential when connected,
    # including for free-only models: signing in should actually use that user's key.
    # The owner's global key is only a fallback for users without OAuth.
    if provider == "openrouter":
        # The OAuth callback persists the encrypted credential in this same-host
        # SQLite store. Read it directly so it is available immediately after callback completion.
        if not oauth_key:
            oauth_key = await load_oauth_key(user_id)
        if oauth_key:
            key = oauth_key
            request_source = "personal_openrouter"
        elif model == "openrouter/free":
            # Prefer this Discord user's own saved OpenRouter BYOK key. Use the
            # operator's global key only when the user has no personal key saved.
            saved_key = await db.fetchone(
                "SELECT 1 FROM user_keys WHERE user_id=? AND provider=? "
                "UNION SELECT 1 FROM provider_credentials "
                "WHERE user_id=? AND provider=? AND enabled=1 LIMIT 1",
                (user_id, "openrouter", user_id, "openrouter"),
            )
            if saved_key:
                key = await load_key(user_id, "openrouter")
                request_source = "personal_openrouter"
            else:
                import os

                key = os.getenv("OPENROUTER_API_KEY", config.OPENROUTER_API_KEY)
                request_source = "global_free"
                if not key:
                    raise UserError(
                        "The shared OpenRouter free-only route is configured but OPENROUTER_API_KEY is not set. "
                        "Contact the bot owner to set the global API key."
                    )
        else:
            key = await load_key(user_id, provider)
    else:
        key = await load_key(user_id, provider)

    # Get personality from users table (may be None if using global mode)
    row = await db.fetchone(
        "SELECT personality, custom_prompt FROM users WHERE user_id=?", (user_id,)
    )
    personality = row["personality"] if row and row["personality"] else None
    custom_prompt = row["custom_prompt"] if row and row["custom_prompt"] else None

    return {
        "provider": provider,
        "model": model,
        "system": personalities.get(personality, custom_prompt)
        if personality or custom_prompt
        else "",
        "key": key,
        "request_source": request_source,
        "billing_mode": billing_mode,
        "free_tier_attested": bool(
            model_catalog.free_tier_attestation(provider)
            and await ai_policy.has_free_tier_attestation(user_id, provider)
        ),
        "fallbacks": (
            await configured_provider_fallbacks(user_id, provider, model, key, task_hint)
            if request_source in {"personal_byok", "personal_openrouter"} else []
        ),
    }


def _usage_row(
    user_id, provider, model, usage, status: str, latency_ms=None,
    error_status: int | None = None, request_source: str = "personal_byok",
) -> dict:
    if provider == "starter":
        request_source = "starter"
    if isinstance(usage, dict):
        inp = usage.get("input_tokens", usage.get("inputTokens"))
        out = usage.get("output_tokens", usage.get("outputTokens"))
    else:
        inp, out = usage if usage else (None, None)
    return {
        "user_id": int(user_id), "provider": provider, "model": model,
        "input_tokens": inp, "output_tokens": out, "status": status,
        "latency_ms": latency_ms, "request_source": request_source,
        "created_at": int(time.time()), "error_status": error_status,
    }


async def record_usage(
    user_id,
    provider,
    model,
    usage,
    status: str,
    latency_ms=None,
    error_status: int | None = None,
    request_source: str = "personal_byok",
    reservation_id: str | None = None,
) -> None:
    row = _usage_row(
        user_id, provider, model, usage, status, latency_ms,
        error_status, request_source,
    )
    if reservation_id:
        await db.settle_personal_budget(reservation_id, [row])
        return
    await db.execute(
        "INSERT INTO usage(user_id, provider, model, input_tokens, output_tokens, status, latency_ms, request_source, created_at, error_status) "
        "VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            row["user_id"], row["provider"], row["model"], row["input_tokens"],
            row["output_tokens"], row["status"], row["latency_ms"],
            row["request_source"], row["created_at"], row["error_status"],
        ),
    )


async def record_usage_batch(
    user_id: int, entries: list[dict], reservation_id: str
) -> None:
    """Atomically record all provider attempts and settle one user request."""
    rows = [
        _usage_row(
            user_id,
            entry.get("provider"),
            entry.get("model"),
            entry.get("usage"),
            entry.get("status", "failed"),
            entry.get("latency_ms"),
            entry.get("error_status"),
            entry.get("request_source", "personal_byok"),
        )
        for entry in entries
    ]
    await db.settle_personal_budget(reservation_id, rows)


async def record_answer_meta(
    message_id: int, user_id: int, provider: str, model: str,
    history_id: int | None = None, message_ids: list[int] | None = None,
) -> None:
    """Map a public reply group to its exact conversation-history row."""
    group = json.dumps([int(value) for value in (message_ids or [message_id])])
    await db.execute(
        "INSERT INTO answer_meta(message_id, user_id, provider, model, created_at, history_id, message_ids) "
        "VALUES(?,?,?,?,?,?,?) ON CONFLICT(message_id) DO UPDATE SET "
        "provider=excluded.provider, model=excluded.model, history_id=excluded.history_id, "
        "message_ids=excluded.message_ids",
        (message_id, user_id, provider, model, int(time.time()), history_id, group),
    )


async def resolve_replacement_messages(interaction: discord.Interaction) -> list:
    """Resolve every known chunk for a persistent reply; fail closed on partial groups."""
    clicked = interaction.message
    row = await db.fetchone(
        "SELECT message_ids FROM answer_meta WHERE message_id=? AND user_id=?",
        (clicked.id, interaction.user.id),
    )
    if not row or not row["message_ids"]:
        return [clicked]
    try:
        ids = json.loads(row["message_ids"])
        if not isinstance(ids, list):
            return []
        ids = [int(value) for value in ids if str(value).isdigit()]
    except (TypeError, ValueError, json.JSONDecodeError):
        return []
    if not ids or clicked.id not in ids:
        return []
    resolved = []
    for message_id in ids:
        try:
            message = clicked if message_id == clicked.id else await clicked.channel.fetch_message(message_id)
        except discord.HTTPException:
            return []
        if getattr(getattr(message, "author", None), "id", None) != interaction.client.user.id:
            return []
        resolved.append(message)
    return resolved


async def record_rating(
    user_id: int, message_id: int, rating: int
) -> tuple[str, str] | None:
    """Store the user's latest rating per model. Returns (provider, model) or None."""
    meta = await db.fetchone(
        "SELECT provider, model FROM answer_meta WHERE message_id=?", (message_id,)
    )
    if not meta:
        return None
    provider, model = meta["provider"], meta["model"]
    await db.execute(
        "DELETE FROM ratings WHERE user_id=? AND provider=? AND model=?",
        (user_id, provider, model),
    )
    await db.execute(
        "INSERT INTO ratings(user_id, provider, model, rating, created_at) VALUES(?,?,?,?,?)",
        (user_id, provider, model, rating, int(time.time())),
    )
    return provider, model


async def keyguard_enabled(guild_id: int) -> bool:
    row = await db.fetchone(
        "SELECT keyguard FROM guild_settings WHERE guild_id=?", (guild_id,)
    )
    return bool(row and row["keyguard"])


async def build_system(bot, user_id: int, scope: str, setup: dict) -> tuple[str, bool]:
    """Build the effective prompt with explicit server/user instruction precedence.

    Channel persona overrides the selected personality. Server instructions and
    lore are appended as context, then the user's response preferences are
    applied last. Each section is initialized before it is used.
    """
    system = str(setup.get("system") or personalities.get("great_sage"))
    channel_id = int(scope.split(":", 1)[1]) if scope.startswith("ch:") else None
    guild_id = None
    if channel_id is not None:
        ch = bot.get_channel(channel_id)
        guild_id = getattr(ch, "guild_id", None)

    chosen = False
    if channel_id is not None:
        row = await db.fetchone(
            "SELECT text FROM channel_personas WHERE channel_id=?", (channel_id,)
        )
        if row and str(row["text"] or "").strip():
            persona = str(row["text"]).strip()
            system = personalities.get(persona, persona)
            chosen = True

    if not chosen:
        urow = await db.fetchone(
            "SELECT personality_custom FROM users WHERE user_id=?", (user_id,)
        )
        if guild_id and not (urow and urow["personality_custom"]):
            grow = await db.fetchone(
                "SELECT default_personality FROM guild_settings WHERE guild_id=?",
                (guild_id,),
            )
            if grow and grow["default_personality"]:
                default = str(grow["default_personality"]).strip()
                system = personalities.get(default, default)

    # Server instructions are additive. Previously this branch referenced
    # preference_parts before initialization and accidentally discarded the
    # actual admin prompt.
    if guild_id:
        prompt_row = await db.fetchone(
            "SELECT system_prompt FROM guild_settings WHERE guild_id=?",
            (guild_id,),
        )
        server_prompt = str(prompt_row["system_prompt"] or "").strip() if prompt_row else ""
        if server_prompt:
            system = (
                f"{system}\n\nServer instructions (set by this server's admins):\n"
                f"{server_prompt}"
            ).strip()

    has_lore = False
    if guild_id:
        lrow = await db.fetchone(
            "SELECT text FROM guild_lore WHERE guild_id=?", (guild_id,)
        )
        lore = str(lrow["text"] or "").strip() if lrow else ""
        if lore:
            system = (
                f"{system}\n\nServer context (always apply, the admins asked for this):\n"
                f"{lore}"
            ).strip()
            has_lore = True

    preference = await db.fetchone(
        "SELECT reply_length, reply_language FROM users WHERE user_id=?",
        (user_id,),
    )
    preference_parts = []
    if preference:
        reply_length = preference["reply_length"]
        reply_language = preference["reply_language"]
        if reply_length == "short":
            preference_parts.append(
                "Keep replies concise and focused; prefer a few sentences unless detail is necessary."
            )
        elif reply_length == "detailed":
            preference_parts.append(
                "Give thorough, well-structured explanations with useful steps and examples when appropriate."
            )
        elif reply_length == "normal":
            preference_parts.append("Use a balanced level of detail appropriate to the question.")
        if reply_language and str(reply_language).strip():
            preference_parts.append(
                f"Respond in {str(reply_language).strip()} unless the user explicitly requests another language."
            )
    if preference_parts:
        system = (
            f"{system}\n\nUser response preferences:\n"
            + "\n".join(preference_parts)
        ).strip()

    return system, has_lore


# ---------- streaming to Discord ----------


async def stream_to_discord(
    first, send, agen, footer: str, view, stop: asyncio.Event | None = None,
    sent_messages_out: list | None = None, loading_stop: asyncio.Event | None = None,
):
    """Edits `first` as text arrives; starts new messages when one fills up.

    When `stop` is set, close the provider stream and remove every Discord
    message created for this in-progress answer. A cancelled response is not
    added to conversation history.
    """
    cur, buf, full, usage, last, stopped = first, "", [], None, 0.0, False
    sent_messages = [first]
    try:
        async for event in agen:
            if isinstance(event, ChatStreamEvent):
                kind = event.kind
                val = event.text if kind == "delta" else event.usage
            else:
                kind, val = event
            if stop is not None and stop.is_set():
                stopped = True
                break
            if kind == "usage":
                usage = val
                continue
            if kind == "delta" and val and loading_stop is not None:
                loading_stop.set()
            full.append(val)
            buf += val
            while len(buf) > LIMIT:
                parts = splitter.split_message(buf, LIMIT)
                if len(parts) < 2 or any(len(p) > LIMIT for p in parts):
                    # Whitespace-heavy edge case the splitter cannot cut safely:
                    # fall back to a plain cut so the loop still makes progress.
                    head, buf = buf[:LIMIT], buf[LIMIT:]
                    await cur.edit(content=head, embed=None)
                else:
                    # Emit every complete piece, keep the last (possibly reopened
                    # code fence) as the buffer for the next split.
                    await cur.edit(content=parts[0], embed=None)
                    for mid in parts[1:-1]:
                        sent_messages.append(await send(mid))
                    buf = parts[-1]
                cur = await send(icons.custom("dots", "…"))
                sent_messages.append(cur)
                last = time.monotonic()
            now = time.monotonic()
            if now - last >= EDIT_EVERY and buf.strip():
                await cur.edit(content=buf + " " + icons.custom("cursor", "▌"), embed=None)
                last = now
    finally:
        if sent_messages_out is not None:
            sent_messages_out.extend(sent_messages)
        await (
            agen.aclose()
        )  # leaving the HTTP request makes the provider stop generating
    if stopped or (stop is not None and stop.is_set()):
        # Remove the placeholder and every continuation chunk from this run.
        # Best-effort deletion avoids leaving a stale "Thinking" indicator behind.
        for message in reversed(sent_messages):
            try:
                await message.delete()
            except (discord.HTTPException, AttributeError):
                pass
        return "", usage, None

    final = buf.strip() or (
        "(The model returned an empty reply.)"
        if not full
        else icons.custom("dots", "…")
    )
    footer_text = footer() if callable(footer) else footer
    await cur.edit(content=final + footer_text, view=view, embed=None)
    return "".join(full), usage, cur


async def stream_to_text(agen, stop: asyncio.Event | None = None):
    """Collect a replacement reply without creating any staging Discord messages."""
    parts = []
    usage = None
    stopped = False
    try:
        async for event in agen:
            if isinstance(event, ChatStreamEvent):
                kind = event.kind
                value = event.text if kind == "delta" else event.usage
            else:
                kind, value = event
            if stop is not None and stop.is_set():
                stopped = True
                break
            if kind == "usage":
                usage = value
            elif kind == "delta":
                parts.append(value)
    finally:
        await agen.aclose()
    if stop is not None and stop.is_set():
        stopped = True
    return "".join(parts), usage, stopped


# ---------- the main entry point ----------


async def answer(
    bot,
    user_id,
    scope,
    send,
    *,
    user_text=None,
    regenerate=False,
    one_shot=False,
    thinking=None,
    replace_message=None,
    replace_messages=None,
    edit_mode=None,
):
    if user_id in bot.busy:
        await send(
            icons.custom("clock", "⏳") + " I'm still answering your previous message.",
            ephemeral=True,
        )
        return
    bot.busy.add(user_id)
    stop = asyncio.Event()
    bot.stops[user_id] = stop
    try:
        await _answer(
            bot, user_id, scope, send, user_text, regenerate, one_shot, thinking, stop,
            replace_message, replace_messages, edit_mode,
        )
    except discord.HTTPException:
        log.exception(
            "Discord rejected an edit or send (message deleted or permissions missing?)"
        )
    finally:
        bot.busy.discard(user_id)
        bot.stops.pop(user_id, None)


async def _answer(
    bot, user_id, scope, send, user_text, regenerate, one_shot, thinking, stop,
    replace_message=None, replace_messages=None, edit_mode=None,
):
    try:
        blocked = await limits.check(user_id)
        if blocked:
            raise UserError(blocked)
        guild_id = None
        if scope.startswith("ch:"):
            channel = bot.get_channel(int(scope.split(":", 1)[1]))
            guild_id = getattr(channel, "guild_id", None)
        from core import models
        setup = await load_setup(user_id, guild_id, models.infer_task_hint(user_text))
        check_starter_input(setup, user_text)
    except UserError as e:
        await send(f"{icons.custom('warn', '⚠️')} {e}", ephemeral=True)
        return

    setup["system"], has_lore = await build_system(bot, user_id, scope, setup)
    provider, model, key = setup["provider"], setup["model"], setup["key"]
    added_user = False
    replace_mode = replace_message is not None and edit_mode in ("regenerate", "shorter")
    clicked_message = replace_message if replace_mode else None
    clicked_message_id = clicked_message.id if replace_mode else None
    replace_messages = replace_messages or ([replace_message] if replace_mode else [])
    if replace_mode and replace_messages:
        replace_message = replace_messages[0]
    previous_content = None
    target_history_id = None
    replace_old_messages = replace_messages[1:] if replace_mode else []
    if replace_mode:
        mapped = await db.fetchone(
            "SELECT history_id FROM answer_meta WHERE message_id=? AND user_id=?",
            (clicked_message_id, user_id),
        )
        target_history_id = mapped["history_id"] if mapped else None
        if not target_history_id and mapped:
            # Legacy messages have no explicit row link. Backfill only when one
            # assistant row uniquely matches the Discord message timestamp.
            message_time = int(clicked_message.created_at.timestamp())
            target_history_id = await history.find_assistant_near(
                user_id, scope, message_time
            )
            if target_history_id:
                await db.execute(
                    "UPDATE answer_meta SET history_id=?, message_ids=COALESCE(message_ids, ?) "
                    "WHERE message_id=? AND user_id=? AND history_id IS NULL",
                    (target_history_id, json.dumps([clicked_message_id]), clicked_message_id, user_id),
                )
        previous_content = getattr(replace_message, "content", None)
        if not target_history_id:
            await send(
                "This older reply cannot be matched safely to saved conversation history. Newer replies support in-place editing.",
                ephemeral=True,
            )
            return
    if one_shot:
        msgs = [
            {"role": "system", "content": setup["system"]},
            {"role": "user", "content": user_text},
        ]
    else:
        if replace_mode:
            past = await history.context_for_assistant(
                user_id, scope, target_history_id, history_limit(setup),
                include_assistant=(edit_mode == "shorter"),
            )
            if past is None:
                await send("This reply is no longer in your saved conversation history. Start a new reply to continue.", ephemeral=True)
                return
        else:
            past = await history.recent(user_id, scope, history_limit(setup))
        if user_text and not (replace_mode and edit_mode == "shorter"):
            await history.add(user_id, scope, "user", user_text)
            added_user = True
        if not past:
            await send(
                icons.custom("warn", "⚠️")
                + " Nothing to continue yet. Start with `/chat`.",
                ephemeral=True,
            )
            return
        msgs = [{"role": "system", "content": setup["system"]}] + past
        if replace_mode and edit_mode == "shorter" and user_text:
            msgs.append({"role": "user", "content": user_text})  # transient instruction

    max_output_tokens, budget_reservation = await limits.reserve_personal_budget(user_id, msgs)
    if max_output_tokens <= 0 or not budget_reservation:
        if added_user:
            await history.pop_last(user_id, scope, "user")
        await send(
            icons.custom("warn", "⚠️")
            + " Your remaining daily or monthly token budget cannot cover this prompt. "
            "Use /budget to review your limit or try again after it resets.",
            ephemeral=True,
        )
        return

    attempt_usage = []
    stream_send = send
    answer_messages = []
    if replace_mode:
        # Keep the existing public reply visible while generating. Reuse its
        # final chunk for the Stop control; do not create a staging message.
        thinking = clicked_message
        try:
            await clicked_message.edit(view=StopView(user_id))
        except discord.HTTPException:
            pass
    else:
        if thinking is None:
            thinking = await send(None, embed=loading_embed(0))
        try:
            await thinking.edit(view=StopView(user_id))
        except discord.HTTPException:
            pass

    async def cleanup_staging(*, keep_placeholder: bool = False):
        pending = answer_messages[1:] if keep_placeholder else answer_messages
        for staged in reversed(pending):
            try:
                await staged.delete()
            except (discord.HTTPException, AttributeError):
                pass
        answer_messages.clear()

    async def restore_replacement_view():
        if not replace_mode:
            return
        try:
            await clicked_message.edit(
                view=ReplyView(bot, user_id, scope, msg_id=clicked_message.id)
            )
        except discord.HTTPException:
            log.warning("Could not restore reply controls after replacement was cancelled")
    footer = f"\n-# {provider_branding.provider_label(provider)} / {model}"
    if has_lore:
        footer += (
            "\n-# " + icons.custom("doc", "📜") + " this server has custom instructions"
        )
    warning = await limits.warning(user_id)
    if warning:
        footer += f"\n-# {warning}"
    t0 = time.monotonic()
    try:
        route_state = {"provider": provider, "model": model}
        route_list = [{
            "provider": provider,
            "model": model,
            "keys": await load_keys(user_id, provider, key) if provider in gateway.PROVIDERS else [key],
            "billing_mode": setup.get("billing_mode", "free"),
            "request_source": setup.get("request_source", "personal_byok"),
            "free_tier_attested": bool(setup.get("free_tier_attested")),
            "user_id": user_id,
            "consent_user_id": setup.get("consent_user_id", user_id),
        }] + setup.get("fallbacks", [])
        for route in route_list:
            route["max_tokens"] = max_output_tokens
        loading_stop = asyncio.Event() if not replace_mode else None
        loading_task = None
        if loading_stop is not None:
            loading_task = asyncio.create_task(
                animate_loading(thinking, stop, loading_stop, "Generating your answer")
            )
        def routed_footer():
            current_provider = route_state.get("provider", provider)
            current_model = route_state.get("model", model)
            value = f"\n-# {provider_branding.provider_label(current_provider)} / {current_model}"
            value += _route_fallback_notice(route_state)
            if has_lore:
                value += "\n-# " + icons.custom("doc", "📜") + " this server has custom instructions"
            if warning:
                value += f"\n-# {warning}"
            return value
        async with bot.sem:
            stream = stream_chat_chain(bot.http_session, route_list, msgs, route_state)
            if replace_mode:
                text, usage, stopped = await stream_to_text(stream, stop)
                last = replace_message
            else:
                text, usage, last = await stream_to_discord(
                    thinking, stream_send, stream, routed_footer, None, stop, answer_messages, loading_stop
                )
            if loading_stop is not None:
                loading_stop.set()
                await loading_task
        if replace_mode and stopped:
            attempt_usage.append({
                "provider": route_state.get("provider", provider),
                "model": route_state.get("model", model),
                "usage": usage,
                "status": "cancelled",
                "request_source": route_state.get("request_source", setup.get("request_source", "personal_byok")),
            })
            await record_usage_batch(user_id, attempt_usage, budget_reservation)
            await restore_replacement_view()
            return
        provider, model = route_state.get("provider", provider), route_state.get("model", model)
    except gateway.GatewayError as e:
        provider = route_state.get("provider", provider)
        model = route_state.get("model", model)
        attempt_usage.append({
            "provider": provider,
            "model": model,
            "usage": None,
            "status": "failed",
            "latency_ms": int((time.monotonic() - t0) * 1000),
            "error_status": e.status,
            "request_source": route_state.get("request_source", setup.get("request_source", "personal_byok")),
        })
        # After every explicitly configured provider has failed, Discord may
        # use the operator's separate global OpenRouter free route as the
        # final owner-controlled fallback. Dashboard requests never use it.
        fallback = None
        if setup.get("billing_mode", "free") == "free" and e.status in (401, 402, 403, 408, 429, 500, 502, 503, 504):
            fallback = await fallback_free_setup(user_id, provider)
        if fallback:
            await cleanup_staging(keep_placeholder=True)
            fb_provider = fallback["provider"]
            fb_model = fallback["model"]
            fb_key = fallback["key"]
            fb_footer = f"\n-# {fb_provider}/{fb_model}"
            if has_lore:
                fb_footer += (
                    "\n-# "
                    + icons.custom("doc", "📜")
                    + " this server has custom instructions"
                )
            if warning:
                fb_footer += f"\n-# {warning}"
            try:
                async with bot.sem:
                    fb_route_state = {"provider": fb_provider, "model": fb_model}
                    fb_routes = [{
                        "provider": fb_provider, "model": fb_model, "keys": [fb_key],
                        "billing_mode": "free",
                        "request_source": fallback.get("request_source", "global_free"),
                        "user_id": user_id,
                        "consent_user_id": fallback.get("consent_user_id", user_id),
                        "max_tokens": max_output_tokens,
                    }]
                    fb_stream = stream_chat_chain(
                        bot.http_session, fb_routes, msgs, fb_route_state
                    )
                    if replace_mode:
                        text, usage, stopped = await stream_to_text(fb_stream, stop)
                        last = replace_message
                    else:
                        text, usage, last = await stream_to_discord(
                            thinking, stream_send, fb_stream, fb_footer, None, stop, answer_messages, loading_stop
                        )
                    if loading_stop is not None:
                        loading_stop.set()
                        await loading_task
                if replace_mode and stopped:
                    await restore_replacement_view()
                    return
            except gateway.GatewayError as fb_error:
                if added_user:
                    await history.pop_last(user_id, scope, "user")
                attempt_usage.append({
                    "provider": fb_provider,
                    "model": fb_model,
                    "usage": None,
                    "status": "failed",
                    "error_status": fb_error.status,
                    "request_source": fallback.get("request_source", "global_free"),
                })
                await record_usage_batch(user_id, attempt_usage, budget_reservation)
                if loading_stop is not None:
                    loading_stop.set()
                    await loading_task
                await cleanup_staging()
                if replace_mode:
                    await restore_replacement_view()
                await report_gateway_error(
                    send, None if replace_mode else thinking, fb_error.user_message
                )
                return
            provider, model, key = fb_provider, fb_model, fb_key
            route_state = fb_route_state
            try:
                await db.execute(
                    "INSERT INTO users(user_id, provider, model, created_at) "
                    "VALUES(?,?,?,?) "
                    "ON CONFLICT(user_id) DO UPDATE SET "
                    "provider=excluded.provider, model=excluded.model",
                    (user_id, provider, model, int(time.time())),
                )
            except Exception:  # noqa: BLE001 - answer already delivered
                log.warning("failed to persist provider fallback for user %s", user_id)
        else:
            await record_usage_batch(user_id, attempt_usage, budget_reservation)
            if added_user:
                await history.pop_last(user_id, scope, "user")
            if loading_stop is not None:
                loading_stop.set()
                await loading_task
            await cleanup_staging()
            if replace_mode:
                await restore_replacement_view()
            await report_gateway_error(
                send, None if replace_mode else thinking, e.user_message
            )
            return

    if stop.is_set():
        attempt_usage.append({
            "provider": provider,
            "model": model,
            "usage": usage,
            "status": "cancelled",
            "request_source": route_state.get("request_source", setup.get("request_source", "personal_byok")),
        })
        await record_usage_batch(user_id, attempt_usage, budget_reservation)
        if loading_stop is not None:
            loading_stop.set()
            await loading_task
        await cleanup_staging()
        if replace_mode:
            await restore_replacement_view()
        return

    assistant_history_id = None
    if not one_shot and not replace_mode:
        assistant_history_id = await history.add(user_id, scope, "assistant", text or "(empty)")
    usage = limits.complete_usage(usage, msgs, text)
    attempt_usage.append({
        "provider": provider,
        "model": model,
        "usage": usage,
        "status": "success",
        "latency_ms": int((time.monotonic() - t0) * 1000),
        "request_source": route_state.get("request_source", setup.get("request_source", "personal_byok")),
    })
    await record_usage_batch(user_id, attempt_usage, budget_reservation)

    if last is not thinking:
        try:
            await thinking.edit(
                view=None
            )  # multi-part answer: clear the Stop button from the parent
        except discord.HTTPException:
            pass
    if replace_mode:
        # Replace the existing public response after the new text is ready.
        footer_text = routed_footer()
        chunks = splitter.split_message(text or "(empty)", max(100, LIMIT - len(footer_text)))
        published = []
        try:
            await replace_message.edit(
                content=chunks[0] if len(chunks) > 1 else chunks[0] + footer_text,
                view=None,
            )
            last = replace_message
            if len(chunks) > 1:
                for chunk in chunks[1:-1]:
                    last = await send(chunk)
                    published.append(last)
                last = await send(chunks[-1] + footer_text)
                published.append(last)
            view = ReplyView(
                bot, user_id, scope, delete_only=one_shot, msg_id=0 if one_shot else last.id
            )
            await last.edit(view=view)
            if not one_shot:
                replaced = await history.replace_assistant(
                    user_id, scope, target_history_id, text or "(empty)"
                )
                if not replaced:
                    raise RuntimeError("Conversation history changed during replacement")
                await record_answer_meta(
                    last.id, user_id, provider, model, target_history_id,
                    [replace_message.id] + [message.id for message in published],
                )
            for old_message in reversed(replace_old_messages):
                try:
                    await old_message.delete()
                    await db.execute("DELETE FROM answer_meta WHERE message_id=?", (old_message.id,))
                except discord.HTTPException:
                    try:
                        await old_message.edit(
                            content="(This answer was replaced; see the updated response.)", view=None
                        )
                    except discord.HTTPException:
                        log.warning("could not remove an old continuation message after replacement")
        except (discord.HTTPException, RuntimeError):
            log.exception("Could not complete a reply replacement safely")
            for message in reversed(published):
                try:
                    await message.delete()
                except discord.HTTPException:
                    pass
            try:
                await replace_message.edit(content=previous_content, view=None)
            except discord.HTTPException:
                pass
            await restore_replacement_view()
        await cleanup_staging()
    else:
        if not one_shot:
            await record_answer_meta(
                last.id, user_id, provider, model, assistant_history_id,
                [message.id for message in answer_messages] or [last.id],
            )
        view = ReplyView(
            bot, user_id, scope, delete_only=one_shot, msg_id=0 if one_shot else last.id
        )
        try:
            await last.edit(view=view)
        except discord.HTTPException:
            pass


async def simple_reply(bot, user_id, scope, user_text, system) -> str:
    """Non-streaming reply with history. Used by character mode (webhooks cannot stream-edit well)."""
    blocked = await limits.check(user_id)
    if blocked:
        raise UserError(blocked)
    guild_id = None
    if scope.startswith("char:"):
        parts = scope.split(":")
        if len(parts) > 1 and parts[1].isdigit():
            channel = bot.get_channel(int(parts[1]))
            guild_id = getattr(channel, "guild_id", None)
    from core import models
    setup = await load_setup(user_id, guild_id, models.infer_task_hint(user_text))
    await history.add(user_id, scope, "user", user_text)
    msgs = [{"role": "system", "content": system}] + await history.recent(
        user_id, scope, config.HISTORY_LIMIT
    )
    max_output_tokens, budget_reservation = await limits.reserve_personal_budget(user_id, msgs)
    if max_output_tokens <= 0 or not budget_reservation:
        await history.pop_last(user_id, scope, "user")
        raise UserError(
            "Your remaining daily or monthly token budget cannot cover this prompt. "
            "Use /budget to review your limit or try again after it resets."
        )
    route_state = {"provider": setup["provider"], "model": setup["model"]}
    try:
        routes = [{
            "provider": setup["provider"],
            "model": setup["model"],
            "keys": await load_keys(user_id, setup["provider"], setup["key"]) if setup["provider"] in gateway.PROVIDERS else [setup["key"]],
            "billing_mode": setup.get("billing_mode", "free"),
            "request_source": setup.get("request_source", "personal_byok"),
            "user_id": user_id,
            "max_tokens": max_output_tokens,
        }] + setup.get("fallbacks", [])
        for route in routes:
            route["max_tokens"] = max_output_tokens
        parts, usage = [], None
        async with bot.sem:
            async for event in stream_chat_chain(
                bot.http_session, routes, msgs, route_state
            ):
                if event.kind == "delta":
                    parts.append(event.text)
                elif event.kind == "usage":
                    usage = event.usage
        text = "".join(parts)
    except gateway.GatewayError as e:
        await history.pop_last(user_id, scope, "user")
        await record_usage(
            user_id,
            route_state["provider"],
            route_state["model"],
            None,
            "failed",
            error_status=e.status,
            request_source=route_state.get("request_source", setup.get("request_source", "personal_byok")),
            reservation_id=budget_reservation,
        )
        raise
    text = text.strip() or icons.custom("dots", "…")
    await history.add(user_id, scope, "assistant", text)
    usage = limits.complete_usage(usage, msgs, text)
    await record_usage(
        user_id, route_state["provider"], route_state["model"], usage, "success",
        request_source=route_state.get("request_source", setup.get("request_source", "personal_byok")),
        reservation_id=budget_reservation,
    )
    return text


# ---------- buttons under replies ----------
#
# Regenerate / Shorter / Continue / Delete / rating / Stop are DynamicItems:
# the action, owner ID and scope live in the custom_id (for example
# ashen:regen:<owner>:<scope>), so they keep working after a restart and
# outside the 10-minute window (guide A3). They are registered once in
# main.AshenBot.setup_hook. custom_id is limited to 100 characters by Discord.

PREFIX = "ashen"


class _OwnerCheck:
    """Shared owner check: the encoded owner ID must equal the clicker."""

    owner: int

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner:
            await interaction.response.send_message(
                "These buttons belong to the person who asked.", ephemeral=True
            )
            return False
        return True


class RegenBtn(
    _OwnerCheck,
    discord.ui.DynamicItem[discord.ui.Button],
    template=rf"{PREFIX}:regen:(?P<owner>\d+):(?P<scope>.*)",
):
    def __init__(self, owner: int, scope: str):
        """__init__ command."""
        super().__init__(
            discord.ui.Button(
                label="Regenerate",
                emoji=icons.emoji("refresh", "🔄"),
                style=discord.ButtonStyle.secondary,
                custom_id=f"{PREFIX}:regen:{owner}:{scope}",
            )
        )
        self.owner, self.scope = owner, scope

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["owner"]), match["scope"])

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer()
        messages = await resolve_replacement_messages(interaction)
        if not messages:
            await interaction.followup.send(
                "I couldn't safely locate every part of that answer. Nothing was changed.",
                ephemeral=True,
            )
            return
        await answer(
            interaction.client,
            self.owner,
            self.scope,
            followup_sender(interaction),
            regenerate=True,
            replace_message=interaction.message,
            replace_messages=messages,
            edit_mode="regenerate",
        )


class ShorterBtn(
    _OwnerCheck,
    discord.ui.DynamicItem[discord.ui.Button],
    template=rf"{PREFIX}:shorter:(?P<owner>\d+):(?P<scope>.*)",
):
    def __init__(self, owner: int, scope: str):
        """__init__ command."""
        super().__init__(
            discord.ui.Button(
                label="Shorter",
                emoji=icons.emoji("shorter", "✂️"),
                style=discord.ButtonStyle.secondary,
                custom_id=f"{PREFIX}:shorter:{owner}:{scope}",
            )
        )
        self.owner, self.scope = owner, scope

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["owner"]), match["scope"])

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer()
        messages = await resolve_replacement_messages(interaction)
        if not messages:
            await interaction.followup.send(
                "I couldn't safely locate every part of that answer. Nothing was changed.",
                ephemeral=True,
            )
            return
        await answer(
            interaction.client,
            self.owner,
            self.scope,
            followup_sender(interaction),
            user_text=(
                "Rewrite the previous answer as a concise replacement. Keep the essential "
                "information, remove repetition, and keep the entire answer under 1,500 "
                "characters so it fits in one Discord message. Return only the rewritten answer."
            ),
            replace_message=interaction.message,
            replace_messages=messages,
            edit_mode="shorter",
        )


class MoreBtn(
    _OwnerCheck,
    discord.ui.DynamicItem[discord.ui.Button],
    template=rf"{PREFIX}:more:(?P<owner>\d+):(?P<scope>.*)",
):
    def __init__(self, owner: int, scope: str):
        """__init__ command."""
        super().__init__(
            discord.ui.Button(
                label="Continue",
                emoji=icons.emoji("plus", "➕"),
                style=discord.ButtonStyle.secondary,
                custom_id=f"{PREFIX}:more:{owner}:{scope}",
            )
        )
        self.owner, self.scope = owner, scope

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["owner"]), match["scope"])

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer()
        await answer(
            interaction.client,
            self.owner,
            self.scope,
            followup_sender(interaction),
            user_text="Please continue from where you stopped.",
        )


class DeleteBtn(
    _OwnerCheck,
    discord.ui.DynamicItem[discord.ui.Button],
    template=rf"{PREFIX}:del:(?P<owner>\d+):(?P<scope>.*)",
):
    def __init__(self, owner: int, scope: str):
        """__init__ command."""
        super().__init__(
            discord.ui.Button(
                label="Delete",
                emoji=icons.emoji("trash", "🗑️"),
                style=discord.ButtonStyle.danger,
                custom_id=f"{PREFIX}:del:{owner}:{scope}",
            )
        )
        self.owner, self.scope = owner, scope

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["owner"]), match["scope"])

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer()
        try:
            await interaction.message.delete()
        except discord.HTTPException:
            try:
                await interaction.edit_original_response(
                    content=icons.custom("trash", "🗑️") + " Removed.",
                    embed=None,
                    view=None,
                )
            except discord.HTTPException:
                pass


async def _record_rating_interaction(
    interaction: discord.Interaction, user_id: int, message_id: int, rating: int
) -> None:
    """Acknowledge a rating click before touching SQLite, then report privately."""
    await interaction.response.defer()
    try:
        result = await record_rating(user_id, message_id, rating)
    except Exception:  # noqa: BLE001 - do not expose database internals to Discord
        log.exception("Failed to persist an answer rating")
        await interaction.followup.send(
            "I couldn't save that rating. Please try again.", ephemeral=True
        )
        return
    if not result:
        await interaction.followup.send(
            "I can't tell which model wrote that message anymore.", ephemeral=True
        )
        return
    provider, model = result
    marker = icons.custom("check", "👍") if rating > 0 else icons.custom("x", "👎")
    await interaction.followup.send(
        marker
        + f" Rated **{provider_branding.provider_label(provider)} / {model}** "
        + icons.custom("bullet", "—")
        + " see it in `/usage`.",
        ephemeral=True,
    )


class RateUpBtn(
    _OwnerCheck,
    discord.ui.DynamicItem[discord.ui.Button],
    template=rf"{PREFIX}:up:(?P<owner>\d+):(?P<msg>\d+)",
):
    def __init__(self, owner: int, msg_id: int):
        """__init__ command."""
        super().__init__(
            discord.ui.Button(
                label="Good",
                emoji=icons.emoji("check", "👍"),
                style=discord.ButtonStyle.success,
                custom_id=f"{PREFIX}:up:{owner}:{msg_id}",
            )
        )
        self.owner, self.owner_msg = owner, msg_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["owner"]), int(match["msg"]))

    async def callback(self, interaction: discord.Interaction):
        await _record_rating_interaction(
            interaction, self.owner, self.owner_msg, 1
        )


class RateDownBtn(
    _OwnerCheck,
    discord.ui.DynamicItem[discord.ui.Button],
    template=rf"{PREFIX}:down:(?P<owner>\d+):(?P<msg>\d+)",
):
    def __init__(self, owner: int, msg_id: int):
        """__init__ command."""
        super().__init__(
            discord.ui.Button(
                label="Bad",
                emoji=icons.emoji("x", "👎"),
                style=discord.ButtonStyle.danger,
                custom_id=f"{PREFIX}:down:{owner}:{msg_id}",
            )
        )
        self.owner, self.owner_msg = owner, msg_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["owner"]), int(match["msg"]))

    async def callback(self, interaction: discord.Interaction):
        await _record_rating_interaction(
            interaction, self.owner, self.owner_msg, -1
        )


class StopBtn(
    _OwnerCheck,
    discord.ui.DynamicItem[discord.ui.Button],
    template=rf"{PREFIX}:stop:(?P<owner>\d+)",
):
    def __init__(self, owner: int):
        """__init__ command."""
        super().__init__(
            discord.ui.Button(
                label="Stop",
                emoji=icons.emoji("stop", "⏹️"),
                style=discord.ButtonStyle.danger,
                custom_id=f"{PREFIX}:stop:{owner}",
            )
        )
        self.owner = owner

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["owner"]))

    async def callback(self, interaction: discord.Interaction):
        ev = interaction.client.stops.get(self.owner)
        if ev is None:
            await interaction.response.send_message(
                icons.custom("stop", "⏹️") + " That answer already finished.",
                ephemeral=True,
            )
            return
        ev.set()
        await interaction.response.send_message(
            icons.custom("stop", "⏹️") + " Stopping this response…",
            ephemeral=True,
        )


class StopView(discord.ui.View):
    """The live Stop button shown under an answer while it is streaming."""

    def __init__(self, owner_id: int):
        """__init__ command."""
        super().__init__(timeout=None)
        self.add_item(StopBtn(owner_id))


class ReplyView(discord.ui.View):
    def __init__(
        self, bot, owner_id: int, scope: str, delete_only: bool = False, msg_id: int = 0
    ):
        """__init__ command."""
        super().__init__(
            timeout=None
        )  # persistent: buttons survive restarts (guide A3)
        self.bot, self.owner_id, self.scope = bot, owner_id, scope
        if not delete_only:
            self.add_item(RegenBtn(owner_id, scope))
            self.add_item(ShorterBtn(owner_id, scope))
            self.add_item(MoreBtn(owner_id, scope))
            if msg_id:
                self.add_item(RateUpBtn(owner_id, msg_id))
                self.add_item(RateDownBtn(owner_id, msg_id))
        self.add_item(DeleteBtn(owner_id, scope))
