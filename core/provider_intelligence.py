"""Read-only access to the periodically refreshed provider discovery snapshot.

The snapshot is small and is atomically replaced by the scheduled updater. Cache
it by file metadata rather than forever so a long-running bot notices refreshes
without a restart.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

SNAPSHOT_PATH = Path(__file__).resolve().parents[1] / "data" / "provider-intelligence.json"


def _fallback(status: str) -> dict:
    return {
        "schema_version": 1,
        "generated_at": None,
        "policy": {"purpose": "discovery_only", "automatic_free_enrollment": False},
        "summary": {"provider_count": 0, "model_count": 0, "native_adapter_count": 0},
        "providers": {},
        "refresh_status": status,
    }


@lru_cache(maxsize=2)
def _read_snapshot(_mtime_ns: int, _size: int) -> dict[str, Any]:
    """Read once per file version; the metadata arguments form the cache key."""
    try:
        payload = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return _fallback("unavailable")

    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        return _fallback("invalid_snapshot")
    providers = payload.get("providers")
    if not isinstance(providers, dict):
        return _fallback("invalid_snapshot")

    # Treat the generated file as data, never as trusted executable config.
    safe_providers = {}
    for key, provider in providers.items():
        if not isinstance(key, str) or not isinstance(provider, dict):
            continue
        models = provider.get("models", [])
        if not isinstance(models, list):
            models = []
        provider_copy = dict(provider)
        provider_copy["models"] = [
            model for model in models
            if isinstance(model, dict) and isinstance(model.get("id"), str)
        ]
        safe_providers[key] = provider_copy

    result = dict(payload)
    result["providers"] = safe_providers
    result["refresh_status"] = "available"
    return result


def snapshot() -> dict:
    """Return the latest valid snapshot, reloading after an atomic file update."""
    try:
        stat = SNAPSHOT_PATH.stat()
    except OSError:
        return _fallback("not_yet_generated")
    return _read_snapshot(stat.st_mtime_ns, stat.st_size)


def _cache_clear() -> None:
    _read_snapshot.cache_clear()


# Preserve the familiar test/debug hook used by existing callers.
snapshot.cache_clear = _cache_clear
