"""Talks to AI providers.

Mode 1 (default): through Bifrost at BIFROST_URL. The user's key is sent per request
  (x-bf-direct-key: true) and bypasses Bifrost's registered provider-key pool.
Mode 2 (BIFROST_URL empty): "direct mode", calls the provider itself. Fallback if Bifrost
  will not run on your device.
"""

import asyncio
import json
import logging

import aiohttp

from . import config
from . import db, models
from .sse import AnthropicParser, parse_openai_line

log = logging.getLogger("ashen.gateway")

# Verify these against each provider's current docs before relying on them.
OPENAI_COMPAT = {
    "openai": "https://api.openai.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "mistral": "https://api.mistral.ai/v1",
    "together": "https://api.together.xyz/v1",
    "cerebras": "https://api.cerebras.ai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
}
PROVIDERS = list(OPENAI_COMPAT) + ["anthropic"]
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"


class GatewayError(Exception):
    """user_message is safe to show in Discord. It never contains keys or raw provider bodies."""

    def __init__(self, user_message: str, status: int | None = None):
        super().__init__(user_message)
        self.user_message = user_message
        self.status = status


def _bifrost_error_type(body: str) -> str | None:
    """Extract a known Bifrost governance error type without trusting arbitrary text."""
    try:
        payload = json.loads(body)
    except (TypeError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    error = payload.get("error")
    candidates = [
        payload.get("type"),
        error.get("type") if isinstance(error, dict) else None,
        payload.get("code"),
        error.get("code") if isinstance(error, dict) else None,
    ]
    known = {
        "virtual_key_required",
        "invalid_virtual_key",
        "virtual_key_inactive",
        "virtual_key_expired",
        "access_blocked",
        "provider_blocked",
        "model_blocked",
        "key_blocked",
        "team_blocked",
        "customer_blocked",
        "budget_exceeded",
        "rate_limited",
        "request_limited",
        "token_limited",
    }
    return next((value for value in candidates if isinstance(value, str) and value.lower() in known), None)


def _is_bifrost_error(body: str) -> bool:
    """Recognize explicit Bifrost markers and documented governance error types."""
    try:
        payload = json.loads(body)
    except (TypeError, ValueError):
        return False
    if not isinstance(payload, dict):
        return False
    if payload.get("is_bifrost_error") is True:
        return True
    error = payload.get("error")
    return (
        isinstance(error, dict) and error.get("is_bifrost_error") is True
    ) or _bifrost_error_type(body) is not None


def _explain(status: int, provider: str = "the provider", body: str = "") -> str:
    """User-safe explanation with a concrete next step, no raw response bodies."""
    if status in (401, 403):
        bifrost_type = _bifrost_error_type(body)
        if bifrost_type in {"provider_blocked", "model_blocked", "access_blocked", "key_blocked", "team_blocked", "customer_blocked"}:
            return (
                "AshenAI’s Bifrost gateway denied access to this provider or model. "
                "The bot owner needs to check the virtual key’s provider/model permissions "
                "and team/customer access in Bifrost. Your provider key may be valid."
            )
        if bifrost_type in {"virtual_key_required", "invalid_virtual_key", "virtual_key_inactive", "virtual_key_expired"}:
            return (
                "AshenAI’s Bifrost gateway rejected its runtime virtual key. "
                "The bot owner needs to verify BIFROST_VIRTUAL_KEY matches an active key in Bifrost."
            )
        if bifrost_type in {"budget_exceeded", "rate_limited", "request_limited", "token_limited"}:
            return (
                "AshenAI’s Bifrost gateway limit was reached for this virtual key. "
                "The bot owner needs to review its Bifrost budget and rate limits."
            )
        if _is_bifrost_error(body):
            return (
                "AshenAI’s Bifrost gateway rejected the request authentication. "
                "The bot owner needs to check the Bifrost virtual key and direct-key settings."
            )
        if provider == "openrouter":
            return (
                "OpenRouter rejected the credential AshenAI sent. If you connected "
                "with OAuth, reconnect using `/setup` → OpenRouter → Connect with OAuth. "
                "If you use a pasted key, replace it there. Never share your key in chat."
            )
        return (
            f"{provider} rejected the credential AshenAI sent. Check that provider's "
            "connection in `/setup`; never share your key in chat."
        )
    if status == 402:
        return "The provider says your account has no credit or billing. Check your provider dashboard."
    if status == 404:
        return "Model not found for this provider. Check the name with `/model`."
    if status == 429:
        return "Rate limit or quota reached on your provider account. Wait a bit or check your plan."
    if status == 400:
        detail = body.lower()
        if "failed to get config for provider" in detail or "provider config" in detail and "not found" in detail:
            return (
                f"AshenAI’s AI gateway is missing its {provider} provider registration. "
                "The bot owner needs to repair the gateway configuration."
            )
        if "model" in detail and ("not found" in detail or "does not exist" in detail):
            return "That model is not available through this provider. Check `/model`."
        return f"{provider} rejected the request. Check the selected model and try again."
    if status == 503:
        return (
            f"{provider} is temporarily overloaded (HTTP 503). Try again in a moment, "
            "or switch models with `/model`."
        )
    if status == 502:
        return "The provider gateway is temporarily unavailable (HTTP 502). Try again shortly."
    if status == 504:
        return (
            "The provider gateway did not answer in time (HTTP 504). Try again shortly."
        )
    if status >= 500:
        return f"{provider} had a server error (HTTP {status}). Try again soon."
    return f"Unexpected response from the provider (HTTP {status})."


def _redact(text: str, secret: str) -> str:
    return text.replace(secret, "[redacted]") if secret else text


def _stream_options_unsupported(body: str) -> bool:
    """Retry without stream_options only when the upstream explicitly rejects it."""
    detail = body.lower()
    if "stream_options" not in detail:
        return False
    return any(
        marker in detail
        for marker in (
            "unsupported", "not supported", "unrecognized", "unknown parameter",
            "unexpected field", "extra inputs are not permitted",
            "additional properties",
        )
    )


def _openai_target(provider: str, model: str, api_key: str):
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    if provider == "starter":
        if not config.STARTER_URL:
            raise GatewayError(
                "The starter service is not set up. Add your own key with /setup."
            )
        # The operator's key is used here, never the user's BYOK key.
        return (
            f"{config.STARTER_URL}/v1/chat/completions",
            model or config.STARTER_MODEL or "auto",
            {
                "Authorization": f"Bearer {config.STARTER_KEY}",
                "Content-Type": "application/json",
            },
        )
    if config.BIFROST_URL:
        # Bifrost separates governance from provider credentials:
        # - x-bf-vk carries AshenAI's dedicated virtual key.
        # - Authorization carries only the selected user's provider key.
        # Bifrost must allow direct keys and require a virtual key. Its separate
        # HTTP auth check must be disabled on inference routes so it does not
        # interpret the provider Authorization header as dashboard credentials.
        if not config.BIFROST_VIRTUAL_KEY:
            raise GatewayError(
                "The Bifrost gateway is missing its virtual key. Ask the bot owner to configure BIFROST_VIRTUAL_KEY."
            )
        headers["x-bf-direct-key"] = "true"
        headers["x-bf-vk"] = config.BIFROST_VIRTUAL_KEY
        return (
            f"{config.BIFROST_URL}/v1/chat/completions",
            f"{provider}/{model}",
            headers,
        )
    base = OPENAI_COMPAT.get(provider)
    if not base:
        raise GatewayError(
            "This provider needs the Bifrost gateway. Set BIFROST_URL or use another provider."
        )
    return f"{base}/chat/completions", model, headers


async def _lines(resp):
    async for raw in resp.content:
        yield raw.decode("utf-8", "ignore")


# --- Model Catalog ---


async def fetch_model_catalog(
    session: aiohttp.ClientSession, provider: str | None = None
) -> dict[str, list[str]]:
    """Fetch and group OpenRouter's live model catalog.

    OpenRouter returns a {"data": [...]} envelope; model publishers are
    inferred from each model ID's first path segment (for example,
    "anthropic/claude-..." or "openai/gpt-...").
    """
    if not config.OPENROUTER_API_KEY:
        return {}
    try:
        timeout = aiohttp.ClientTimeout(total=30)
        async with session.get(
            "https://openrouter.ai/api/v1/models",
            headers={
                "Authorization": f"Bearer {config.OPENROUTER_API_KEY}",
                "Content-Type": "application/json",
            },
            timeout=timeout,
        ) as resp:
            if resp.status != 200:
                return {}
            payload = await resp.json()
            entries = payload.get("data", []) if isinstance(payload, dict) else []
            if not isinstance(entries, list):
                return {}

            catalog: dict[str, list[str]] = {}
            for model_info in entries:
                if not isinstance(model_info, dict):
                    continue
                model_id = model_info.get("id")
                if not isinstance(model_id, str) or not model_id.strip():
                    continue
                model_id = model_id.strip()
                publisher = model_id.split("/", 1)[0] if "/" in model_id else "openrouter"
                models_for_publisher = catalog.setdefault(publisher, [])
                if model_id not in models_for_publisher:
                    models_for_publisher.append(model_id)

            if provider:
                return {provider: catalog.get(provider, [])}
            return catalog
    except Exception as e:
        log.warning("Failed to fetch model catalog: %s", type(e).__name__)
        return {}


async def stream_chat(
    session: aiohttp.ClientSession,
    provider: str,
    model: str,
    api_key: str,
    messages: list,
):
    """Async generator of ("delta", text) and ("usage", (in, out)) events."""
    # Free-only mode: never send a paid OpenRouter model. Auto-switch to the
    # free route instead of failing, so OAuth/global users stay on free models.
    if (
        config.OPENROUTER_FREE_ONLY
        and provider == "openrouter"
        and not models.is_free_model(provider, model)
    ):
        free_model = models.default_free_model(provider) or "openrouter/free"
        log.warning(
            "provider=openrouter model=%s is not free; switching to %s",
            model,
            free_model,
        )
        model = free_model
    timeout = aiohttp.ClientTimeout(
        total=None, sock_connect=15, sock_read=config.REQUEST_TIMEOUT
    )
    try:
        if provider == "anthropic":
            async for ev in _stream_anthropic(
                session, model, api_key, messages, timeout
            ):
                yield ev
            return

        # Try the selected model first, then the provider's free models when
        # the selected one is out of quota / overloaded. Retrying is only done
        # for a non-200 response before any streamed output has been yielded.
        candidates = models.free_candidates(provider, model)
        last_status: int | None = None
        for candidate in candidates:
            url, body_model, headers = _openai_target(provider, candidate, api_key)
            for include_usage in (True, False):
                payload = {"model": body_model, "messages": messages, "stream": True}
                if include_usage:
                    payload["stream_options"] = {"include_usage": True}
                async with session.post(
                    url, json=payload, headers=headers, timeout=timeout
                ) as resp:
                    if resp.status != 200:
                        raw_body = await resp.text()
                        if (
                            resp.status == 400
                            and include_usage
                            and _stream_options_unsupported(raw_body)
                        ):
                            log.debug(
                                "provider=%s model=%s rejected stream_options; retrying without it",
                                provider,
                                candidate,
                            )
                            continue
                        # Preserve the complete redacted response for JSON error
                        # classification. Only the log preview is truncated.
                        safe_body = _redact(raw_body, api_key)
                        log.warning(
                            "provider=%s model=%s status=%s body=%s",
                            provider,
                            candidate,
                            resp.status,
                            safe_body[:300],
                        )
                        last_status = resp.status
                        if resp.status in (402, 429, 503):
                            break  # try the next eligible candidate for the same credential
                        raise GatewayError(
                            _explain(resp.status, provider, safe_body), resp.status
                        )
                    async for line in _lines(resp):
                        for kind, val in parse_openai_line(line):
                            if kind == "error":
                                raise GatewayError(
                                    "The provider reported an error while answering."
                                )
                            if kind in ("delta", "usage"):
                                yield kind, val
                    return
        raise GatewayError(_explain(last_status or 503, provider), last_status or 503)
    except asyncio.TimeoutError:
        log.warning("provider=%s model=%s request timed out", provider, model)
        raise GatewayError("The provider took too long to answer. Try again.")
    except aiohttp.ClientConnectorError:
        where = "the Bifrost gateway" if config.BIFROST_URL else "the provider"
        log.error("cannot connect to %s", where)
        raise GatewayError(
            f"Could not reach {where}. If this keeps happening, tell the bot owner."
        )
    except aiohttp.ClientError as exc:
        log.warning(
            "provider=%s model=%s network error: %s",
            provider,
            model,
            type(exc).__name__,
        )
        raise GatewayError(
            "Network error while talking to the AI service. Try again."
        ) from exc


def _anthropic_target(model: str, api_key: str):
    """Build the native Anthropic Messages API target, directly or through Bifrost."""
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    if config.BIFROST_URL:
        if not config.BIFROST_VIRTUAL_KEY:
            raise GatewayError(
                "The Bifrost gateway is missing its virtual key. Ask the bot owner to configure BIFROST_VIRTUAL_KEY."
            )
        headers["x-bf-direct-key"] = "true"
        headers["x-bf-vk"] = config.BIFROST_VIRTUAL_KEY
        return f"{config.BIFROST_URL}/anthropic/v1/messages", model, headers
    return ANTHROPIC_URL, model, headers


def _anthropic_system(messages: list) -> str:
    """Combine Anthropic system messages with actual line breaks."""
    return "\n".join(m["content"] for m in messages if m["role"] == "system")


async def _stream_anthropic(session, model, api_key, messages, timeout):
    system = _anthropic_system(messages)
    turns = [m for m in messages if m["role"] != "system"]
    url, body_model, headers = _anthropic_target(model, api_key)
    payload = {"model": body_model, "max_tokens": 2048, "messages": turns, "stream": True}
    if system:
        payload["system"] = system
    parser = AnthropicParser()
    async with session.post(
        url, json=payload, headers=headers, timeout=timeout
    ) as resp:
        if resp.status != 200:
            # Keep the full redacted response for classification; truncate logs only.
            safe_body = _redact(await resp.text(), api_key)
            log.warning(
                "provider=anthropic status=%s body=%s", resp.status, safe_body[:300]
            )
            raise GatewayError(
                _explain(resp.status, "anthropic", safe_body), resp.status
            )
        async for line in _lines(resp):
            for kind, val in parser.feed(line):
                if kind == "error":
                    raise GatewayError(
                        "The provider reported an error while answering."
                    )
                if kind in ("delta", "usage"):
                    yield kind, val


async def complete(session, provider: str, model: str, api_key: str, messages: list):
    """Non-streaming convenience: returns (full_text, usage_or_None)."""
    parts, usage = [], None
    async for kind, val in stream_chat(session, provider, model, api_key, messages):
        if kind == "delta":
            parts.append(val)
        else:
            usage = val
    return "".join(parts), usage


# --- Centralized Provider Resolution ---


async def _get_user_provider_async(user_id: int):
    """Async version that uses db.fetchone()."""
    row = await db.fetchone(
        "SELECT provider, model FROM users WHERE user_id=?",
        (user_id,),
    )
    if not row:
        return None, None
    return row["provider"], row["model"]


async def resolve_provider(user_id: int, guild_id: int | None = None):
    """
    Resolve which AI provider/model to use.

    Priority:
    1. The user's explicitly selected provider + model.
    2. The user's selected provider with its default free model.
    3. The global OpenRouter free route.

    Important: a configured user's failed/invalid personal key must NOT
    silently fall back to the global key. Personal provider selection must
    continue working. All AI features must use this resolver.
    """
    personal_provider, personal_model = await _get_user_provider_async(user_id)

    if personal_provider and personal_model:
        if (
            personal_provider == "openrouter"
            and config.OPENROUTER_FREE_ONLY
            and not models.is_free_model(personal_provider, personal_model)
        ):
            return personal_provider, (
                models.default_free_model(personal_provider) or "openrouter/free"
            )
        return personal_provider, personal_model

    if personal_provider:
        free_model = models.default_free_model(personal_provider)
        if free_model:
            return personal_provider, free_model

    # No usable personal provider/model: use the global free route.
    from . import config as cfg

    return cfg.OPENROUTER_DEFAULT_PROVIDER, cfg.OPENROUTER_DEFAULT_MODEL
