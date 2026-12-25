#!/usr/bin/env python3
"""Refresh AshenAI's discovery-only provider/model intelligence snapshot.

Upstream lists are discovery inputs, never billing authority. Nothing imported
here is added to core.models.FREE_MODELS or made routable automatically.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.provider_verification import apply_verification
from core.llm_adapters import NATIVE_ADAPTER_IDS

OUTPUT = ROOT / "data" / "provider-intelligence.json"
VERIFICATION_REGISTRY = ROOT / "data" / "provider-verification.json"
SOURCES = {
    "open_free_status": "https://raw.githubusercontent.com/open-free-llm-api/awesome-freellm-apis/main/status.json",
    "mnfst_catalog": "https://raw.githubusercontent.com/mnfst/awesome-free-llm-apis/main/data.json",
    "mnfst_evidence": "https://raw.githubusercontent.com/mnfst/awesome-free-llm-apis/main/sources.json",
    "freellm_apis_providers": "https://raw.githubusercontent.com/khushaljethava/freellm-apis/main/data/providers.json",
    "freellm_apis_models": "https://raw.githubusercontent.com/khushaljethava/freellm-apis/main/data/models.json",
}
FREELLMAPI_REFERENCE = {
    "repository": "https://github.com/tashfeenahmed/freellmapi",
    "catalog": "https://freellmapi.co/models.html",
    "policy": "reference_only_no_catalog_ingestion",
}
ADAPTER_IDS = {
    "openrouter": "openrouter", "google_gemini": "gemini",
    "groq": "groq", "cerebras": "cerebras", "mistral": "mistral",
    "cohere": "cohere", "cloudflare": "cloudflare", "deepseek": "deepseek",
    "fireworks": "fireworks", "deepinfra": "deepinfra", "sambanova": "sambanova",
    "nvidia": "nvidia", "huggingface": "huggingface", "zai": "zai",
    "llm7": "llm7", "together": "together", "xai": "xai",
}
# This mapping describes existing native adapters only. Unknown providers stay
# discoverable but cannot be connected until an adapter is deliberately added.
ADAPTERS = {
    "openai": "openai", "anthropic": "anthropic", "openrouter": "openrouter",
    "groq": "groq", "google gemini": "gemini", "gemini": "gemini",
    "deepseek": "deepseek", "mistral": "mistral", "mistral ai": "mistral",
    "together ai": "together", "together": "together", "cerebras": "cerebras",
    "cohere": "cohere", "cloudflare workers ai": "cloudflare", "cloudflare": "cloudflare",
    "xai": "xai", "grok (xai)": "xai", "fireworks ai": "fireworks",
    "deepinfra": "deepinfra", "sambanova": "sambanova", "nvidia nim": "nvidia",
    "hugging face": "huggingface", "huggingface": "huggingface",
    "chutes.ai": "chutes", "siliconflow": "siliconflow",
    "z ai (zhipu ai)": "zai", "zhipu ai": "zai", "llm7.io": "llm7",
}
USER_AGENT = "AshenAI-Provider-Intelligence/1.0 (+https://github.com/AshenAI-Project/AshenAI)"


def fetch_json(url: str):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=25) as response:
        if response.status != 200:
            raise RuntimeError(f"Upstream returned HTTP {response.status}: {url}")
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, (dict, list)):
        raise ValueError(f"Unexpected JSON root from {url}")
    return payload


def slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def safe_https_url(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = urlparse(value.strip())
    except ValueError:
        return None
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        return None
    return value.strip()


def build_snapshot(open_status, mnfst_data, evidence, generated_at=None, previous=None, freellm_data=None, freellm_models=None):
    if not isinstance(open_status.get("providers"), list):
        raise ValueError("open-free status has no providers array")
    if not isinstance(mnfst_data.get("providers"), list):
        raise ValueError("mnfst catalog has no providers array")
    evidence_rows = evidence.get("sources", []) if isinstance(evidence, dict) else []
    evidence_by_provider = {}
    for row in evidence_rows if isinstance(evidence_rows, list) else []:
        if isinstance(row, dict) and isinstance(row.get("provider"), str):
            evidence_by_provider.setdefault(row["provider"].casefold(), []).append({
                "model": row.get("model"), "fact": row.get("fact"),
                "value": row.get("value"), "url": row.get("url"),
            })

    providers = {}
    for item in mnfst_data["providers"]:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            continue
        name = item["name"].strip()
        if not name:
            continue
        slug = slugify(name)
        if not slug:
            continue
        models = []
        seen = set()
        for model in item.get("models", []) if isinstance(item.get("models", []), list) else []:
            if not isinstance(model, dict):
                continue
            model_id = model.get("id")
            if not isinstance(model_id, str) or not model_id.strip() or model_id in seen:
                continue
            seen.add(model_id)
            models.append({
                "id": model_id.strip(),
                "name": str(model.get("name") or model_id).strip(),
                "context": model.get("context"),
                "max_output": model.get("maxOutput"),
                "modality": model.get("modality"),
                "rate_limit": model.get("rateLimit"),
                "billing_classification": "unverified",
                "routable": False,
            })
        providers[slug] = {
            "id": slug,
            "name": name,
            "category": item.get("category", "unknown"),
            "country": item.get("country"),
            "website": item.get("url"),
            "base_url": item.get("baseUrl"),
            "description": item.get("description", ""),
            "models": models,
            "model_count": len(models),
            "adapter_id": ADAPTERS.get(name.casefold()),
            "adapter_status": "native" if name.casefold() in ADAPTERS else "not_implemented",
            "billing_classification": "unverified",
            "free_tier_claim": "claimed_by_upstream_not_verified",
            "evidence": evidence_by_provider.get(name.casefold(), []),
            "sources": ["mnfst_catalog"],
        }

    open_status_by_name = {}
    for item in open_status["providers"]:
        if isinstance(item, dict) and isinstance(item.get("provider"), str):
            open_status_by_name[item["provider"].casefold()] = item
    for slug, provider in providers.items():
        match = open_status_by_name.get(provider["name"].casefold())
        if match:
            provider["health_observation"] = {
                "status": match.get("status"),
                "free_models_count": match.get("free_models_count"),
                "max_context": match.get("max_context"),
                "verified_protocols_claimed": match.get("verified_protocols", []),
                "observed_at": open_status.get("generated_at") or open_status.get("catalog_updated_at"),
            }
            provider["sources"].append("open_free_status")

    # Keep health-only providers discoverable even if the second catalog has
    # no model records for them. Never invent model IDs from aggregate counts.
    for name, item in open_status_by_name.items():
        slug = slugify(name)
        if slug in providers:
            continue
        providers[slug] = {
            "id": slug, "name": item["provider"], "category": "discovery_only",
            "country": None, "website": None, "base_url": item.get("base_url"),
            "description": item.get("tagline", ""), "models": [],
            "model_count": 0, "adapter_id": ADAPTERS.get(name),
            "adapter_status": "native" if name in ADAPTERS else "not_implemented",
            "billing_classification": "unverified",
            "free_tier_claim": "claimed_by_upstream_not_verified",
            "evidence": [], "sources": ["open_free_status"],
            "health_observation": {
                "status": item.get("status"),
                "free_models_count": item.get("free_models_count"),
                "max_context": item.get("max_context"),
                "verified_protocols_claimed": item.get("verified_protocols", []),
                "observed_at": open_status.get("generated_at") or open_status.get("catalog_updated_at"),
            },
        }

    # Merge the separately maintained freellm-apis machine-readable directory as
    # discovery-only metadata. Its free-tier claims and verification dates are
    # untrusted inputs; this never authorizes routing or Free eligibility.
    if freellm_data is not None or freellm_models is not None:
        if not isinstance(freellm_data, list) or not isinstance(freellm_models, list):
            raise ValueError("freellm-apis providers/models must both be arrays")
        freellm_models_by_provider = {}
        for model in freellm_models:
            if not isinstance(model, dict):
                continue
            provider_id = model.get("provider_id")
            model_id = model.get("model_id")
            if isinstance(provider_id, str) and isinstance(model_id, str) and model_id.strip():
                freellm_models_by_provider.setdefault(provider_id, []).append(model)
        for item in freellm_data:
            if not isinstance(item, dict):
                continue
            provider_id = item.get("id")
            name = item.get("name")
            if not isinstance(provider_id, str) or not isinstance(name, str) or not name.strip():
                continue
            # Key by the display name, not the upstream provider ID: IDs such
            # as "mistral" and "google_gemini" differ from the canonical
            # provider names already used by the primary catalog.
            slug = slugify(name)
            if not slug:
                continue
            adapter_id = ADAPTER_IDS.get(provider_id) or ADAPTERS.get(name.casefold())
            candidate_models = []
            seen_ids = set()
            for model in freellm_models_by_provider.get(provider_id, [])[:500]:
                model_id = model.get("model_id")
                if not isinstance(model_id, str) or not model_id.strip() or model_id in seen_ids:
                    continue
                seen_ids.add(model_id)
                candidate_models.append({
                    "id": model_id.strip(),
                    "name": model_id.strip(),
                    "context": model.get("context_window"),
                    "modality": model.get("modalities", []),
                    "rate_limit": {
                        "rpm": model.get("rpm"), "rpd": model.get("rpd"),
                        "tpm": model.get("tpm"),
                    },
                    "deprecated": model.get("deprecated") is True,
                    "billing_classification": "unverified",
                    "free_tier_claim": "claimed_by_external_directory_not_verified",
                    "routable": False,
                    "sources": ["freellm_apis"],
                })
            existing = providers.get(slug)
            if existing is None:
                providers[slug] = {
                    "id": slug, "name": name.strip(), "category": "discovery_only",
                    "country": str(item.get("region") or "")[:80] or None, "website": safe_https_url(item.get("signup_url")),
                    "base_url": safe_https_url(item.get("base_url")),
                    "description": str(item.get("notes") or "")[:500],
                    "models": candidate_models, "model_count": len(candidate_models),
                    "adapter_id": adapter_id,
                    "adapter_status": "native" if adapter_id in NATIVE_ADAPTER_IDS else "not_implemented",
                    "billing_classification": "unverified",
                    "free_tier_claim": "claimed_by_external_directory_not_verified",
                    "credit_card_required_claim": item.get("credit_card_required"),
                    "last_verified_claim": item.get("last_verified"),
                    "evidence": [], "sources": ["freellm_apis"],
                }
                continue
            existing.setdefault("sources", []).append("freellm_apis")
            existing_ids = {
                model.get("id") for model in existing.get("models", [])
                if isinstance(model, dict) and isinstance(model.get("id"), str)
            }
            for model in candidate_models:
                if model["id"] not in existing_ids:
                    existing.setdefault("models", []).append(model)
                    existing_ids.add(model["id"])
            existing["model_count"] = len(existing.get("models", []))
            existing.setdefault("external_directory_claims", []).append({
                "source": "freellm_apis",
                "credit_card_required": item.get("credit_card_required"),
                "free_type": item.get("free_type"),
                "last_verified": item.get("last_verified"),
                "notes": str(item.get("notes") or "")[:500],
            })

    total_models = sum(p["model_count"] for p in providers.values())
    current_generated_at = generated_at or datetime.now(timezone.utc).isoformat()
    previous = previous if isinstance(previous, dict) else {}
    old_providers = previous.get("providers", {}) if isinstance(previous.get("providers"), dict) else {}
    new_providers = providers
    added_providers = sorted(set(new_providers) - set(old_providers))
    removed_providers = sorted(set(old_providers) - set(new_providers))
    added_models = []
    removed_models = []
    changed_providers = []
    for provider_id in sorted(set(old_providers) & set(new_providers)):
        old_provider = old_providers[provider_id]
        new_provider = new_providers[provider_id]
        old_models = {m.get("id") for m in old_provider.get("models", []) if isinstance(m, dict)}
        new_models = {m.get("id") for m in new_provider.get("models", []) if isinstance(m, dict)}
        added_models.extend({"provider": provider_id, "id": model_id} for model_id in sorted(new_models - old_models) if model_id)
        removed_models.extend({"provider": provider_id, "id": model_id} for model_id in sorted(old_models - new_models) if model_id)
        fields = ("name", "category", "website", "base_url", "description", "adapter_id", "adapter_status")
        if any(old_provider.get(field) != new_provider.get(field) for field in fields):
            changed_providers.append(provider_id)
    for provider_id in added_providers:
        added_models.extend({"provider": provider_id, "id": model.get("id")} for model in new_providers[provider_id].get("models", []) if isinstance(model, dict) and model.get("id"))
    for provider_id in removed_providers:
        removed_models.extend({"provider": provider_id, "id": model.get("id")} for model in old_providers[provider_id].get("models", []) if isinstance(model, dict) and model.get("id"))
    changes = {
        "baseline_available": bool(previous),
        "previous_generated_at": previous.get("generated_at"),
        "added_providers": added_providers,
        "removed_providers": removed_providers,
        "added_models": added_models,
        "removed_models": removed_models,
        "changed_providers": changed_providers,
        "summary": {
            "added_providers": len(added_providers),
            "removed_providers": len(removed_providers),
            "added_models": len(added_models),
            "removed_models": len(removed_models),
            "changed_providers": len(changed_providers),
        },
    }
    return {
        "schema_version": 1,
        "generated_at": current_generated_at,
        "changes": changes,
        "policy": {
            "purpose": "discovery_only",
            "automatic_free_enrollment": False,
            "billing_authority": "official_provider_documentation_and_explicit_review",
            "warning": "Upstream free-tier claims and health checks are informational, not billing guarantees.",
        },
        "sources": {
            "open_free_status": {"url": SOURCES["open_free_status"], "updated_at": open_status.get("catalog_updated_at")},
            "mnfst_catalog": {"url": SOURCES["mnfst_catalog"], "updated_at": mnfst_data.get("lastUpdated")},
            "mnfst_evidence": {"url": SOURCES["mnfst_evidence"], "records": len(evidence_rows) if isinstance(evidence_rows, list) else 0},
            "freellm_apis": {
                "providers_url": SOURCES["freellm_apis_providers"],
                "models_url": SOURCES["freellm_apis_models"],
                "license": "MIT",
                "repository": "https://github.com/khushaljethava/freellm-apis",
            },
            "freellmapi_reference": FREELLMAPI_REFERENCE,
        },
        "summary": {
            "provider_count": len(providers),
            "model_count": total_models,
            "native_adapter_count": sum(1 for p in providers.values() if p["adapter_status"] == "native"),
            "unverified_provider_count": len(providers),
        },
        "providers": dict(sorted(providers.items())),
    }


def main():
    try:
        required_sources = ("open_free_status", "mnfst_catalog", "mnfst_evidence")
        payloads = {key: fetch_json(SOURCES[key]) for key in required_sources}
        try:
            freellm_providers = fetch_json(SOURCES["freellm_apis_providers"])
            freellm_models = fetch_json(SOURCES["freellm_apis_models"])
            if not isinstance(freellm_providers, list) or not isinstance(freellm_models, list):
                raise ValueError("freellm-apis providers/models must both be arrays")
        except (OSError, ValueError, urllib.error.URLError, json.JSONDecodeError) as exc:
            # The third-party directory is additive, not a single point of failure.
            print(f"Optional freellm-apis source unavailable: {type(exc).__name__}: {exc}", file=sys.stderr)
            freellm_providers, freellm_models = [], []
        previous = {}
        try:
            previous = json.loads(OUTPUT.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            pass  # First run or unreadable old snapshot: publish a fresh baseline.
        snapshot = build_snapshot(
            payloads["open_free_status"], payloads["mnfst_catalog"], payloads["mnfst_evidence"],
            previous=previous,
            freellm_data=freellm_providers,
            freellm_models=freellm_models,
        )
        try:
            registry = json.loads(VERIFICATION_REGISTRY.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise RuntimeError("Provider verification registry is missing or invalid") from exc
        if not isinstance(registry, dict) or registry.get("schema_version") != 1:
            raise RuntimeError("Unsupported provider verification registry schema")
        snapshot = apply_verification(snapshot, registry, set(NATIVE_ADAPTER_IDS))
        if snapshot["summary"]["provider_count"] < 1:
            raise RuntimeError("Refusing to publish an empty provider snapshot")
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        temp = OUTPUT.with_suffix(".json.tmp")
        temp.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temp.replace(OUTPUT)
        print(json.dumps(snapshot["summary"], sort_keys=True))
    except (OSError, ValueError, RuntimeError, urllib.error.URLError, json.JSONDecodeError) as exc:
        print(f"Provider intelligence refresh failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
