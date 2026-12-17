"""Authenticated dashboard BYOK routed through the built-in AshenAI gateway."""
from __future__ import annotations

import aiohttp

from core import gateway
from core.gateway import OPENAI_COMPAT, ANTHROPIC_URL, GatewayError


class DashboardProviderError(ValueError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def _request_target(provider: str, model: str, api_key: str):
    """Return the direct target for diagnostics and adapter-level tests."""
    if provider not in (*OPENAI_COMPAT.keys(), "anthropic", "cloudflare"):
        raise DashboardProviderError("This provider is not supported for dashboard BYOK.")
    headers = {"Content-Type": "application/json"}
    if provider == "anthropic":
        return ANTHROPIC_URL, {**headers, "x-api-key": api_key, "anthropic-version": "2023-06-01"}, {
            "model": model, "max_tokens": 900, "messages": [{"role": "user", "content": "Reply OK."}]
        }
    if provider == "cloudflare":
        account_id, separator, token = api_key.partition("|")
        if not separator or not account_id.strip() or not token.strip():
            raise DashboardProviderError("Cloudflare requires ACCOUNT_ID|API_TOKEN.")
        base = f"https://api.cloudflare.com/client/v4/accounts/{account_id.strip()}/ai/v1"
        return f"{base}/chat/completions", {**headers, "Authorization": f"Bearer {token.strip()}"}, {
            "model": model, "messages": [{"role": "user", "content": "Reply OK."}], "max_tokens": 900
        }
    return f"{OPENAI_COMPAT[provider]}/chat/completions", {**headers, "Authorization": f"Bearer {api_key}"}, {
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
    try:
        answer, _usage = await gateway.complete(
            session, provider, model.strip(), api_key,
            [{"role": "user", "content": "Reply with the single word OK."}],
            billing_mode=billing_mode,
        )
    except GatewayError as exc:
        raise DashboardProviderError(exc.user_message, status=exc.status) from exc
    if not answer.strip():
        raise DashboardProviderError("The provider returned an empty response.")


async def complete_personal(
    session: aiohttp.ClientSession,
    provider: str,
    model: str,
    api_key: str,
    system_prompt: str,
    user_message: str,
    billing_mode: str = "free",
) -> tuple[str, dict | None]:
    """Run one Playground/template turn with this user's key and billing mode."""
    if not isinstance(user_message, str) or not user_message.strip() or len(user_message) > 8000:
        raise DashboardProviderError("Enter a message under 8,000 characters.")
    if not isinstance(system_prompt, str) or len(system_prompt) > 6000:
        raise DashboardProviderError("System prompt exceeds 6,000 characters.")
    if not isinstance(api_key, str) or not api_key:
        raise DashboardProviderError("A saved personal provider key is required.")
    if provider not in (*OPENAI_COMPAT.keys(), "anthropic", "cloudflare"):
        raise DashboardProviderError("This provider is not supported for dashboard AI.")
    model = model.strip()
    if not model or len(model) > 160:
        raise DashboardProviderError("Enter a valid model name.")
    messages = ([{"role": "system", "content": system_prompt.strip()}] if system_prompt.strip() else [])
    messages.append({"role": "user", "content": user_message})
    try:
        answer, usage = await gateway.complete(
            session, provider, model, api_key, messages, billing_mode=billing_mode
        )
    except GatewayError as exc:
        raise DashboardProviderError(exc.user_message, status=exc.status) from exc
    if not answer:
        raise DashboardProviderError("The provider returned an empty response.")
    safe_usage = None
    if usage:
        safe_usage = {"inputTokens": usage[0], "outputTokens": usage[1]}
    return answer[:12000], safe_usage
