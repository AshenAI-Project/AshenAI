"""Regression tests for shared image and Great Sage daily quota reservations."""

import re
import unittest
from unittest.mock import AsyncMock, patch

from bot.media_cog import MediaCog


class SharedMediaQuotaTests(unittest.IsolatedAsyncioTestCase):
    async def test_shared_reservation_is_atomic_and_uses_utc_day(self):
        execute = AsyncMock(side_effect=[1, 1])
        cog = MediaCog(object())

        with patch("bot.media_cog.db.execute", execute):
            day = await cog._reserve_global_use(123456, "image")

        self.assertIsNotNone(day)
        self.assertRegex(day, re.compile(r"^\d{4}-\d{2}-\d{2}$"))
        self.assertEqual(execute.await_count, 2)

        aggregate_sql, aggregate_params = execute.await_args_list[0].args
        personal_sql, personal_params = execute.await_args_list[1].args
        self.assertIn("ON CONFLICT(user_id, service, usage_date) DO UPDATE", aggregate_sql)
        self.assertIn("WHERE global_media_usage.uses < ?", aggregate_sql)
        self.assertEqual(aggregate_params, ("image", day, 100))
        self.assertIn("ON CONFLICT(user_id, service, usage_date) DO UPDATE", personal_sql)
        self.assertIn("WHERE global_media_usage.uses < ?", personal_sql)
        self.assertEqual(personal_params, (123456, "image", day, 10))

    async def test_aggregate_limit_rejects_before_personal_counter(self):
        execute = AsyncMock(return_value=0)
        cog = MediaCog(object())

        with patch("bot.media_cog.db.execute", execute):
            result = await cog._reserve_global_use(123456, "voice")

        self.assertIsNone(result)
        self.assertEqual(execute.await_count, 1)
        self.assertEqual(execute.await_args.args[1][2], 300)

    async def test_personal_limit_failure_refunds_aggregate_reservation(self):
        execute = AsyncMock(side_effect=[1, 0, 1])
        cog = MediaCog(object())

        with patch("bot.media_cog.db.execute", execute):
            result = await cog._reserve_global_use(123456, "voice")

        self.assertIsNone(result)
        self.assertEqual(execute.await_count, 3)
        refund_sql, refund_params = execute.await_args_list[2].args
        self.assertIn("UPDATE global_media_usage SET uses=MAX(0, uses-1)", refund_sql)
        self.assertEqual(refund_params, ("voice", execute.await_args_list[0].args[1][1]))

    async def test_refund_uses_original_utc_day_for_both_counters(self):
        execute = AsyncMock()
        cog = MediaCog(object())

        with patch("bot.media_cog.db.execute", execute):
            await cog._refund_global_use(123456, "image", "2026-12-25")

        self.assertEqual(execute.await_count, 2)
        self.assertEqual(
            execute.await_args_list[0].args[1],
            (123456, "image", "2026-12-25"),
        )
        self.assertEqual(
            execute.await_args_list[1].args[1],
            ("image", "2026-12-25"),
        )

    async def test_personal_keys_do_not_use_shared_quota_reservation(self):
        # The command handlers reserve shared quota only when no personal key
        # is configured. Keep this invariant explicit in the command source.
        source = __import__("inspect").getsource(MediaCog.imagine_cmd)
        voice_source = __import__("inspect").getsource(MediaCog.speak_cmd)
        self.assertIn("if not personal:", source)
        self.assertIn('self._reserve_global_use(uid, "image")', source)
        self.assertIn("if not personal:", voice_source)
        self.assertIn('self._reserve_global_use(uid, "voice")', voice_source)


if __name__ == "__main__":
    unittest.main()
