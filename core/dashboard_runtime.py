"""Authenticated dashboard BYOK routed through the built-in AshenAI gateway."""
from __future__ import annotations

import aiohttp
import asyncio
import time
import hashlib

from core import gateway
from core.gateway import OPENAI_COMPAT, ANTHROPIC_URL, GatewayError
from core.llm_adapters import NATIVE_ADAPTER_IDS, build_chat_target, capability_report, get_adapter, protocol_for


class DashboardProviderError(ValueError):
    def __init__(self, message: str, status: int | None = None, quota: dict | None = None):
        super().__init__(message)
        self.status = status
        self.quota = quota if isinstance(quota, dict) else {}


def failure_diagnostic(provider: str, model: str, status: int | None) -> dict:
    """Safe failure classification; never includes provider bodies or secrets."""
    if status in (401, 403):
        category, action = "authentication_rejected", "Check that this key is active and belongs to the selected provider."
    elif status == 402:
        category, action = "billing_or_credits_required", "Check the provider account's billing and credit balance. AshenAI cannot determine your account plan."
    elif status == 404:
        category, action = "model_or_endpoint_not_found", "Check the model ID and provider endpoint."
    elif status == 429:
        category, action = "rate_limited_or_quota_exhausted", "Wait for the quota window or check the provider's rate limits."
    elif status == 408:
        category, action = "provider_timeout", "Retry later or choose another model."
    elif status is not None and status >= 500:
        category, action = "provider_unavailable", "The provider returned a server error. Retry later."
    elif status == 400:
        category, action = "request_or_model_rejected", "Check the model ID and supported request parameters."
    else:
        category, action = "connection_failed", "Check network access, provider status and endpoint compatibility."
    return {
        "provider": provider, "model": model,
        "connectionStatus": "rejected" if status in (401, 403) else "not_confirmed",
        "inferenceStatus": "failed", "category": category,
        "httpStatus": status, "nextAction": action, "billingVerified": False,
    }


def success_diagnostic(provider: str, model: str, elapsed_ms: int, usage: dict | None) -> dict:
    """Report only what the successful single-model smoke test actually proved."""
    protocol = protocol_for(provider)
    return {
        "provider": provider, "model": model,
        "connectionStatus": "accepted", "authenticationStatus": "accepted",
        "inferenceStatus": "passed", "latencyMs": max(0, int(elapsed_ms)),
        "protocol": protocol, "streaming": True,
        "capabilities": capability_report(provider),
        "modelVerification": {
            "request": "passed",
            "textGeneration": "verified_supported",
            "streaming": "verified_supported",
            "toolCalling": "not_tested",
            "vision": "not_tested",
            "jsonSchema": "not_tested",
            "contextWindow": "not_reported",
        },
        "usageReported": bool(usage), "billingVerified": False,
        "note": "This confirms one successful request for this model only. It does not verify account billing, free-tier eligibility, model catalog completeness, or future availability.",
    }


def _request_target(provider: str, model: str, api_key: str):
    """Return the direct target for diagnostics and adapter-level tests."""
    if provider not in NATIVE_ADAPTER_IDS:
        raise DashboardProviderError("This provider is not supported for dashboard BYOK.")
    try:
        url, _, headers = build_chat_target(provider, model, api_key)
    except ValueError as exc:
        raise DashboardProviderError(str(exc)) from exc
    if provider == "anthropic":
        return url, headers, {
            "model": model, "max_tokens": 900, "messages": [{"role": "user", "content": "Reply OK."}]
        }
    return url, headers, {
        "model": model, "messages": [{"role": "user", "content": "Reply OK."}], "max_tokens": 900
    }


async def test_personal_key(
    session: aiohttp.ClientSession, provider: str, model: str, api_key: str,
    billing_mode: str = "free",
) -> None:
    """Test exactly the supplied personal credential through the shared gateway."""
    if not isinstance(api_key, str) or not 8 <= len(api_key) <= 4096:
        raise DashboardProviderError("Enter a valid provider API key.")
    if not isinstance(model, str) or not model.strip() or len(model) > 160:
        raise DashboardProviderError("Enter a model name.")
    started = time.monotonic()
    try:
        answer, usage = await gateway.complete(
            session, provider, model.strip(), api_key,
            [{"role": "user", "content": "Reply with the single word OK."}],
            billing_mode=billing_mode,
        )
    except GatewayError as exc:
        raise DashboardProviderError(exc.user_message, status=exc.status, quota=exc.quota) from exc
    except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
        raise DashboardProviderError("The provider connection timed out or could not be reached.") from exc
    if not answer.strip():
        raise DashboardProviderError("The provider returned an empty response.")
    return success_diagnostic(provider, model.strip(), int((time.monotonic() - started) * 1000), usage)


async def complete_personal(
    session: aiohttp.ClientSession,
    provider: str,
    model: str,
    api_key: str,
    system_prompt: str,
    user_message: str,
    billing_mode: str = "free",
    free_tier_attested: bool = False,
    consent_user_id: int | None = None,
    max_tokens: int | None = None,
) -> tuple[str, dict | None]:
    """Run one Playground/template turn with this user's key and billing mode."""
    if not isinstance(user_message, str) or not user_message.strip() or len(user_message) > 8000:
        raise DashboardProviderError("Enter a message under 8,000 characters.")
    if not isinstance(system_prompt, str) or len(system_prompt) > 6000:
        raise DashboardProviderError("System prompt exceeds 6,000 characters.")
    if not isinstance(api_key, str) or not api_key:
        raise DashboardProviderError("A saved personal provider key is required.")
    if provider not in NATIVE_ADAPTER_IDS:
        raise DashboardProviderError("This provider is not supported for dashboard AI.")
    model = model.strip()
    if not model or len(model) > 160:
        raise DashboardProviderError("Enter a valid model name.")
    messages = ([{"role": "system", "content": system_prompt.strip()}] if system_prompt.strip() else [])
    messages.append({"role": "user", "content": user_message})
    if max_tokens is None:
        from core import limits
        max_tokens = (
            await limits.configured_max_output_tokens(consent_user_id)
            if consent_user_id is not None else limits.MAX_OUTPUT_TOKENS_DEFAULT
        )
    try:
        if free_tier_attested:
            answer, usage = await gateway.complete(
                session, provider, model, api_key, messages,
                billing_mode=billing_mode, free_tier_attested=True,
                consent_user_id=consent_user_id, max_tokens=max_tokens,
            )
        else:
            answer, usage = await gateway.complete(
                session, provider, model, api_key, messages, billing_mode=billing_mode,
                consent_user_id=consent_user_id, max_tokens=max_tokens,
            )
    except GatewayError as exc:
        raise DashboardProviderError(exc.user_message, status=exc.status, quota=exc.quota) from exc
    if not answer:
        raise DashboardProviderError("The provider returned an empty response.")
    safe_usage = None
    if usage:
        safe_usage = {"inputTokens": usage[0], "outputTokens": usage[1]}
    return answer[:12000], safe_usage


# Small bounded in-process cache: never stores credentials, only model IDs.
_MODEL_DISCOVERY_CACHE: dict[tuple[str, str], tuple[float, list[str]]] = {}
_MODEL_DISCOVERY_TTL = 300
_MODEL_DISCOVERY_MAX_ENTRIES = 128
_MODEL_DISCOVERY_LIMIT = 2000


def _model_ids_from_payload(
    payload: object,
    required_method: str | None = None,
    required_capability: str | None = None,
    required_output_modality: str | None = None,
) -> list[str]:
    """Extract conservative model identifiers from common provider list envelopes."""
    if not isinstance(payload, dict):
        return []
    entries = payload.get("data")
    if not isinstance(entries, list):
        entries = payload.get("models")
    if not isinstance(entries, list):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in entries:
        if not isinstance(item, dict):
            continue
        if required_method:
            methods = item.get("supportedGenerationMethods")
            if not isinstance(methods, list) or required_method not in methods:
                continue
        if required_capability:
            capabilities = item.get("capabilities")
            if not isinstance(capabilities, dict) or capabilities.get(required_capability) is not True:
                continue
        if required_output_modality:
            modalities = item.get("modalities")
            outputs = modalities.get("output") if isinstance(modalities, dict) else None
            if not isinstance(outputs, list) or required_output_modality not in outputs:
                continue
        model_id = item.get("baseModelId") or item.get("id") or item.get("name")
        if not isinstance(model_id, str):
            continue
        model_id = model_id.strip()
        if not model_id or len(model_id) > 160 or model_id in seen:
            continue
        if any(ord(char) < 32 for char in model_id):
            continue
        seen.add(model_id)
        result.append(model_id)
        if len(result) >= _MODEL_DISCOVERY_LIMIT:
            break
    return sorted(result, key=str.casefold)


def clear_model_discovery_cache() -> None:
    """Clear model discovery cache for deterministic tests."""
    _MODEL_DISCOVERY_CACHE.clear()


async def discover_personal_models(
    session: aiohttp.ClientSession, provider: str, api_key: str
) -> dict:
    """List models using only the supplied personal credential; never infer billing."""
    allowed_providers = set(OPENAI_COMPAT) | {"anthropic", "cloudflare"}
    if provider not in allowed_providers:
        raise DashboardProviderError("This provider does not support dashboard model discovery.")
    if not isinstance(api_key, str) or not 8 <= len(api_key) <= 4096:
        raise DashboardProviderError("Enter a valid provider API key.")

    # Cloudflare requires account-scoped routing and its model-list endpoint differs;
    # avoid guessing the account API shape. The curated catalog remains available.
    spec = get_adapter(provider)
    if spec is None:
        raise DashboardProviderError("This provider does not have a registered native adapter.")
    model_list_base = spec.model_list_base_url or spec.base_url
    if not spec.model_list_path or not model_list_base:
        return {"supported": False, "source": "curated", "models": [],
                "message": "Live model listing is not enabled for this provider. Use the curated catalog."}

    fingerprint = hashlib.sha256((provider + "\0" + api_key).encode("utf-8")).hexdigest()
    cache_key = (provider, fingerprint)
    now = time.monotonic()
    cached = _MODEL_DISCOVERY_CACHE.get(cache_key)
    if cached and now - cached[0] < _MODEL_DISCOVERY_TTL:
        return {"supported": True, "source": "live-cache", "models": list(cached[1]),
                "cached": True, "billingVerified": False}

    timeout = aiohttp.ClientTimeout(total=8, sock_connect=4)
    url = model_list_base.rstrip("/") + spec.model_list_path
    model_auth = spec.model_list_credential_scheme or spec.credential_scheme
    if model_auth == "x_goog_api_key":
        headers = {"x-goog-api-key": api_key}
    elif model_auth == "x_api_key":
        headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
    elif model_auth == "anthropic_bearer":
        headers = {"Authorization": f"Bearer {api_key}", "anthropic-version": "2026-10-21"}
    else:
        headers = {"Authorization": f"Bearer {api_key}"}
    if provider == "anthropic":
        url += "?limit=1000"
    elif provider == "cohere":
        # Cohere's catalog spans multiple task types; expose chat models only.
        # page_size=1000 is the documented maximum page size.
        url += "?endpoint=chat&page_size=1000"
    elif provider == "openrouter":
        # Limit the general text catalog to models serving the chat-completions route.
        url += "?endpoints=%2Fapi%2Fv1%2Fchat%2Fcompletions"
    elif provider == "siliconflow":
        # SiliconFlow's catalog is multi-modal; select text chat models only.
        url += "?type=text&sub_type=chat"

    try:
        request_kwargs = {"headers": headers, "timeout": timeout}
        async with session.get(url, **request_kwargs) as response:
            if response.status in (401, 403):
                raise DashboardProviderError("The provider rejected this key. Check the credential and try again.", response.status)
            if response.status in (404, 405, 501):
                return {"supported": False, "source": "curated", "models": [],
                        "message": "This provider does not expose a compatible model-list endpoint. Use the curated catalog."}
            if response.status != 200:
                return {"supported": False, "source": "curated", "models": [],
                        "message": f"Live discovery is temporarily unavailable (HTTP {response.status}). Use the curated catalog."}
            try:
                payload = await response.json(content_type=None)
            except (ValueError, aiohttp.ContentTypeError):
                return {"supported": False, "source": "curated", "models": [],
                        "message": "The provider returned an unsupported model-list response. Use the curated catalog."}
    except DashboardProviderError:
        raise
    except (aiohttp.ClientError, asyncio.TimeoutError):
        return {"supported": False, "source": "curated", "models": [],
                "message": "The provider could not be reached for live discovery. Use the curated catalog."}

    model_ids = _model_ids_from_payload(
        payload,
        required_method="generateContent" if provider == "gemini" else None,
        required_capability="completion_chat" if provider == "mistral" else None,
        required_output_modality="text" if provider == "llm7" else None,
    )
    if not model_ids:
        return {"supported": False, "source": "curated", "models": [],
                "message": "The provider returned no recognizable model IDs. Use the curated catalog."}
    _MODEL_DISCOVERY_CACHE[cache_key] = (now, model_ids)
    while len(_MODEL_DISCOVERY_CACHE) > _MODEL_DISCOVERY_MAX_ENTRIES:
        _MODEL_DISCOVERY_CACHE.pop(next(iter(_MODEL_DISCOVERY_CACHE)))
    return {"supported": True, "source": "live", "models": model_ids,
            "cached": False, "billingVerified": False}
