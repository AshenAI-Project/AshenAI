"""Shared consent-aware model candidate selection for Discord and Dashboard."""
from __future__ import annotations

from core import ai_policy, models


async def authorized_model_candidates(
    user_id: int,
    primary_provider: str,
    primary_model: str,
    configured_providers: set[str] | list[str],
    provider_order: list[str] | None = None,
    *,
    per_provider_limit: int = 3,
) -> list[tuple[str, str]]:
    """Return ordered exact models this user is authorized to run.

    Ordering is deterministic: selected model first, then alternatives for the
    selected provider, followed by configured providers in saved priority
    order and alphabetical order for any remaining providers. Billing consent
    is checked for every candidate; a saved key alone never grants consent.
    """
    uid = int(user_id)
    limit = max(1, min(int(per_provider_limit), 10))
    configured = {
        str(provider).strip().lower()
        for provider in configured_providers
        if isinstance(provider, str) and str(provider).strip()
    }
    primary = str(primary_provider or "").strip().lower()
    selected_model = str(primary_model or "").strip()
    if not primary or not selected_model or primary not in configured:
        return []
    if not await ai_policy.model_allowed_for_user(uid, primary, selected_model):
        return []

    candidates: list[tuple[str, str]] = [(primary, selected_model)]
    seen: set[tuple[str, str]] = {(primary, selected_model)}

    async def add_provider_models(provider: str, maximum: int) -> None:
        added = 0
        for model in models.catalog(provider):
            model_id = str(model or "").strip()
            pair = (provider, model_id)
            if not model_id or pair in seen:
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
