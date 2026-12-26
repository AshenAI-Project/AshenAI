"""AshenAI's built-in AI gateway. All provider traffic is routed directly from this in-process engine; no external gateway is required."""

import asyncio
import hashlib
import json
import logging
import math
import time
from email.utils import parsedate_to_datetime

import aiohttp

from . import config
from . import db, models, vault
from .sse import AnthropicParser, parse_openai_line
from .llm_adapters import (OPENAI_COMPAT_BASES, ANTHROPIC_MESSAGES_URL, NATIVE_ADAPTER_IDS, build_chat_target)

log = logging.getLogger("ashen.gateway")

# Compatibility exports retained for existing callers; registry is authoritative.
OPENAI_COMPAT = dict(OPENAI_COMPAT_BASES)
PROVIDERS = list(OPENAI_COMPAT) + ["anthropic", "cloudflare"]
# This semaphore is deliberately separate from the bot-wide semaphore: personal
# BYOK requests must never consume shared-route concurrency slots.
_GLOBAL_ROUTE_SEMAPHORE = asyncio.Semaphore(max(1, config.OPENROUTER_GLOBAL_CONCURRENT))
ANTHROPIC_URL = ANTHROPIC_MESSAGES_URL


class GatewayError(Exception):
    """Safe provider failure plus selected, non-secret quota response metadata."""

    def __init__(self, user_message: str, status: int | None = None, quota: dict | None = None):
        super().__init__(user_message)
        self.user_message = user_message
        self.status = status
        self.quota = quota if isinstance(quota, dict) else {}


def _quota_response_metadata(headers) -> dict:
    """Extract recognized quota and Retry-After headers; never persist arbitrary headers."""
    import re
    source = {str(key).lower(): str(value).strip() for key, value in headers.items()}
    aliases = {
        "requestsLimit": ("x-ratelimit-limit-requests", "ratelimit-limit-requests", "anthropic-ratelimit-requests-limit"),
        "requestsRemaining": ("x-ratelimit-remaining-requests", "ratelimit-remaining-requests", "anthropic-ratelimit-requests-remaining"),
        "requestsReset": ("x-ratelimit-reset-requests", "ratelimit-reset-requests", "anthropic-ratelimit-requests-reset"),
        "tokensLimit": ("x-ratelimit-limit-tokens", "ratelimit-limit-tokens", "anthropic-ratelimit-tokens-limit"),
        "tokensRemaining": ("x-ratelimit-remaining-tokens", "ratelimit-remaining-tokens", "anthropic-ratelimit-tokens-remaining"),
        "tokensReset": ("x-ratelimit-reset-tokens", "ratelimit-reset-tokens", "anthropic-ratelimit-tokens-reset"),
    }
    result = {}
    for field, names in aliases.items():
        for name in names:
            value = source.get(name)
            if value and len(value) <= 64 and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
                result[field] = value
                break
    retry = source.get("retry-after")
    if retry and len(retry) <= 128:
        retry_seconds = None
        if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", retry):
            try:
                retry_seconds = int(math.ceil(float(retry)))
            except OverflowError:
                retry_seconds = 86400
        else:
            try:
                retry_date = parsedate_to_datetime(retry)
                retry_seconds = int(math.ceil(retry_date.timestamp() - time.time()))
            except (TypeError, ValueError, OverflowError):
                retry_seconds = None
        if retry_seconds is not None:
            result["retryAfterSeconds"] = min(86400, max(0, retry_seconds))
    return result


def _failure_kind(status: int | None) -> str:
    return {
        401: "invalid_credential", 402: "billing_or_quota_exhausted",
        403: "permission_denied", 408: "timeout", 429: "rate_limited",
        500: "provider_error", 502: "upstream_error", 503: "provider_unavailable",
        504: "upstream_timeout",
    }.get(status, "unknown")


def _retry_failure(status: int | None, *, scope: str, emitted: bool = False) -> bool:
    """Classify retry safety before switching a credential or provider.

    Credential retries deliberately exclude 403: changing API keys rarely fixes
    account/model permission, and repeated attempts can amplify provider abuse
    protection. Cross-provider routing may continue after a 403 because the next
    route is a different provider/account. No retry is allowed after output.
    """
    if emitted or status is None:
        return False
    if status in (401, 402, 408, 429, 500, 502, 503, 504):
        return True
    return scope == "provider_chain" and status == 403


def _model_not_found_response(body: str) -> bool:
    """Recognize only explicit model-availability errors, not arbitrary 400s."""
    detail = str(body or "").lower()
    return "model" in detail and any(
        marker in detail for marker in ("not found", "does not exist", "unknown model", "unavailable")
    )


def _explain(status: int, provider: str = "the provider", body: str = "") -> str:
    """Return a provider-safe explanation without exposing raw upstream data."""
    if status in (401, 403):
        if provider == "openrouter":
            return "OpenRouter rejected the credential AshenAI sent. Reconnect through /setup → OpenRouter → Connect with OAuth, or replace your pasted key. Never share your key in chat."
        return f"{provider} rejected the credential AshenAI sent. Check its connection in /setup; never share your key in chat."
    if status == 402: return "The provider account has no credit or billing. Check your provider dashboard."
    if status == 404: return "Model not found for this provider. Check the name with /model."
    if status == 429: return "The provider rate limit or quota was reached. AshenAI will try an eligible fallback."
    if status == 400:
        detail = body.lower()
        if "model" in detail and ("not found" in detail or "does not exist" in detail): return "That model is not available through this provider. Check /model."
        return f"{provider} rejected the request. Check the selected model and try again."
    if status == 408: return f"{provider} timed out. AshenAI gateway will try an eligible fallback."
    if status in (502, 503, 504): return f"{provider} is temporarily unavailable or overloaded (HTTP {status}). The AshenAI gateway will try an eligible fallback; use /model to switch if needed."
    if status >= 500: return f"{provider} had a server error (HTTP {status}). Try again soon."
    return f"Unexpected response from the provider (HTTP {status})."

def _redact(text: str, secret: str) -> str:
    if not secret:
        return text
    # Cloudflare BYOK is stored as ACCOUNT_ID|API_TOKEN; redact both parts.
    parts = secret.split("|", 1) if "|" in secret else [secret]
    for part in parts:
        if part:
            text = text.replace(part, "[redacted]")
    return text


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
    """Build a fixed, registered provider target; never accept arbitrary URLs."""
    if provider == "starter":
        if not config.STARTER_URL:
            raise GatewayError("The starter service is not set up. Add your own key with /setup.")
        return (
            f"{config.STARTER_URL}/v1/chat/completions",
            model or config.STARTER_MODEL or "auto",
            {"Authorization": f"Bearer {config.STARTER_KEY}", "Content-Type": "application/json"},
        )
    try:
        return build_chat_target(provider, model, api_key)
    except ValueError as exc:
        raise GatewayError(str(exc)) from exc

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


async def _stream_chat_impl(
    session: aiohttp.ClientSession,
    provider: str,
    model: str,
    api_key: str,
    messages: list,
    billing_mode: str = "free",
    max_tokens: int | None = None,
    free_tier_attested: bool = False,
):
    """Async generator of ("delta", text) and ("usage", (in, out)) events."""
    if (
        billing_mode != "paid"
        and models.free_tier_attestation(provider)
        and not free_tier_attested
    ):
        raise GatewayError(
            "This provider's Free plan has not been confirmed for this account. Reopen /setup and confirm its Free tier.",
            403,
        )
    # The caller's explicit billing mode controls whether paid models are eligible.
    if billing_mode != "paid" and provider in models.FREE_MODELS and not models.is_free_model(provider, model):
        free_model = models.default_free_model(provider)
        if free_model:
            log.warning(
                "provider=%s model=%s is outside the free catalog; switching to %s",
                provider, model, free_model,
            )
            model = free_model
    if (
        billing_mode != "paid"
        and config.OPENROUTER_FREE_ONLY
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
                session, model, api_key, messages, timeout, max_tokens=max_tokens
            ):
                yield ev
            return

        # Try the selected model first, then the provider's free models when
        # the selected one is out of quota / overloaded. Retrying is only done
        # for a non-200 response before any streamed output has been yielded.
        candidates = ([model] if billing_mode == "paid" else models.free_candidates(provider, model))
        last_status: int | None = None
        last_quota: dict = {}
        for candidate in candidates:
            url, body_model, headers = _openai_target(provider, candidate, api_key)
            for include_usage in (True, False):
                payload = {"model": body_model, "messages": messages, "stream": True}
                if max_tokens is not None:
                    payload["max_tokens"] = max(1, int(max_tokens))
                if include_usage:
                    payload["stream_options"] = {"include_usage": True}
                request_kwargs = {"json": payload, "headers": headers, "timeout": timeout}
                async with session.post(url, **request_kwargs) as resp:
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
                        last_quota = _quota_response_metadata(getattr(resp, "headers", {}))
                        if resp.status in (402, 404, 429, 503) or (resp.status == 400 and _model_not_found_response(raw_body)):
                            break  # try the next eligible free model for the same credential
                        raise GatewayError(
                            _explain(resp.status, provider, safe_body), resp.status,
                            last_quota,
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
        raise GatewayError(_explain(last_status or 503, provider), last_status or 503, last_quota)
    except asyncio.TimeoutError:
        log.warning("provider=%s model=%s request timed out", provider, model)
        raise GatewayError("The provider took too long to answer. Try again.", 408)
    except aiohttp.ClientConnectorError:
        where = "the provider"
        log.error("cannot connect to %s", where)
        raise GatewayError(
            f"Could not reach {where}. If this keeps happening, tell the bot owner.", 503
        )
    except aiohttp.ClientError as exc:
        log.warning(
            "provider=%s model=%s network error: %s",
            provider,
            model,
            type(exc).__name__,
        )
        raise GatewayError(
            "Network error while talking to the AI service. Try again.", 503
        ) from exc


def _anthropic_target(model: str, api_key: str):
    """Build a native Anthropic Messages API request."""
    return ANTHROPIC_URL, model, {"x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"}

def _anthropic_system(messages: list) -> str:
    """Combine Anthropic system messages with actual line breaks."""
    return "\n".join(m["content"] for m in messages if m["role"] == "system")


async def _stream_anthropic(session, model, api_key, messages, timeout, max_tokens: int | None = None):
    system = _anthropic_system(messages)
    turns = [m for m in messages if m["role"] != "system"]
    url, body_model, headers = _anthropic_target(model, api_key)
    payload = {
        "model": body_model,
        "max_tokens": max(1, int(max_tokens)) if max_tokens is not None else 2048,
        "messages": turns,
        "stream": True,
    }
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
                _explain(resp.status, "anthropic", safe_body), resp.status,
                _quota_response_metadata(getattr(resp, "headers", {})),
            )
        async for line in _lines(resp):
            for kind, val in parser.feed(line):
                if kind == "error":
                    raise GatewayError(
                        "The provider reported an error while answering."
                    )
                if kind in ("delta", "usage"):
                    yield kind, val


# Per-credential circuit state. Only one-way fingerprints are retained.
_KEY_HEALTH: dict[tuple[str, str], dict] = {}
_HEALTH_DB_LOADED = False
_HEALTH_DB_LOCK = asyncio.Lock()
_CIRCUIT_THRESHOLD = 3
_CIRCUIT_COOLDOWN = 45
_STATUS_COOLDOWNS = {401: 300, 403: 300, 402: 900, 429: 30, 502: 20, 503: 30, 504: 20}

def _key_fingerprint(provider: str, api_key: str) -> tuple[str, str]:
    """Create a stable, purpose-separated keyed fingerprint without storing key material."""
    purpose = f"provider-health:{str(provider).strip().lower()}"
    digest = vault.keyed_mac(api_key, purpose)
    return provider, digest[:20]

def _health_entry(provider: str, api_key: str) -> dict:
    return _KEY_HEALTH.setdefault(_key_fingerprint(provider, api_key), {"provider": provider, "requests": 0, "successes": 0, "failures": 0, "consecutive_failures": 0, "cooldown_until": 0.0, "last_status": None, "last_latency_ms": None, "last_success_at": None})

def _record_health(
    provider: str, api_key: str, success: bool, status: int | None,
    latency_ms: int, quota: dict | None = None,
) -> None:
    entry = _health_entry(provider, api_key)
    entry["requests"] += 1
    entry["last_latency_ms"] = max(0, int(latency_ms))
    entry["last_status"] = None if success else status
    if success:
        entry["successes"] += 1
        entry["consecutive_failures"] = 0
        entry["cooldown_until"] = 0.0
        entry["last_success_at"] = int(time.time())
        return
    entry["failures"] += 1
    entry["consecutive_failures"] += 1
    cooldown = _STATUS_COOLDOWNS.get(status, 10)
    retry_after = (quota or {}).get("retryAfterSeconds")
    if isinstance(retry_after, (int, float)) and 0 <= retry_after <= 86400:
        cooldown = max(cooldown, int(retry_after))
    if entry["consecutive_failures"] >= _CIRCUIT_THRESHOLD:
        cooldown = max(cooldown, _CIRCUIT_COOLDOWN)
    entry["cooldown_until"] = max(entry["cooldown_until"], time.time() + cooldown)

async def ensure_health_loaded() -> None:
    """Restore recent per-key health and cooldowns without loading credential material."""
    global _HEALTH_DB_LOADED
    if _HEALTH_DB_LOADED:
        return
    async with _HEALTH_DB_LOCK:
        if _HEALTH_DB_LOADED:
            return
        try:
            cutoff = int(time.time()) - 30 * 86400
            rows = await db.fetchall(
                """SELECT provider,key_fingerprint,requests,successes,failures,
                          consecutive_failures,cooldown_until,last_status,
                          last_latency_ms,last_success_at
                   FROM provider_key_health WHERE updated_at >= ?""",
                (cutoff,),
            )
            try:
                await db.execute(
                    "DELETE FROM provider_key_health WHERE updated_at < ?",
                    (cutoff,),
                )
            except Exception as exc:  # noqa: BLE001 - cleanup is best-effort
                log.debug("provider health retention cleanup skipped error_type=%s", type(exc).__name__)
            for row in rows:
                provider = str(row["provider"] or "")
                fingerprint = str(row["key_fingerprint"] or "")
                if not provider or len(fingerprint) != 20 or any(
                    char not in "0123456789abcdef" for char in fingerprint.lower()
                ):
                    continue
                _KEY_HEALTH[(provider, fingerprint)] = {
                    "provider": provider,
                    "requests": max(0, int(row["requests"] or 0)),
                    "successes": max(0, int(row["successes"] or 0)),
                    "failures": max(0, int(row["failures"] or 0)),
                    "consecutive_failures": max(0, int(row["consecutive_failures"] or 0)),
                    "cooldown_until": max(0.0, float(row["cooldown_until"] or 0)),
                    "last_status": row["last_status"],
                    "last_latency_ms": row["last_latency_ms"],
                    "last_success_at": row["last_success_at"],
                }
            _HEALTH_DB_LOADED = True
        except Exception as exc:  # noqa: BLE001 - health persistence must never block inference
            log.warning("provider health restore unavailable error_type=%s", type(exc).__name__)


async def persist_health(provider: str, api_key: str) -> None:
    """Persist aggregate observations keyed only by a one-way credential fingerprint."""
    fingerprint = _key_fingerprint(provider, api_key)[1]
    entry = _KEY_HEALTH.get((provider, fingerprint))
    if not entry:
        return
    try:
        await db.execute(
            """INSERT INTO provider_key_health(
                   provider,key_fingerprint,requests,successes,failures,
                   consecutive_failures,cooldown_until,last_status,
                   last_latency_ms,last_success_at,updated_at
               ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(provider,key_fingerprint) DO UPDATE SET
                   requests=excluded.requests,successes=excluded.successes,
                   failures=excluded.failures,
                   consecutive_failures=excluded.consecutive_failures,
                   cooldown_until=excluded.cooldown_until,
                   last_status=excluded.last_status,
                   last_latency_ms=excluded.last_latency_ms,
                   last_success_at=excluded.last_success_at,
                   updated_at=excluded.updated_at""",
            (
                provider, fingerprint, int(entry["requests"]),
                int(entry["successes"]), int(entry["failures"]),
                int(entry["consecutive_failures"]), float(entry["cooldown_until"]),
                entry["last_status"], entry["last_latency_ms"],
                entry["last_success_at"], int(time.time()),
            ),
        )
    except Exception as exc:  # noqa: BLE001 - a telemetry write must not fail an AI request
        log.warning("provider health persistence failed error_type=%s", type(exc).__name__)


def _check_circuit(provider: str, api_key: str) -> None:
    entry = _health_entry(provider, api_key)
    remaining = int(entry["cooldown_until"] - time.time())
    if remaining > 0:
        status = entry.get("last_status") or 503
        raise GatewayError(f"{provider} is cooling down after a recent provider failure. Retry in about {remaining}s.", status)

def health_snapshot() -> dict:
    """Aggregate gateway health without returning keys or fingerprints."""
    providers: dict[str, dict] = {}
    now = time.time()
    for entry in _KEY_HEALTH.values():
        item = providers.setdefault(entry["provider"], {"requests": 0, "successes": 0, "failures": 0, "cooling_keys": 0, "last_status": None, "last_latency_ms": None})
        for field in ("requests", "successes", "failures"): item[field] += int(entry[field])
        if entry["cooldown_until"] > now: item["cooling_keys"] += 1
        if entry["last_status"] is not None: item["last_status"] = entry["last_status"]
        if entry["last_latency_ms"] is not None: item["last_latency_ms"] = entry["last_latency_ms"]
    return {"engine": "ashenai", "ready": True, "providers": providers, "tracked_credentials": len(_KEY_HEALTH)}

def health_for_credentials(credentials: list[tuple]) -> dict:
    """Return per-key and aggregate observations for supplied user credentials.

    Health state reflects the latest condition, not lifetime failure counters:
    a later success clears degraded/cooldown state without erasing history.
    Input entries are (provider, api_key, credential_id); the two-item legacy
    form remains accepted. Secret material and fingerprints are never returned.
    """
    now = time.time()
    providers: dict[str, dict] = {}
    provider_states: dict[str, list[str]] = {}
    per_key: list[dict] = []
    for item in credentials:
        if not isinstance(item, (tuple, list)) or len(item) not in (2, 3):
            continue
        provider, api_key = item[0], item[1]
        credential_id = str(item[2]) if len(item) == 3 else None
        if not isinstance(provider, str) or not isinstance(api_key, str) or not api_key:
            continue
        entry = _KEY_HEALTH.get(_key_fingerprint(provider, api_key))
        item_summary = {
            "provider": provider, "credentialId": credential_id,
            "requests": 0, "successes": 0, "failures": 0,
            "lastLatencyMs": None, "lastStatus": None,
            "lastSuccessAt": None, "coolingDown": False,
            "consecutiveFailures": 0, "cooldownRemainingSeconds": 0,
            "state": "not_tested",
        }
        aggregate = providers.setdefault(provider, {
            "requests": 0, "successes": 0, "failures": 0,
            "lastLatencyMs": None, "lastStatus": None,
            "lastSuccessAt": None, "coolingDown": False,
            "state": "not_tested",
        })
        if entry:
            for field in ("requests", "successes", "failures"):
                item_summary[field] = int(entry.get(field, 0))
                aggregate[field] += item_summary[field]
            item_summary["lastLatencyMs"] = entry.get("last_latency_ms")
            item_summary["lastStatus"] = entry.get("last_status")
            item_summary["lastSuccessAt"] = entry.get("last_success_at")
            item_summary["consecutiveFailures"] = int(entry.get("consecutive_failures", 0))
            remaining = max(0, int(entry.get("cooldown_until", 0) - now))
            item_summary["cooldownRemainingSeconds"] = remaining
            item_summary["coolingDown"] = remaining > 0
            if item_summary["coolingDown"]:
                item_summary["state"] = "cooling_down"
            elif item_summary["consecutiveFailures"] > 0 and item_summary["lastStatus"] is not None:
                item_summary["state"] = "degraded"
            elif item_summary["successes"] > 0:
                item_summary["state"] = "healthy"
        provider_states.setdefault(provider, []).append(item_summary["state"])
        aggregate["coolingDown"] = aggregate["coolingDown"] or item_summary["coolingDown"]
        if item_summary["lastSuccessAt"] is not None:
            aggregate["lastSuccessAt"] = max(aggregate["lastSuccessAt"] or 0, item_summary["lastSuccessAt"])
        if item_summary["lastLatencyMs"] is not None:
            aggregate["lastLatencyMs"] = item_summary["lastLatencyMs"]
        if item_summary["lastStatus"] is not None:
            aggregate["lastStatus"] = item_summary["lastStatus"]
        if credential_id is not None:
            per_key.append(item_summary)
    for provider, item in providers.items():
        item["successRatePercent"] = round(item["successes"] * 100 / item["requests"], 1) if item["requests"] else None
        states = provider_states.get(provider, [])
        # A usable healthy credential makes the provider a healthy alternative,
        # even if another saved credential for that provider is cooling down.
        if "healthy" in states:
            item["state"] = "healthy"
        elif "degraded" in states:
            item["state"] = "degraded"
        elif "cooling_down" in states:
            item["state"] = "cooling_down"
        else:
            item["state"] = "not_tested"
    for item in per_key:
        item["successRatePercent"] = round(item["successes"] * 100 / item["requests"], 1) if item["requests"] else None
    return {
        "providers": providers,
        "credentials": per_key,
        "scope": "signed_in_user_credentials",
        "retention": "30_days_persisted_hashed_ids_only",
    }

def reset_health() -> None:
    """Clear in-memory health state for deterministic tests."""
    global _HEALTH_DB_LOADED
    _KEY_HEALTH.clear()
    _HEALTH_DB_LOADED = False

async def stream_chat(session, provider: str, model: str, api_key: str | list[str], messages: list, billing_mode: str = "free", max_tokens: int | None = None, free_tier_attested: bool = False):
    """Try this user's eligible credentials in priority order.

    A different key is attempted only before the first output token is yielded;
    this prevents duplicated or mixed answers when a stream fails mid-response.
    """
    await ensure_health_loaded()
    if billing_mode != "paid" and models.free_tier_attestation(provider) and not free_tier_attested:
        raise GatewayError(
            "This provider's Free plan has not been confirmed for this account. Reopen /setup and confirm its Free tier.",
            403,
        )
    if billing_mode != "paid" and provider != "starter" and not models.is_free_model(provider, model):
        free_model = models.default_free_model(provider)
        if not free_model:
            raise GatewayError(
                f"{provider} has no verified free model. Choose a free-tier provider or explicitly enable Paid mode.",
                402,
            )
        log.info("free mode blocked paid model provider=%s model=%s; using %s", provider, model, free_model)
        model = free_model
    keys = list(dict.fromkeys(api_key if isinstance(api_key, list) else [api_key]))
    if not keys:
        raise GatewayError("No eligible provider credentials are configured.")
    last_error: GatewayError | None = None
    for index, key in enumerate(keys):
        try:
            _check_circuit(provider, key)
        except GatewayError as exc:
            last_error = exc
            continue
        started = time.monotonic()
        emitted = False
        try:
            if free_tier_attested:
                stream = (
                    _stream_chat_impl(session, provider, model, key, messages, billing_mode, None, True)
                    if max_tokens is None
                    else _stream_chat_impl(session, provider, model, key, messages, billing_mode, max_tokens, True)
                )
            else:
                stream = (
                    _stream_chat_impl(session, provider, model, key, messages, billing_mode)
                    if max_tokens is None
                    else _stream_chat_impl(session, provider, model, key, messages, billing_mode, max_tokens)
                )
            async for event in stream:
                if event[0] == "delta" and event[1]:
                    emitted = True
                yield event
            _record_health(provider, key, True, None, int((time.monotonic() - started) * 1000))
            await persist_health(provider, key)
            return
        except GatewayError as exc:
            _record_health(provider, key, False, exc.status, int((time.monotonic() - started) * 1000), exc.quota)
            await persist_health(provider, key)
            last_error = exc
            if not _retry_failure(exc.status, scope="credential", emitted=emitted) or index == len(keys) - 1:
                raise
            log.warning("provider=%s credential attempt failed status=%s; trying next eligible key", provider, exc.status)
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            _record_health(provider, key, False, 503, int((time.monotonic() - started) * 1000))
            await persist_health(provider, key)
            message = (
                "The provider connection failed after part of the answer was sent. "
                "Please retry the request; AshenAI did not switch credentials."
                if emitted
                else "The provider connection failed. AshenAI will try another saved key."
            )
            last_error = GatewayError(message, 503)
            # Never start a second response after any output was already sent.
            # This applies to socket/timeouts as well as provider HTTP errors.
            if emitted or index == len(keys) - 1:
                raise last_error from exc
            log.warning("provider=%s credential attempt had a network failure; trying next eligible key", provider)
    if last_error:
        raise last_error
    raise GatewayError("No eligible provider credential is currently available.", 503)


async def stream_chat_chain(session, routes: list[dict], messages: list, route_state: dict | None = None):
    """Fail over across this user's explicitly configured providers.

    Every route must contain provider, model and keys (a string or list). A
    provider/model is only changed before the first output token is emitted.
    This avoids mixing two model responses into one answer.
    """
    # Billing permission belongs to the user's selected setup, not to each
    # fallback entry. A stale or malformed fallback record must never upgrade
    # a Free conversation to Paid mode.
    chain_billing_mode = (
        "paid" if routes and routes[0].get("billing_mode") == "paid" else "free"
    )
    last_error = None
    blocked_providers: set[str] = set()
    for route_index, route in enumerate(routes):
        provider = str(route.get("provider") or "")
        if provider in blocked_providers:
            continue
        model = str(route.get("model") or "")
        keys = route.get("keys") or route.get("key") or []
        if isinstance(keys, str):
            keys = [keys]
        if not provider or not model or not keys:
            continue
        request_source = str(route.get("request_source") or "personal_byok")
        # Defense in depth: authorize the exact requested model before any
        # Free-route normalization can replace it with a different model.
        consent_user_id = route.get("consent_user_id")
        if consent_user_id is not None and request_source not in {"global_free", "starter"}:
            from . import ai_policy
            if not await ai_policy.model_allowed_for_user(
                int(consent_user_id), provider, model
            ):
                log.warning(
                    "blocked unauthorized route user=%s provider=%s model=%s",
                    int(consent_user_id), provider, model,
                )
                continue
        if consent_user_id is not None and route_index > 0:
            from . import ai_policy
            billing_label = models.billing_label(provider, model)
            requires_paid_opt_in = billing_label in {"PAID", "UNVERIFIED"}
            if billing_label == "CONDITIONAL FREE":
                requires_paid_opt_in = not await ai_policy.has_free_tier_attestation(
                    int(consent_user_id), provider
                )
            if requires_paid_opt_in and not await ai_policy.has_paid_auto_failover(
                int(consent_user_id)
            ):
                log.info(
                    "skipping paid fallback without explicit auto-failover opt-in user=%s provider=%s model=%s",
                    int(consent_user_id), provider, model,
                )
                continue
        if (
            chain_billing_mode == "free"
            and models.free_tier_attestation(provider)
            and not bool(route.get("free_tier_attested"))
        ):
            log.info("skipping provider=%s in Free mode: account Free-tier confirmation missing", provider)
            continue
        billing_mode = chain_billing_mode
        if billing_mode == "free" and provider != "starter" and not models.is_free_model(provider, model):
            safe_model = models.default_free_model(provider)
            if not safe_model:
                log.info("skipping provider=%s in free mode: no verified free model", provider)
                continue
            log.info("free mode changed provider=%s model=%s to free model=%s", provider, model, safe_model)
            model = safe_model
        if route_state is not None:
            route_state.update({
                "provider": provider,
                "model": model,
                "request_source": request_source,
            })
        emitted = False
        try:
            if request_source == "global_free":
                from core import global_route

                user_id = route.get("user_id")
                if user_id is None:
                    raise GatewayError("The shared free route could not identify this Discord request.", 500)
                async with _GLOBAL_ROUTE_SEMAPHORE:
                    allowed, reason, reservation_id, max_output_tokens = await global_route.reserve_request(
                        int(user_id), messages
                    )
                    if not allowed:
                        raise GatewayError(reason or "The shared free route is at its daily limit.", 429)
                    reported_usage = None
                    completed = False
                    try:
                        route_output_cap = route.get("max_tokens")
                        if isinstance(route_output_cap, int) and route_output_cap > 0:
                            max_output_tokens = min(max_output_tokens, route_output_cap)
                        async for event in stream_chat(
                            session, provider, model, keys, messages,
                            billing_mode="free", max_tokens=max_output_tokens,
                        ):
                            if event[0] == "delta" and event[1]:
                                emitted = True
                            elif event[0] == "usage":
                                reported_usage = event[1]
                            yield event
                        completed = True
                    finally:
                        try:
                            await global_route.complete_request(
                                reservation_id, reported_usage,
                                emitted=emitted, completed=completed,
                            )
                        except Exception:  # noqa: BLE001 - do not mask the provider result
                            log.exception("failed to settle shared route token reservation")
            else:
                route_max_tokens = route.get("max_tokens")
                route_options = {"max_tokens": route_max_tokens} if route_max_tokens else {}
                if route.get("free_tier_attested"):
                    route_stream = stream_chat(
                        session, provider, model, keys, messages,
                        billing_mode=billing_mode, free_tier_attested=True,
                        **route_options,
                    )
                else:
                    route_stream = stream_chat(
                        session, provider, model, keys, messages,
                        billing_mode=billing_mode, **route_options,
                    )
                async for event in route_stream:
                    if event[0] == "delta" and event[1]:
                        emitted = True
                    yield event
            return
        except GatewayError as exc:
            last_error = exc
            if exc.status in {401, 403}:
                # stream_chat has already rotated the provider's eligible keys;
                # a credential/permission failure should advance to another provider.
                blocked_providers.add(provider)
            if route_state is not None:
                route_state["last_failure"] = {
                    "provider": provider,
                    "model": model,
                    "status": exc.status,
                    "kind": _failure_kind(exc.status),
                }
            retryable = _retry_failure(exc.status, scope="provider_chain", emitted=emitted)
            if exc.status in {400, 404} and _model_not_found_response(str(exc)):
                retryable = not emitted
            if not retryable:
                raise
            log.warning(
                "provider chain exhausted provider=%s model=%s status=%s; trying next configured provider",
                provider, model, exc.status,
            )
    if last_error:
        raise last_error
    raise GatewayError("No configured provider has an available free model and working credential.", 503)


async def complete(
    session, provider: str, model: str, api_key: str, messages: list,
    billing_mode: str = "free", free_tier_attested: bool = False,
    consent_user_id: int | None = None, max_tokens: int | None = None,
):
    """Non-streaming convenience with an optional exact user-consent guard."""
    if consent_user_id is not None:
        from . import ai_policy
        if not await ai_policy.model_allowed_for_user(
            int(consent_user_id), provider, model
        ):
            raise GatewayError(
                "This exact provider/model is not authorized for this account. "
                "Approve it in /setup before use.",
                403,
            )
    parts, usage = [], None
    if free_tier_attested:
        stream = stream_chat(
            session, provider, model, api_key, messages,
            billing_mode=billing_mode, free_tier_attested=True,
            max_tokens=max_tokens,
        )
    else:
        stream = stream_chat(
            session, provider, model, api_key, messages, billing_mode=billing_mode,
            max_tokens=max_tokens,
        )
    async for kind, val in stream:
        if kind == "delta":
            parts.append(val)
        else:
            usage = val
    return "".join(parts), usage

async def complete_route(session, route: dict, messages: list, route_state: dict | None = None):
    """Non-streaming completion through the same route policy as Discord chat."""
    parts, usage = [], None
    async for kind, value in stream_chat_chain(session, [route], messages, route_state):
        if kind == "delta":
            parts.append(value)
        elif kind == "usage":
            usage = value
    return "".join(parts), usage


async def run_media(provider: str, api_key: str, operation):
    """Run image or speech work through the same per-credential gateway health layer."""
    await ensure_health_loaded()
    _check_circuit(provider, api_key)
    started = time.monotonic()
    try:
        result = await operation()
    except Exception as exc:
        status = getattr(exc, "status", None)
        _record_health(provider, api_key, False, status if isinstance(status, int) else 502, int((time.monotonic() - started) * 1000))
        await persist_health(provider, api_key)
        raise
    _record_health(provider, api_key, True, None, int((time.monotonic() - started) * 1000))
    await persist_health(provider, api_key)
    return result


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


async def resolve_provider(user_id: int, guild_id: int | None = None, billing_mode: str = "free"):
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
    if (
        billing_mode != "paid"
        and personal_provider
        and models.free_tier_attestation(personal_provider)
    ):
        from . import ai_policy
        if not await ai_policy.has_free_tier_attestation(user_id, personal_provider):
            personal_provider, personal_model = None, None

    if personal_provider and personal_model:
        if (
            billing_mode != "paid"
            and personal_provider == "openrouter"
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
