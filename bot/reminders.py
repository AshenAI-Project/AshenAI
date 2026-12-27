"""C5: Reminders - useful, sticky, no AI cost.

Stores reminder cards per user and a scheduler task DMs what is due.
See guide §3: C5 Reminders.
"""

import asyncio
import logging
import time
import discord
from discord import app_commands
from discord.ext import commands

from core import db, icons

log = logging.getLogger("ashen.reminders")

REMINDER_TABLE = "reminders(user_id, front, back, next_due, interval_days)"


async def add_reminder(
    user_id: int, front: str, back: str | None, next_due: int, interval_days: int = 7
) -> None:
    """Add or update a reminder card for a user."""
    await db.execute(
        "INSERT OR REPLACE INTO reminders(user_id, front, back, next_due, interval_days) "
        "VALUES(?,?,?,?,?)",
        (user_id, front, back, next_due, interval_days),
    )


async def get_due_reminders(now: int | None = None) -> list[dict]:
    """Return reminders whose next_due has passed.

    Returns list of dicts with user_id, front, back, interval_days.
    """
    if now is None:
        now = int(time.time())
    rows = await db.fetchall(
        "SELECT user_id, front, back, next_due, interval_days FROM reminders WHERE next_due<=?",
        (now,),
    )
    return [
        {
            "user_id": r["user_id"],
            "front": r["front"],
            "back": r["back"],
            "interval_days": r["interval_days"],
        }
        for r in rows
    ]


async def reset_reminder(user_id: int, front: str, interval_days: int = 7) -> None:
    """Reset a reminder's due date by interval_days."""
    new_due = int(time.time()) + interval_days * 86400
    await db.execute(
        "UPDATE reminders SET next_due=? WHERE user_id=? AND front=?",
        (new_due, user_id, front),
    )


async def remove_reminder(user_id: int, front: str) -> None:
    """Remove a specific reminder card."""
    await db.execute(
        "DELETE FROM reminders WHERE user_id=? AND front=?",
        (user_id, front),
    )


async def list_reminders(user_id: int) -> list[dict]:
    """List all reminder cards for a user."""
    rows = await db.fetchall(
        "SELECT front, back, next_due, interval_days FROM reminders WHERE user_id=?",
        (user_id,),
    )
    return [
        {
            "front": r["front"],
            "back": r["back"],
            "next_due": r["next_due"],
            "interval_days": r["interval_days"],
        }
        for r in rows
    ]


async def reminder_loop(bot) -> None:
    """Deliver due reminders by DM and reschedule them after successful delivery."""
    await bot.wait_until_ready()
    while not bot.is_closed():
        try:
            for reminder in await get_due_reminders():
                user_id = reminder["user_id"]
                front = reminder["front"]
                try:
                    user = bot.get_user(user_id) or await bot.fetch_user(user_id)
                    message = f"⏰ **Reminder:** {front}"
                    if reminder["back"]:
                        message += f"\n{reminder['back']}"
                    await user.send(message)
                    await reset_reminder(
                        user_id, front, reminder["interval_days"]
                    )
                except discord.NotFound:
                    # The account no longer exists; this reminder cannot be delivered.
                    await remove_reminder(user_id, front)
                except discord.Forbidden:
                    # Avoid retrying a blocked DM every minute; retain the reminder.
                    await db.execute(
                        "UPDATE reminders SET next_due=? WHERE user_id=? AND front=?",
                        (int(time.time()) + 86400, user_id, front),
                    )
                    log.warning("reminder DM blocked user=%s", user_id)
                except discord.HTTPException as exc:
                    # Leave it due so a transient Discord failure is retried next cycle.
                    log.warning(
                        "reminder DM failed user=%s status=%s",
                        user_id,
                        getattr(exc, "status", None),
                    )
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("reminder scheduler failed")
        await asyncio.sleep(60)

