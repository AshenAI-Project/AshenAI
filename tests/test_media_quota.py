"""Regression tests for transactional shared image and Great Sage quotas."""

import asyncio
import sqlite3
import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

from core import db
from bot.media_cog import MediaCog


class SharedMediaQuotaTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.connection = sqlite3.connect(":memory:", check_same_thread=False)
        self.connection.execute(
            """CREATE TABLE global_media_usage(
                user_id INTEGER NOT NULL,
                service TEXT NOT NULL,
                usage_date TEXT NOT NULL,
                uses INTEGER NOT NULL DEFAULT 0 CHECK(uses >= 0),
                PRIMARY KEY(user_id, service, usage_date)
            )"""
        )
        self.connection.commit()
        self.connection_patch = patch("core.db._conn", self.connection)
        self.connection_patch.start()
        self.addCleanup(self.connection_patch.stop)
        self.lock_patch = patch("core.db._lock", asyncio.Lock())
        self.lock_patch.start()
        self.addCleanup(self.lock_patch.stop)
        self.addCleanup(self.connection.close)

    async def test_reservation_updates_aggregate_and_user_counters(self):
        result = await db.reserve_media_usage(123456, "image", "2026-12-25", 100, 10)
        self.assertTrue(result)
        rows = self.connection.execute(
            "SELECT user_id, uses FROM global_media_usage "
            "WHERE service='image' AND usage_date='2026-12-25' ORDER BY user_id"
        ).fetchall()
        self.assertEqual(rows, [(0, 1), (123456, 1)])

    async def test_aggregate_limit_rejects_without_creating_user_counter(self):
        self.assertTrue(await db.reserve_media_usage(111, "voice", "2026-12-25", 1, 10))
        self.assertFalse(await db.reserve_media_usage(222, "voice", "2026-12-25", 1, 10))
        user_row = self.connection.execute(
            "SELECT uses FROM global_media_usage WHERE user_id=222 AND service='voice'"
        ).fetchone()
        self.assertIsNone(user_row)
        aggregate = self.connection.execute(
            "SELECT uses FROM global_media_usage WHERE user_id=0 AND service='voice'"
        ).fetchone()
        self.assertEqual(aggregate, (1,))

    async def test_user_limit_failure_rolls_back_aggregate_increment(self):
        self.assertTrue(await db.reserve_media_usage(123, "image", "2026-12-25", 100, 1))
        self.assertFalse(await db.reserve_media_usage(123, "image", "2026-12-25", 100, 1))
        aggregate = self.connection.execute(
            "SELECT uses FROM global_media_usage WHERE user_id=0 AND service='image'"
        ).fetchone()
        personal = self.connection.execute(
            "SELECT uses FROM global_media_usage WHERE user_id=123 AND service='image'"
        ).fetchone()
        self.assertEqual(aggregate, (1,))
        self.assertEqual(personal, (1,))

    async def test_database_error_rolls_back_aggregate_reservation(self):
        self.connection.execute(
            """CREATE TRIGGER reject_personal_media_quota
               BEFORE INSERT ON global_media_usage
               WHEN NEW.user_id > 0
               BEGIN SELECT RAISE(ABORT, 'simulated user counter failure'); END"""
        )
        self.connection.commit()

        with self.assertRaises(sqlite3.IntegrityError):
            await db.reserve_media_usage(123, "image", "2026-12-25", 100, 10)

        aggregate = self.connection.execute(
            "SELECT uses FROM global_media_usage WHERE user_id=0 AND service='image'"
        ).fetchone()
        self.assertIsNone(aggregate)

    async def test_concurrent_reservations_never_exceed_user_limit(self):
        results = await asyncio.gather(*[
            db.reserve_media_usage(123, "voice", "2026-12-25", 100, 4)
            for _ in range(20)
        ])
        self.assertEqual(sum(results), 4)
        aggregate = self.connection.execute(
            "SELECT uses FROM global_media_usage WHERE user_id=0 AND service='voice'"
        ).fetchone()
        personal = self.connection.execute(
            "SELECT uses FROM global_media_usage WHERE user_id=123 AND service='voice'"
        ).fetchone()
        self.assertEqual(aggregate, (4,))
        self.assertEqual(personal, (4,))

    async def test_media_cog_reserves_per_user_utc_day_limits(self):
        reserve = AsyncMock(return_value=True)
        cog = MediaCog(object())
        with patch("bot.media_cog.db.reserve_media_usage", reserve):
            day = await cog._reserve_global_use(123456, "image")
        expected_day = datetime.now(timezone.utc).date().isoformat()
        self.assertEqual(day, expected_day)
        reserve.assert_awaited_once_with(123456, "image", expected_day, 100, 10)

    async def test_refund_uses_one_atomic_transaction_for_both_counters(self):
        transaction = AsyncMock()
        cog = MediaCog(object())
        with patch("bot.media_cog.db.execute_transaction", transaction):
            await cog._refund_global_use(123456, "image", "2026-12-25")
        transaction.assert_awaited_once()
        statements = transaction.await_args.args[0]
        self.assertEqual(len(statements), 2)
        self.assertEqual(statements[0][1], (123456, "image", "2026-12-25"))
        self.assertEqual(statements[1][1], ("image", "2026-12-25"))


if __name__ == "__main__":
    unittest.main()
