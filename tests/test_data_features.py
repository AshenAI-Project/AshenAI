"""Regression tests for profiles, reminders, and the privacy center."""

import os
import tempfile
import unittest
from types import SimpleNamespace

from core import db
from bot.reminders import add_reminder, get_due_reminders, list_reminders, reminder_loop
from bot.profiles_cog import ProfilesCog
from bot.privacy_cog import (
    DeleteConfirmView,
    PrivacyCenterCog,
    PrivacyView,
    delete_user_data,
)


class DataFeatureTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tempdir.name, "features.db")
        self.old_path = db.config.DB_PATH
        db.config.DB_PATH = self.db_path
        await db.init()

    async def asyncTearDown(self):
        db.close()
        db.config.DB_PATH = self.old_path
        self.tempdir.cleanup()

    async def test_profiles_and_reminders_tables_exist(self):
        rows = await db.fetchall(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
        names = {row["name"] for row in rows}
        self.assertIn("profiles", names)
        self.assertIn("reminders", names)

    async def test_reminder_round_trip_uses_sqlite_rows_safely(self):
        await add_reminder(101, "Renew domain", "Check registrar", 100, 7)
        listed = await list_reminders(101)
        due = await get_due_reminders(now=101)
        self.assertEqual(listed[0]["back"], "Check registrar")
        self.assertEqual(due[0]["back"], "Check registrar")
        self.assertEqual(due[0]["front"], "Renew domain")

    async def test_reminder_scheduler_delivers_and_reschedules(self):
        import asyncio
        from unittest.mock import AsyncMock, patch

        user = SimpleNamespace(send=AsyncMock())
        bot = SimpleNamespace(
            wait_until_ready=AsyncMock(),
            is_closed=lambda: False,
            get_user=lambda user_id: user,
        )
        due = [{
            "user_id": 505,
            "front": "Renew domain",
            "back": "Check registrar",
            "interval_days": 7,
        }]
        with (
            patch("bot.reminders.get_due_reminders", AsyncMock(return_value=due)),
            patch("bot.reminders.reset_reminder", AsyncMock()) as reset,
            patch("bot.reminders.asyncio.sleep", AsyncMock(side_effect=asyncio.CancelledError)),
        ):
            with self.assertRaises(asyncio.CancelledError):
                await reminder_loop(bot)

        user.send.assert_awaited_once_with(
            "⏰ **Reminder:** Renew domain\nCheck registrar"
        )
        reset.assert_awaited_once_with(505, "Renew domain", 7)

    async def test_profile_use_applies_provider_and_model(self):
        await db.execute(
            "INSERT INTO profiles(user_id, name, provider, model, personality, "
            "custom_prompt, created_at) VALUES(?,?,?,?,?,?,?)",
            (202, "Work", "anthropic", "claude-test", "coder", "Be concise", 1),
        )

        class Response:
            async def send_message(self, *args, **kwargs):
                self.message = (args, kwargs)

        interaction = SimpleNamespace(
            user=SimpleNamespace(id=202), response=Response()
        )
        await ProfilesCog.profile_use.callback(
            object.__new__(ProfilesCog), interaction, "use", "Work"
        )
        row = await db.fetchone(
            "SELECT provider, model, personality, custom_prompt FROM users WHERE user_id=?",
            (202,),
        )
        self.assertEqual(row["provider"], "anthropic")
        self.assertEqual(row["model"], "claude-test")
        self.assertEqual(row["personality"], "coder")
        self.assertEqual(row["custom_prompt"], "Be concise")

    async def test_privacy_command_creates_view_for_invoking_user(self):
        class Response:
            async def send_message(self, *args, **kwargs):
                self.kwargs = kwargs

        interaction = SimpleNamespace(
            user=SimpleNamespace(id=303), response=Response(), client=None
        )
        await PrivacyCenterCog.privacy_cmd.callback(
            object.__new__(PrivacyCenterCog), interaction
        )
        view = interaction.response.kwargs["view"]
        self.assertIsInstance(view, PrivacyView)
        self.assertEqual(view.uid, 303)

    async def test_delete_user_data_removes_local_user_rows(self):
        uid = 404
        await db.execute(
            "INSERT INTO users(user_id, created_at) VALUES(?,?)", (uid, 1)
        )
        await db.execute(
            "INSERT INTO messages(user_id, scope, role, content, created_at) "
            "VALUES(?,?,?,?,?)",
            (uid, "dm", "user", "private text", 1),
        )
        await db.execute(
            "INSERT INTO user_keys(user_id, provider, ciphertext, nonce, key_version, created_at) "
            "VALUES(?,?,?,?,?,?)",
            (uid, "openai", b"cipher", b"nonce", 1, 1),
        )
        await db.execute(
            "INSERT INTO profiles(user_id, name, provider, model, created_at) "
            "VALUES(?,?,?,?,?)",
            (uid, "Work", "openai", "gpt-test", 1),
        )
        await db.execute(
            "INSERT INTO reminders(user_id, front, next_due) VALUES(?,?,?)",
            (uid, "Reminder", 100),
        )
        await db.execute(
            "INSERT INTO user_personalities(user_id, name, custom_prompt, created_at) "
            "VALUES(?,?,?,?)",
            (uid, "Coach", "Be helpful", 1),
        )

        await delete_user_data(uid)

        for table, column in (
            ("users", "user_id"),
            ("messages", "user_id"),
            ("user_keys", "user_id"),
            ("profiles", "user_id"),
            ("reminders", "user_id"),
            ("user_personalities", "user_id"),
        ):
            row = await db.fetchone(
                f"SELECT COUNT(*) AS n FROM {table} WHERE {column}=?", (uid,)
            )
            self.assertEqual(row["n"], 0, table)


if __name__ == "__main__":
    unittest.main()
