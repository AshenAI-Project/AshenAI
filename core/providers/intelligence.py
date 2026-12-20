"""Service-aware provider discovery for chat, image generation and Great Sage TTS.

Discovery is informational. Only entries backed by a native adapter are
connectable; billing is never inferred from community catalogs.
"""
from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from core import config
from core.llm_adapters import NATIVE_ADAPTER_IDS, bifrost_base_url
from .catalog import IMAGE_PROVIDERS, VOICE_PROVIDERS
from core.provider_branding import logo_url as provider_logo_url

# Research candidates have public API documentation but no AshenAI adapter.
# No model IDs or billing claims are invented for them.
MEDIA_CANDIDATES = {
    "image": (

        {"id": "replicate", "name": "Replicate", "documentation_url": "https://replicate.com/docs",
         "description": "Hosted model API candidate; each image model needs a verified adapter contract."},
        {"id": "runware", "name": "Runware", "documentation_url": "https://runware.ai/docs",
         "description": "Unified image inference API candidate; adapter, exact model IDs and billing need verification."},
        {"id": "black-forest-labs", "name": "Black Forest Labs", "documentation_url": "https://docs.bfl.ai/",
         "description": "FLUX API candidate; endpoint, model availability and billing need verification."},
    ),
    "voice": (
        {"id": "elevenlabs", "name": "ElevenLabs", "documentation_url": "https://elevenlabs.io/docs",
         "description": "TTS API candidate; not selectable while Great Sage voice remains locked."},
        {"id": "cartesia", "name": "Cartesia", "documentation_url": "https://docs.cartesia.ai/",
         "description": "TTS API candidate; adapter and speech-quality verification required."},
        {"id": "openai-tts", "name": "OpenAI Realtime Audio", "documentation_url": "https://platform.openai.com/docs/guides/realtime",
         "description": "Realtime speech-output candidate; review the current Realtime API contract and voice consistency before adapter work."},
        {"id": "google-tts", "name": "Google Cloud Text-to-Speech", "documentation_url": "https://cloud.google.com/text-to-speech/docs",
         "description": "TTS API candidate; adapter and voice-consistency verification required."},
        {"id": "azure-speech", "name": "Azure AI Speech", "documentation_url": "https://learn.microsoft.com/azure/ai-services/speech-service/",
         "description": "TTS API candidate; adapter and voice-consistency verification required."},
    ),
}

DOCS = {
    "bifrost": "https://docs.getbifrost.ai/providers/supported-providers/openai",
    "fal": "https://fal.ai/models/fal-ai/flux/schnell/api",
    "cloudflare": "https://developers.cloudflare.com/workers-ai/",
    "zhipu": "https://open.bigmodel.cn/dev/api",
    "aihorde": "https://aihorde.net/api/",
    "deepgram": "https://developers.deepgram.com/docs/text-to-speech",
}


def _safe_https(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = urlparse(value.strip())
    except ValueError:
        return None
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        return None
    return value.strip()


def _count(value: Any) -> int:
    try:
        return max(0, min(int(value), 100000))
    except (TypeError, ValueError, OverflowError):
        return 0


def _bifrost_is_configured() -> bool:
    if not config.BIFROST_URL:
        return False
    try:
        bifrost_base_url()
        return True
    except ValueError:
        return False


def _chat_catalog(snapshot: dict) -> dict:
    rows = []
    discovered = snapshot.get("providers", {})
    if not isinstance(discovered, dict):
        discovered = {}
    for key, item in discovered.items():
        if not isinstance(key, str) or not isinstance(item, dict):
            continue
        adapter_id = item.get("adapter_id")
        native = (
            item.get("adapter_status") == "native"
            and isinstance(adapter_id, str)
            and adapter_id in NATIVE_ADAPTER_IDS
            and (adapter_id != "bifrost" or _bifrost_is_configured())
        )
        raw_models = item.get("models", [])
        models = []
        if isinstance(raw_models, list):
            for model in raw_models[:500]:
                if not isinstance(model, dict) or not isinstance(model.get("id"), str):
                    continue
                models.append({
                    "id": model["id"][:160],
                    "name": str(model.get("name") or model["id"])[:160],
                    "context": str(model.get("context") or "")[:40],
                    "modality": str(model.get("modality") or "unknown")[:80],
                    "billingClassification": str(model.get("billing_classification") or "unverified")[:40],
                    "capabilityEvidence": {
                        "textGeneration": "supported" if native else "not_tested",
                        "streaming": "supported" if native else "not_tested",
                        "visionInput": "not_tested",
                        "toolCalling": "not_tested",
                        "modelAvailability": "not_tested",
                        "source": "native_adapter_registry" if native else "discovery_metadata_only",
                    },
                    "routable": False,
                })
        rows.append({
            "id": key[:80],
            "name": str(item.get("name") or key)[:100],
            "logoUrl": provider_logo_url(adapter_id or key),
            "description": str(item.get("description") or "")[:400],
            "website": _safe_https(item.get("website")),
            "adapterId": adapter_id[:80] if isinstance(adapter_id, str) else None,
            "adapterStatus": "native" if native else "adapter_needed",
            "connectionStatus": "connectable" if native else "discovery_only",
            "billingClassification": str(item.get("billing_classification") or "unverified")[:40],
            "modelCount": _count(item.get("model_count", len(models))),
            "models": models,
            "source": "community_chat_catalog",
        })
    if _bifrost_is_configured() and not any(row["id"] == "bifrost" for row in rows):
        rows.append({
            "id": "bifrost",
            "name": "Bifrost",
            "logoUrl": provider_logo_url("bifrost"),
            "description": "Owner-configured OpenAI-compatible gateway. Connect with your own sk-bf-* virtual key; Paid mode is required.",
            "website": "https://getbifrost.ai/",
            "documentationUrl": "https://docs.getbifrost.ai/features/governance/virtual-keys",
            "adapterId": "bifrost",
            "adapterStatus": "native",
            "connectionStatus": "connectable",
            "billingClassification": "user_managed_virtual_key",
            "modelCount": 0,
            "models": [],
            "source": "ashenai_owner_configured_gateway",
        })
    rows.sort(key=lambda row: row["name"].casefold())
    return {
        "status": str(snapshot.get("refresh_status") or "unknown"),
        "generatedAt": (
            snapshot.get("generated_at")[:80]
            if isinstance(snapshot.get("generated_at"), str) else None
        ),
        "providerCount": len(rows),
        "modelCount": sum(row["modelCount"] for row in rows),
        "providers": rows,
    }


def _media_catalog(service: str, registry: dict) -> dict:
    rows = []
    for key, spec in registry.items():
        if key == "bifrost" and not _bifrost_is_configured():
            continue
        rows.append({
            "id": key,
            "name": spec.name,
            "logoUrl": _safe_https(spec.logo_url),
            "description": spec.description,
            "documentationUrl": DOCS.get(key),
            "adapterStatus": "native",
            "connectionStatus": "connectable",
            "billingClassification": "usage_based" if key == "fal" else "unverified",
            "billingEvidenceUrl": "https://fal.ai/models/fal-ai/flux/schnell" if key == "fal" else None,
            "freeEligibility": "not_free_allowlisted" if key == "fal" else "unverified",
            "modelCount": len(spec.models),
            "models": [{
                "id": model,
                "name": label,
                "capabilityEvidence": {
                    "imageGeneration": "supported" if service == "image" else "not_tested",
                    "imageEditing": "not_tested",
                    "textToSpeech": "supported" if service == "voice" else "not_tested",
                    "speechToText": "unsupported" if service == "voice" else "not_tested",
                    "modelAvailability": "not_tested",
                    "source": "native_adapter_registry",
                },
                "routable": False,
            } for model, label in spec.models],
            "source": "ashenai_native_registry",
            "greatSageVoiceLocked": service == "voice",
        })
    for candidate in MEDIA_CANDIDATES[service]:
        rows.append({
            **candidate,
            "adapterStatus": "adapter_needed",
            "connectionStatus": "discovery_only",
            "billingClassification": "unverified",
            "modelCount": 0,
            "models": [],
            "source": "official_documentation_research_candidate",
            "greatSageVoiceLocked": service == "voice",
        })
    return {
        "status": "native_registry_and_research_candidates",
        "providerCount": len(rows),
        "connectableCount": sum(row["connectionStatus"] == "connectable" for row in rows),
        "candidateCount": sum(row["connectionStatus"] == "discovery_only" for row in rows),
        "providers": rows,
    }


def service_catalog(snapshot: dict | None = None) -> dict:
    """Build safe, service-specific catalogs without mixing capabilities."""
    snapshot = snapshot if isinstance(snapshot, dict) else {}
    return {
        "chat": _chat_catalog(snapshot),
        "image": _media_catalog("image", IMAGE_PROVIDERS),
        "voice": _media_catalog("voice", VOICE_PROVIDERS),
        "policy": {
            "discoveryOnlyByDefault": True,
            "automaticFreeEnrollment": False,
            "candidateProvidersConnectable": False,
            "greatSageVoiceLocked": True,
        },
    }
