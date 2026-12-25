"""Per-user, per-channel conversation memory. Every query filters by user_id."""
import time

from . import db

MAX_STORED = 200  # per user per scope; older rows are pruned to protect your 1 GB disk


async def add(user_id: int, scope: str, role: str, content: str) -> int:
    message_id = await db.insert_id(
        "INSERT INTO messages(user_id, scope, role, content, created_at) VALUES(?,?,?,?,?)",
        (user_id, scope, role, content, int(time.time())),
    )
    await db.execute(
        "DELETE FROM messages WHERE user_id=? AND scope=? AND id NOT IN "
        "(SELECT id FROM messages WHERE user_id=? AND scope=? ORDER BY id DESC LIMIT ?)",
        (user_id, scope, user_id, scope, MAX_STORED),
    )
    return message_id


async def recent(user_id: int, scope: str, limit: int) -> list[dict]:
    rows = await db.fetchall(
        "SELECT role, content FROM messages WHERE user_id=? AND scope=? ORDER BY id DESC LIMIT ?",
        (user_id, scope, limit),
    )
    out = [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]
    while out and out[0]["role"] != "user":  # some providers require the first turn to be 'user'
        out.pop(0)
    return out


async def context_for_assistant(
    user_id: int, scope: str, assistant_id: int, limit: int, *, include_assistant: bool
) -> list[dict] | None:
    """Return history ending at one exact assistant row, never a newer turn."""
    target = await db.fetchone(
        "SELECT id FROM messages WHERE id=? AND user_id=? AND scope=? AND role='assistant'",
        (assistant_id, user_id, scope),
    )
    if not target:
        return None
    rows = await db.fetchall(
        "SELECT role, content FROM messages WHERE user_id=? AND scope=? AND id<=? "
        "ORDER BY id DESC LIMIT ?",
        (user_id, scope, assistant_id, max(1, limit + (0 if include_assistant else 1))),
    )
    out = [{ "role": r["role"], "content": r["content"] } for r in reversed(rows)]
    while out and out[0]["role"] != "user":
        out.pop(0)
    if not include_assistant and out and out[-1]["role"] == "assistant":
        out.pop()
    return out


async def find_assistant_near(
    user_id: int, scope: str, created_at: int, tolerance: int = 30
) -> int | None:
    """Resolve a legacy reply only when one assistant row uniquely matches its timestamp."""
    rows = await db.fetchall(
        "SELECT id FROM messages WHERE user_id=? AND scope=? AND role='assistant' "
        "AND created_at BETWEEN ? AND ? ORDER BY ABS(created_at-?) LIMIT 2",
        (user_id, scope, created_at - tolerance, created_at + tolerance, created_at),
    )
    return rows[0]["id"] if len(rows) == 1 else None


async def replace_assistant(
    user_id: int, scope: str, assistant_id: int, content: str
) -> bool:
    """Replace one mapped assistant turn, scoped to its owner and conversation."""
    changed = await db.execute(
        "UPDATE messages SET content=?, created_at=? "
        "WHERE id=? AND user_id=? AND scope=? AND role='assistant'",
        (content, int(time.time()), assistant_id, user_id, scope),
    )
    return changed == 1


async def replace_last_assistant(user_id: int, scope: str, content: str) -> None:
    """Compatibility helper for callers that intentionally target the latest turn."""
    row = await db.fetchone(
        "SELECT id FROM messages WHERE user_id=? AND scope=? AND role='assistant' ORDER BY id DESC LIMIT 1",
        (user_id, scope),
    )
    if row:
        await replace_assistant(user_id, scope, row["id"], content)
    else:
        await add(user_id, scope, "assistant", content)


async def clear(user_id: int, scope: str) -> int:
    return await db.execute("DELETE FROM messages WHERE user_id=? AND scope=?", (user_id, scope))


async def pop_last(user_id: int, scope: str, role: str) -> None:
    await db.execute(
        "DELETE FROM messages WHERE id=(SELECT id FROM messages "
        "WHERE user_id=? AND scope=? AND role=? ORDER BY id DESC LIMIT 1)",
        (user_id, scope, role),
    )


async def export_markdown(user_id: int, scope: str, limit: int = 200) -> str:
    """A Markdown file of one conversation, for /export (guide A6)."""
    rows = await db.fetchall(
        "SELECT role, content, created_at FROM messages WHERE user_id=? AND scope=? "
        "ORDER BY id DESC LIMIT ?",
        (user_id, scope, limit),
    )
    if not rows:
        return ""
    lines = [f"# AshenAI export — {scope} — {len(rows)} messages", ""]
    for r in reversed(rows):
        who = "You" if r["role"] == "user" else "AI"
        stamp = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(r["created_at"]))
        lines.append(f"**{who}:** ({stamp})")
        lines.append(r["content"])
        lines.append("")
    return "\n".join(lines)


async def purge_expired(now: int | None = None) -> int:
    """Delete messages older than each user's retention_days (guide F2).

    Users with retention_days 0 (forever) or no users row are kept.
    """
    now = now or int(time.time())
    return await db.execute(
        "DELETE FROM messages WHERE id IN ("
        "SELECT m.id FROM messages m JOIN users u ON u.user_id=m.user_id "
        "WHERE u.retention_days>0 AND m.created_at < ? - u.retention_days*86400)",
        (now,),
    )


async def purge_user(user_id: int, now: int | None = None) -> int:
    """Apply one user's retention setting right now (used by /retention).

    retention_days 0 means forever: nothing is deleted.
    """
    row = await db.fetchone("SELECT retention_days FROM users WHERE user_id=?", (user_id,))
    days = int(row["retention_days"]) if row and row["retention_days"] else 0
    if days <= 0:
        return 0
    now = now or int(time.time())
    return await db.execute(
        "DELETE FROM messages WHERE user_id=? AND created_at < ?",
        (user_id, now - days * 86400),
    )
