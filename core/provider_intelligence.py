"""Read-only access to the periodically refreshed provider discovery snapshot."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

SNAPSHOT_PATH = Path(__file__).resolve().parents[1] / "data" / "provider-intelligence.json"


@lru_cache(maxsize=1)
def snapshot() -> dict:
    try:
        payload = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {
            "schema_version": 1,
            "generated_at": None,
            "policy": {"purpose": "discovery_only", "automatic_free_enrollment": False},
            "summary": {"provider_count": 0, "model_count": 0, "native_adapter_count": 0},
            "providers": {},
            "refresh_status": "not_yet_generated",
        }
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        return {
            "schema_version": 1, "generated_at": None,
            "policy": {"purpose": "discovery_only", "automatic_free_enrollment": False},
            "summary": {"provider_count": 0, "model_count": 0, "native_adapter_count": 0},
            "providers": {}, "refresh_status": "invalid_snapshot",
        }
    payload["refresh_status"] = "available"
    return payload
