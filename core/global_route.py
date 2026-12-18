"""Persistent request and token reservations for the operator-owned Discord free route.

Personal BYOK and dashboard traffic never reserve this shared allowance.
"""
from __future__ import annotations

import math
import uuid
from datetime import datetime, timezone

from core import config, db

_REQUEST_KEY = "global_route_request_cap"
_TOKEN_KEY = "global_route_token_cap"
_EVENT_NAME = "global_route_request"
_MAX_OUTPUT_TOKENS = 2048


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


def _input_token_reserve(messages: list) -> int:
    """Conservative character-based input estimate plus per-message overhead."""
    characters = sum(len(str(item.get("content", ""))) for item in messages if isinstance(item, dict))
    return max(1, math.ceil(characters / 2) + 4 * len(messages))


async def usage_snapshot(now: int | None = None) -> dict[str, int]:
    start = utc_day_start(now)
    limits = await get_limits()
    requests = await db.fetchone(
        "SELECT COUNT(*) AS n FROM global_route_reservations WHERE created_at>=?",
        (start,),
    )
    tokens = await db.fetchone(
        "SELECT COALESCE(SUM(COALESCE(actual_tokens,reserved_tokens)),0) AS n, "
        "COALESCE(SUM(CASE WHEN actual_tokens IS NOT NULL THEN actual_tokens ELSE 0 END),0) AS reported, "
        "COALESCE(SUM(CASE WHEN actual_tokens IS NULL THEN reserved_tokens ELSE 0 END),0) AS reserved "
        "FROM global_route_reservations WHERE created_at>=?",
        (start,),
    )
    return {
        "requests": int(requests["n"] or 0),
        "tokens": int(tokens["n"] or 0),
        "reported_tokens": int(tokens["reported"] or 0),
        "reserved_tokens": int(tokens["reserved"] or 0),
        "request_limit": limits["requests"],
        "token_limit": limits["tokens"],
        "concurrent_limit": limits["concurrent"],
    }


async def reserve_request(
    user_id: int, messages: list, now: int | None = None
) -> tuple[bool, str | None, str | None, int]:
    """Atomically reserve one request and its input/output token budget.

    The shared route caps output at 2,048 tokens (or the smaller remaining
    budget). Unknown usage is charged at the reservation estimate, avoiding
    unmetered requests when an upstream omits usage metadata.
    """
    timestamp = int(now if now is not None else datetime.now(timezone.utc).timestamp())
    start = utc_day_start(timestamp)
    limits = await get_limits()
    input_tokens = _input_token_reserve(messages)
    reservation_id = uuid.uuid4().hex

    # Both request and token capacity are checked in the same INSERT statement.
    # The sum includes actual completed usage and still-open reservations.
    inserted = await db.execute(
        "INSERT INTO global_route_reservations("
        "reservation_id,user_id,reserved_tokens,created_at) "
        "SELECT ?,?,?,? WHERE "
        "(SELECT COUNT(*) FROM global_route_reservations WHERE created_at>=?) < ? "
        "AND "
        "(SELECT COALESCE(SUM(COALESCE(actual_tokens,reserved_tokens)),0) "
        "FROM global_route_reservations WHERE created_at>=?) + "
        "MIN(?, MAX(0, ? - (SELECT COALESCE(SUM(COALESCE(actual_tokens,reserved_tokens)),0) "
        "FROM global_route_reservations WHERE created_at>=?) - ?)) + ? <= ?",
        (
            reservation_id, int(user_id), input_tokens, timestamp,
            start, limits["requests"],
            start, _MAX_OUTPUT_TOKENS, limits["tokens"], start, input_tokens,
            input_tokens, limits["tokens"],
        ),
    )
    if not inserted:
        snapshot = await usage_snapshot(timestamp)
        if snapshot["requests"] >= snapshot["request_limit"]:
            return False, (
                "The shared Discord free-route request limit has been reached for today. "
                "Try again after the 00:00 UTC reset or connect your own provider key with /setup."
            ), None, 0
        return False, (
            "The shared Discord free-route token budget has been reached for today. "
            "Try again after the 00:00 UTC reset or connect your own provider key with /setup."
        ), None, 0

    # The same remaining-budget expression determines the actual output cap.
    used = await db.fetchone(
        "SELECT COALESCE(SUM(COALESCE(actual_tokens,reserved_tokens)),0) AS n "
        "FROM global_route_reservations WHERE created_at>=? AND reservation_id<>?",
        (start, reservation_id),
    )
    remaining = max(0, limits["tokens"] - int(used["n"] or 0) - input_tokens)
    max_output_tokens = min(_MAX_OUTPUT_TOKENS, remaining)
    if max_output_tokens <= 0:
        await db.execute(
            "DELETE FROM global_route_reservations WHERE reservation_id=?",
            (reservation_id,),
        )
        return False, (
            "The shared Discord free-route token budget has no remaining output capacity today. "
            "Try again after the 00:00 UTC reset or connect your own provider key with /setup."
        ), None, 0
    # Keep the persisted reservation equal to the input estimate plus the
    # bounded output allowance actually sent to OpenRouter.
    await db.execute(
        "UPDATE global_route_reservations SET reserved_tokens=? WHERE reservation_id=?",
        (input_tokens + max_output_tokens, reservation_id),
    )
    return True, None, reservation_id, max_output_tokens


async def complete_request(reservation_id: str, usage: tuple | None) -> None:
    """Replace the estimate with actual provider usage; unknown usage stays reserved."""
    row = await db.fetchone(
        "SELECT reserved_tokens FROM global_route_reservations WHERE reservation_id=?",
        (reservation_id,),
    )
    if not row:
        return
    actual = None
    if usage and len(usage) == 2 and all(value is not None for value in usage):
        try:
            actual = max(0, int(usage[0])) + max(0, int(usage[1]))
        except (TypeError, ValueError, OverflowError):
            actual = None
    if actual is None:
        actual = int(row["reserved_tokens"] or 0)
    await db.execute(
        "UPDATE global_route_reservations SET actual_tokens=?, completed_at=? "
        "WHERE reservation_id=?",
        (actual, int(datetime.now(timezone.utc).timestamp()), reservation_id),
    )
