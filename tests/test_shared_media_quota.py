import unittest
from unittest.mock import AsyncMock, patch

from bot.media_cog import MediaCog


class SharedMediaQuotaTests(unittest.IsolatedAsyncioTestCase):
    async def test_reservation_applies_operator_and_user_caps(self):
        cog = MediaCog(object())
        with patch("bot.media_cog.db.execute", new=AsyncMock(side_effect=[1, 1])) as execute:
            day = await cog._reserve_global_use(424242, "image")

        self.assertIsNotNone(day)
        self.assertEqual(execute.await_count, 2)
        self.assertIn("VALUES(0, ?, ?, 1)", execute.await_args_list[0].args[0])
        self.assertIn("WHERE global_media_usage.uses < ?", execute.await_args_list[0].args[0])
        self.assertEqual(execute.await_args_list[0].args[1][2], cog.GLOBAL_DAILY_LIMITS["image"])
        self.assertEqual(execute.await_args_list[1].args[1][3], cog.USER_DAILY_LIMIT)

    async def test_operator_cap_denies_before_user_counter(self):
        cog = MediaCog(object())
        with patch("bot.media_cog.db.execute", new=AsyncMock(return_value=0)) as execute:
            day = await cog._reserve_global_use(424242, "voice")

        self.assertIsNone(day)
        execute.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
