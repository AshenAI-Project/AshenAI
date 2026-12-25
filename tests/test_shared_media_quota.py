import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

from bot.media_cog import MediaCog


class SharedMediaQuotaWrapperTests(unittest.IsolatedAsyncioTestCase):
    async def test_reservation_passes_operator_and_user_caps(self):
        cog = MediaCog(object())
        fixed = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
        with (
            patch("bot.media_cog.datetime") as clock,
            patch("bot.media_cog.db.reserve_media_usage", new=AsyncMock(return_value=True)) as reserve,
        ):
            clock.now.return_value = fixed
            day = await cog._reserve_global_use(424242, "image")

        self.assertEqual(day, "2026-12-25")
        reserve.assert_awaited_once_with(
            424242, "image", "2026-12-25",
            cog.GLOBAL_DAILY_LIMITS["image"], cog.USER_DAILY_LIMIT,
        )

    async def test_operator_cap_denial_returns_no_reservation_day(self):
        cog = MediaCog(object())
        fixed = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
        with (
            patch("bot.media_cog.datetime") as clock,
            patch("bot.media_cog.db.reserve_media_usage", new=AsyncMock(return_value=False)) as reserve,
        ):
            clock.now.return_value = fixed
            day = await cog._reserve_global_use(424242, "voice")

        self.assertIsNone(day)
        reserve.assert_awaited_once_with(
            424242, "voice", "2026-12-25",
            cog.GLOBAL_DAILY_LIMITS["voice"], cog.USER_DAILY_LIMIT,
        )


if __name__ == "__main__":
    unittest.main()
