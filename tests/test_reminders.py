"""Regression tests for the persistent reminder helpers."""

import unittest
from unittest.mock import AsyncMock, patch

from bot import reminders


class ReminderStorageTests(unittest.IsolatedAsyncioTestCase):
    async def test_add_reminder_persists_all_fields(self):
        with patch.object(reminders.db, "execute", new_callable=AsyncMock) as execute:
            await reminders.add_reminder(42, "Study", "Read chapter 2", 123456, 3)

        execute.assert_awaited_once_with(
            "INSERT OR REPLACE INTO reminders(user_id, front, back, next_due, interval_days) "
            "VALUES(?,?,?,?,?)",
            (42, "Study", "Read chapter 2", 123456, 3),
        )

    async def test_due_query_includes_exact_due_timestamp(self):
        rows = [
            {
                "user_id": 42,
                "front": "Study",
                "back": None,
                "next_due": 100,
                "interval_days": 7,
            }
        ]
        with patch.object(
            reminders.db, "fetchall", new_callable=AsyncMock, return_value=rows
        ) as fetchall:
            result = await reminders.get_due_reminders(now=100)

        self.assertEqual(result, [{
            "user_id": 42,
            "front": "Study",
            "back": None,
            "interval_days": 7,
        }])
        self.assertIn("next_due<=?", fetchall.await_args.args[0])
        self.assertEqual(fetchall.await_args.args[1], (100,))

    async def test_list_reminders_is_scoped_to_requesting_user(self):
        rows = [
            {"front": "Study", "back": "Chapter 2", "next_due": 123, "interval_days": 7}
        ]
        with patch.object(
            reminders.db, "fetchall", new_callable=AsyncMock, return_value=rows
        ) as fetchall:
            result = await reminders.list_reminders(42)

        self.assertEqual(result[0]["front"], "Study")
        self.assertIn("WHERE user_id=?", fetchall.await_args.args[0])
        self.assertEqual(fetchall.await_args.args[1], (42,))


if __name__ == "__main__":
    unittest.main()
