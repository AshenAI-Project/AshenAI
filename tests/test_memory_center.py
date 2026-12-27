"""Tests for personal note retention in the memory center."""

import unittest
from unittest.mock import AsyncMock, patch

from bot.memory_center import purge_expired_notes


class MemoryCenterRetentionTests(unittest.IsolatedAsyncioTestCase):
    async def test_expired_notes_are_deleted_using_the_supplied_utc_timestamp(self):
        with patch(
            "bot.memory_center.db.execute",
            new_callable=AsyncMock,
            return_value=3,
        ) as execute:
            removed = await purge_expired_notes(now=1_800_000_000)

        self.assertEqual(removed, 3)
        execute.assert_awaited_once_with(
            "DELETE FROM notes WHERE created_at<?",
            (1_800_000_000,),
        )
