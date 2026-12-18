"""Evidence-gated provider verification.

Community catalogs are discovery signals only. This module never probes a provider,
uses credentials, or grants Free routing. A human-reviewed registry entry backed by
official documentation is required before a billing classification is trusted.
"""
from __future__ import annotations

from urllib.parse import urlparse

BILLING_CLASSES = {
    "permanent_free", "conditional_free", "renewable_credits",
    "trial", "paid", "unknown",
}


def _https_url(value: object) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value.strip())
    return parsed.scheme == "https" and bool(parsed.netloc)


def verify_provider(provider: dict, review: dict | None, native_adapters: set[str]) -> dict:
    """Return conservative verification state; never mutates the source records."""
    review = review if isinstance(review, dict) else {}
    adapter_id = provider.get("adapter_id")
    adapter_available = isinstance(adapter_id, str) and adapter_id in native_adapters
    docs_url = review.get("official_docs_url")
    reviewed = review.get("reviewed") is True
    docs_valid = _https_url(docs_url)
    billing = review.get("billing_classification", "unknown")
    if billing not in BILLING_CLASSES:
        billing = "unknown"
    evidence_ref = review.get("billing_evidence")
    evidence_valid = isinstance(evidence_ref, str) and _https_url(evidence_ref)
    review_date = review.get("reviewed_at")
    review_date_valid = isinstance(review_date, str) and len(review_date) >= 10

    billing_verified = bool(
        reviewed and docs_valid and evidence_valid and review_date_valid
        and billing != "unknown"
    )
    free_eligible = bool(
        billing_verified and billing == "permanent_free"
        and review.get("payment_method_required") is False
        and review.get("paid_overage_possible") is False
    )
    if not adapter_available:
        integration_status = "not_integrated"
    elif not billing_verified:
        integration_status = "adapter_available_billing_unverified"
    elif billing == "permanent_free" and not free_eligible:
        integration_status = "billing_conditions_unresolved"
    else:
        integration_status = "adapter_available"

    return {
        "adapter_available": adapter_available,
        "integration_status": integration_status,
        "billing_classification": billing if billing_verified else "unverified",
        "billing_verified": billing_verified,
        "free_eligible_candidate": free_eligible,
        "free_enrollment": "manual_allowlist_required",
        "official_docs_url": docs_url if docs_valid else None,
        "billing_evidence": evidence_ref if evidence_valid else None,
        "reviewed_at": review_date if review_date_valid else None,
        "verification_checks": {
            "native_adapter": adapter_available,
            "reviewed": reviewed,
            "official_docs": docs_valid,
            "billing_evidence": evidence_valid,
            "review_date": review_date_valid,
            "no_payment_method": review.get("payment_method_required") is False,
            "no_paid_overage": review.get("paid_overage_possible") is False,
        },
    }


def apply_verification(snapshot: dict, registry: dict, native_adapters: set[str]) -> dict:
    """Annotate discovered providers from a reviewed registry; unknown stays unknown."""
    records = registry.get("providers", {}) if isinstance(registry, dict) else {}
    records = records if isinstance(records, dict) else {}
    result = dict(snapshot)
    providers = {}
    for provider_id, provider in snapshot.get("providers", {}).items():
        item = dict(provider)
        state = verify_provider(item, records.get(provider_id), native_adapters)
        item["verification"] = state
        # Preserve the discovery claim separately; only the review registry can
        # change the authoritative classification field.
        item["billing_classification"] = state["billing_classification"]
        verified_models = []
        for model in item.get("models", []):
            if isinstance(model, dict):
                model = dict(model)
                model["billing_classification"] = state["billing_classification"]
                # This is informational eligibility only. FREE_MODELS remains the
                # sole runtime authorization and is deliberately not modified.
                model["free_eligible_candidate"] = state["free_eligible_candidate"]
                model["routable"] = False
                verified_models.append(model)
        item["models"] = verified_models
        providers[provider_id] = item
    result["providers"] = providers
    result["verification_summary"] = {
        "reviewed_provider_count": sum(
            1 for p in providers.values() if p["verification"]["billing_verified"]
        ),
        "adapter_available_count": sum(
            1 for p in providers.values() if p["verification"]["adapter_available"]
        ),
        "free_eligible_candidate_count": sum(
            1 for p in providers.values() if p["verification"]["free_eligible_candidate"]
        ),
        "automatic_free_enrollment": False,
    }
    return result
