"""Persistent limits for the operator-owned Discord-only OpenRouter free route.

Personal BYOK and dashboard traffic never reserve this shared allowance.
"""
from __future__ import annotations

from datetime import datetime, timezone

from core import config, db

_REQUEST_KEY = "global_route_request_cap"
_TOKEN_KEY = "global_route_token_cap"
_EVENT_NAME = "global_route_request"


def utc_day_start(now: int | None = None) -> int:
    moment = datetime.fromtimestamp(now, timezone.utc) if now is not None else datetime.now(timezone.utc)
    return int(moment.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())


async def _get_limit(key: str, default: int) -> int:
    row = await db.fetchone("SELECT value FROM meta WHERE key=?", (key,))
    try:
        value = int(row["value"]) if row and row["value"] is not None else int(default)
    except (KeyError, TypeError, ValueError):
        value = int(default)
    return max(1, value)


async def get_limits() -> dict[str, int]:
    return {
        "requests": await _get_limit(_REQUEST_KEY, config.OPENROUTER_GLOBAL_REQUEST_CAP),
        "tokens": await _get_limit(_TOKEN_KEY, config.OPENROUTER_GLOBAL_TOKEN_CAP),
        "concurrent": max(1, int(config.OPENROUTER_GLOBAL_CONCURRENT)),
    }


async def set_limit(kind: str, value: int) -> int:
    if kind not in {"requests", "tokens"}:
        raise ValueError("Unsupported global route limit.")
    value = int(value)
    if not 1 <= value <= 10_000_000:
        raise ValueError("Limit must be between 1 and 10,000,000.")
    key = _REQUEST_KEY if kind == "requests" else _TOKEN_KEY
    await db.execute(
        "INSERT INTO meta(key,value) VALUES(?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)),
    )
    return value


async def usage_snapshot(now: int | None = None) -> dict[str, int]:
    start = utc_day_start(now)
    limits = await get_limits()
    requests = await db.fetchone(
        "SELECT COUNT(*) AS n FROM events WHERE name=? AND created_at>=?",
        (_EVENT_NAME, start),
    )
    tokens = await db.fetchone(
        "SELECT COALESCE(SUM(COALESCE(input_tokens,0)+COALESCE(output_tokens,0)),0) AS n "
        "FROM usage WHERE request_source='global_free' AND created_at>=?",
        (start,),
    )
    return {
        "requests": int(requests["n"] or 0),
        "tokens": int(tokens["n"] or 0),
        "request_limit": limits["requests"],
        "token_limit": limits["tokens"],
        "concurrent_limit": limits["concurrent"],
    }


async def reserve_request(user_id: int, now: int | None = None) -> tuple[bool, str | None]:
    """Reserve one shared request atomically; failed attempts consume a request."""
    timestamp = int(now if now is not None else datetime.now(timezone.utc).timestamp())
    start = utc_day_start(timestamp)
    limits = await get_limits()
    token_row = await db.fetchone(
        "SELECT COALESCE(SUM(COALESCE(input_tokens,0)+COALESCE(output_tokens,0)),0) AS n "
        "FROM usage WHERE request_source='global_free' AND created_at>=?",
        (start,),
    )
    used_tokens = int(token_row["n"] or 0)
    if used_tokens >= limits["tokens"]:
        return False, (
            "The shared Discord free-route token budget has been reached for today. "
            "Try again after the 00:00 UTC reset or connect your own provider key with /setup."
        )

    # One INSERT ... SELECT performs the cap check and reservation as a single
    # SQLite write statement, so simultaneous requests cannot exceed the cap.
    inserted = await db.execute(
        "INSERT INTO events(user_id,name,created_at) "
        "SELECT ?,?,? WHERE "
        "(SELECT COUNT(*) FROM events WHERE name=? AND created_at>=?) < ?",
        (int(user_id), _EVENT_NAME, timestamp, _EVENT_NAME, start, limits["requests"]),
    )
    if not inserted:
        return False, (
            "The shared Discord free-route request limit has been reached for today. "
            "Try again after the 00:00 UTC reset or connect your own provider key with /setup."
        )
    # Keep this lightweight event ledger bounded.
    await db.execute(
        "DELETE FROM events WHERE name=? AND created_at<?",
        (_EVENT_NAME, start - 7 * 86400),
    )
    return True, None
