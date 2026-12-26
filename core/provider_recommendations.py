"""Conservative, approval-only provider fallback recommendations."""
from __future__ import annotations

from core import ai_policy


def recommend_alternatives(
    mode: str,
    failed_provider: str | None,
    configured_providers: list[str],
    health: dict,
) -> list[dict]:
    """Suggest only configured, policy-eligible alternatives; never execute a route."""
    normalized = ai_policy.normalize_mode(mode)
    observations = health.get("providers", {}) if isinstance(health, dict) else {}
    candidates = []
    seen = set()
    for provider in configured_providers:
        if not isinstance(provider, str) or provider == failed_provider or provider in seen:
            continue
        seen.add(provider)
        # This helper has no user ID and cannot verify conditional provider
        # attestations. Never recommend those routes as automatically eligible.
        from core import models
        if normalized == ai_policy.FREE and models.free_tier_attestation(provider):
            continue
        model = ai_policy.fallback_model(normalized, provider)
        if not model or not ai_policy.model_allowed(normalized, provider, model):
            continue
        observed = observations.get(provider, {})
        state = observed.get("state", "not_tested")
        if state not in ("healthy", "degraded", "cooling_down", "not_tested"):
            state = "not_tested"
        # A provider in active gateway cooldown is not an actionable alternative.
        # Keep it visible in health diagnostics, but do not recommend it.
        if state == "cooling_down":
            continue
        if state == "degraded":
            rank = 2
        elif state == "not_tested":
            rank = 1
        else:
            rank = 0
        reason = {
            "healthy": "Previously successful requests observed for this saved connection; this is not a live availability check.",
            "not_tested": "Saved connection has no runtime observations yet; availability is unknown.",
            "degraded": "Failures have been observed for this saved connection; review its health before switching.",
        }[state]
        candidates.append({
            "provider": provider,
            "model": model,
            "freeEligible": normalized == ai_policy.FREE,
            "observedState": state,
            "reason": reason,
            "_rank": rank,
        })
    candidates.sort(key=lambda item: (item["_rank"], item["provider"]))
    for item in candidates:
        item.pop("_rank", None)
    return candidates[:5]
