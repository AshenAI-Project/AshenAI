"""Daily caps and the monthly token budget. They protect users from surprise
provider bills. Token totals only include what the provider reports; unknown
stays unknown (guide F4)."""

import time
import uuid
from datetime import datetime, timezone

from . import config, db, icons


def day_start() -> int:
    t = time.gmtime()
    return int(time.time()) - (t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec)


def month_start() -> int:
    now = datetime.now(timezone.utc)
    return int(
        now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()
    )


async def month_tokens(user_id: int) -> int:
    row = await db.fetchone(
        "SELECT COALESCE(SUM(COALESCE(input_tokens,0) + COALESCE(output_tokens,0)),0) AS t "
        "FROM usage WHERE user_id=? AND created_at>=?",
        (user_id, month_start()),
    )
    return int(row["t"])


async def budget_state(user_id: int) -> tuple[str | None, str | None]:
    """(blocked, warning) from the user's monthly token budget (guide F4).

    Stops at 100 percent, warns at 80. Tokens are an estimate: responses where
    the provider reported no token count are not included.
    """
    row = await db.fetchone(
        "SELECT monthly_token_budget FROM users WHERE user_id=?", (user_id,)
    )
    budget = (
        int(row["monthly_token_budget"]) if row and row["monthly_token_budget"] else 0
    )
    if budget <= 0:
        return None, None
    used = await month_tokens(user_id)
    if used >= budget:
        return (
            f"Monthly token budget reached ({used:,} of {budget:,} estimated tokens). "
            "It resets on the 1st. Use `/budget` to raise or clear it.",
            None,
        )
    if used >= budget * 0.8:
        return (
            None,
            icons.custom("warn", "⚠️")
            + f" estimated {used:,}/{budget:,} monthly tokens used",
        )
    return None, None


MAX_OUTPUT_TOKENS_DEFAULT = 2048
MAX_OUTPUT_TOKENS_MIN = 128
MAX_OUTPUT_TOKENS_MAX = 8192


def _max_output_tokens_key(user_id: int) -> str:
    return f"ai_max_output_tokens:v1:{int(user_id)}"


def estimate_text_tokens(value: str) -> int:
    """Conservative text estimate used only when a provider omits usage metadata.

    ASCII text is budgeted at roughly one token per three characters; non-ASCII
    code points are budgeted at two tokens each to avoid undercounting CJK/emoji.
    """
    if not isinstance(value, str) or not value:
        return 0
    ascii_chars = sum(ord(char) < 128 for char in value)
    non_ascii_chars = len(value) - ascii_chars
    return (ascii_chars + 2) // 3 + non_ascii_chars * 2


def estimate_message_tokens(messages) -> int:
    """Estimate text tokens in a chat payload without serializing credentials or objects."""
    total = 0
    def visit(value):
        nonlocal total
        if isinstance(value, str):
            total += estimate_text_tokens(value)
        elif isinstance(value, dict):
            for key, child in value.items():
                if str(key).lower() in {"content", "text", "prompt", "input", "system"}:
                    visit(child)
                elif isinstance(child, (dict, list, tuple)):
                    visit(child)
        elif isinstance(value, (list, tuple)):
            for child in value:
                visit(child)
    visit(messages)
    return total


def estimate_usage(messages, output_text: str) -> dict[str, int]:
    """Return conservative input/output token estimates when provider usage is absent."""
    return {
        "input_tokens": estimate_message_tokens(messages),
        "output_tokens": estimate_text_tokens(output_text),
    }


def complete_usage(usage, messages, output_text: str) -> dict[str, int]:
    """Fill missing provider usage fields with conservative text-based estimates."""
    estimated = estimate_usage(messages, output_text)
    result = dict(usage) if isinstance(usage, dict) else {}
    for field, value in estimated.items():
        camel_field = "inputTokens" if field == "input_tokens" else "outputTokens"
        reported = result.get(field, result.get(camel_field))
        if not isinstance(reported, int) or isinstance(reported, bool) or reported < 0:
            result[field] = value
    return result


async def configured_max_output_tokens(user_id: int) -> int:
    row = await db.fetchone(
        "SELECT value FROM meta WHERE key=?", (_max_output_tokens_key(user_id),)
    )
    try:
        value = int(row["value"]) if row and row["value"] is not None else MAX_OUTPUT_TOKENS_DEFAULT
    except (KeyError, TypeError, ValueError, IndexError):
        value = MAX_OUTPUT_TOKENS_DEFAULT
    return max(MAX_OUTPUT_TOKENS_MIN, min(MAX_OUTPUT_TOKENS_MAX, value))


async def set_max_output_tokens(user_id: int, value: int) -> None:
    cap = int(value)
    if cap < MAX_OUTPUT_TOKENS_MIN or cap > MAX_OUTPUT_TOKENS_MAX:
        raise ValueError(
            f"Output token limit must be between {MAX_OUTPUT_TOKENS_MIN} and {MAX_OUTPUT_TOKENS_MAX}."
        )
    await db.execute(
        "INSERT INTO meta(key,value) VALUES(?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (_max_output_tokens_key(user_id), str(cap)),
    )


async def output_token_cap(user_id: int, messages, *, request_count: int = 1) -> int:
    """Bound output by the user's configured cap and remaining daily/monthly token budget.

    Prompt estimates are deducted for each concurrent comparison request. A zero
    result means the request cannot safely fit within the remaining token budget.
    """
    count = max(1, min(2, int(request_count)))
    request_count_today, used_today = await today(user_id)
    if request_count_today + count > config.DAILY_REQUEST_CAP:
        return 0
    remaining = max(0, config.DAILY_TOKEN_CAP - used_today)
    user_row = await db.fetchone(
        "SELECT monthly_token_budget FROM users WHERE user_id=?", (user_id,)
    )
    monthly_budget = int(user_row["monthly_token_budget"] or 0) if user_row else 0
    if monthly_budget > 0:
        remaining = min(remaining, max(0, monthly_budget - await month_tokens(user_id)))
    prompt_tokens = estimate_message_tokens(messages) * count
    per_request_remaining = max(0, (remaining - prompt_tokens) // count)
    return min(await configured_max_output_tokens(user_id), per_request_remaining)


async def reserve_personal_budget(
    user_id: int, messages, *, request_count: int = 1, now: int | None = None
) -> tuple[int, str | None]:
    """Atomically reserve daily/monthly capacity before a personal BYOK request.

    The returned output cap is safe against concurrent requests on this SQLite
    database. Reservations expire after two hours if a process crashes; normal
    completion settles usage and releases unused capacity in the same transaction.
    """
    timestamp = int(now if now is not None else time.time())
    count = max(1, min(2, int(request_count)))
    prompt_tokens = estimate_message_tokens(messages)
    configured = await configured_max_output_tokens(user_id)
    reservation_id = uuid.uuid4().hex
    cap = await db.reserve_personal_budget(
        reservation_id,
        int(user_id),
        timestamp - (timestamp % 86400),
        month_start(),
        count,
        prompt_tokens,
        configured,
        config.DAILY_REQUEST_CAP,
        config.DAILY_TOKEN_CAP,
        timestamp,
        7200,
    )
    if cap <= 0:
        return 0, None
    return cap, reservation_id


async def warning(user_id: int) -> str | None:
    _, w = await budget_state(user_id)
    return w


async def today(user_id: int) -> tuple[int, int]:
    row = await db.fetchone(
        "SELECT COUNT(*) AS n, "
        "COALESCE(SUM(COALESCE(input_tokens,0) + COALESCE(output_tokens,0)),0) AS t "
        "FROM usage WHERE user_id=? AND created_at>=?",
        (user_id, day_start()),
    )
    return int(row["n"]), int(row["t"])


async def check(user_id: int) -> str | None:
    n, t = await today(user_id)
    if n >= config.DAILY_REQUEST_CAP:
        return f"Daily request limit reached ({config.DAILY_REQUEST_CAP}). It resets at 00:00 UTC."
    if t >= config.DAILY_TOKEN_CAP:
        return f"Daily token limit reached ({config.DAILY_TOKEN_CAP:,}). It resets at 00:00 UTC."
    blocked, _ = await budget_state(user_id)
    return blocked
