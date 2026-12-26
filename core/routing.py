"""Pure helpers that decide which direct provider endpoint handles a request."""

import re
from urllib.parse import unquote


class RouteError(Exception):
    """The message is safe to show to users."""


def target(provider, model, api_key, *, compat, starter_url):
    """Resolve a provider URL without relying on an external gateway."""
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    if provider == "starter":
        if not starter_url:
            raise RouteError("The starter service is not set up. Add your own key with /setup.")
        return f"{starter_url}/v1/chat/completions", model, headers
    base = compat.get(provider)
    if not base:
        raise RouteError("This provider does not have a supported direct API adapter.")
    return f"{base}/chat/completions", model, headers


_SAFE = re.compile(r"[^A-Za-z0-9._:/\- ]")


def clean_via(value, limit=60):
    """Make the 'served by' header safe to show: decode, strip odd characters, shorten."""
    text = _SAFE.sub("", unquote(str(value or ""))).strip()
    return text[:limit]

async def authorized_model_candidates(
    user_id: int,
    primary_provider: str,
    primary_model: str,
    configured_providers: set[str] | list[str],
    provider_order: list[str] | None = None,
    *,
    per_provider_limit: int = 3,
    task_hint: str = "general",
    required_capabilities: set[str] | list[str] | tuple[str, ...] | None = None,
) -> list[tuple[str, str]]:
    """Return ordered exact models this user is authorized to run.

    The selected model is first, followed by up to the requested number of
    alternatives for its provider, then configured providers in saved
    priority order. Billing consent is checked for every candidate.
    """
    from core import ai_policy, models

    uid = int(user_id)
    limit = max(1, min(int(per_provider_limit), 10))
    configured = {
        str(provider).strip().lower()
        for provider in configured_providers
        if isinstance(provider, str) and str(provider).strip()
    }
    primary = str(primary_provider or "").strip().lower()
    selected_model = str(primary_model or "").strip()
    if not primary or not selected_model:
        return []
    if not await ai_policy.model_allowed_for_user(uid, primary, selected_model):
        return []

    candidates: list[tuple[str, str]] = [(primary, selected_model)]
    seen: set[tuple[str, str]] = {(primary, selected_model)}

    async def add_provider_models(provider: str, maximum: int) -> None:
        added = 0
        ranked_models = models.rank_models_for_task(
            provider, models.catalog(provider), task_hint
        )
        for model in ranked_models:
            model_id = str(model or "").strip()
            pair = (provider, model_id)
            if not model_id or pair in seen:
                continue
            if required_capabilities and not models.model_supports_capabilities(
                provider, model_id, required_capabilities
            ):
                continue
            if task_hint == "long_context":
                context_size = models.model_capabilities(
                    provider, model_id
                ).get("context_window_tokens")
                if not isinstance(context_size, int) or context_size < 32 * 1024:
                    continue
            if not await ai_policy.model_allowed_for_user(uid, provider, model_id):
                continue
            candidates.append(pair)
            seen.add(pair)
            added += 1
            if added >= maximum:
                break

    await add_provider_models(primary, limit)
    ordered: list[str] = []
    for provider in list(provider_order or []) + sorted(configured):
        normalized = str(provider or "").strip().lower()
        if (
            normalized and normalized in configured and normalized != primary
            and normalized not in ordered
        ):
            ordered.append(normalized)
    for provider in ordered:
        await add_provider_models(provider, limit)
    return candidates
