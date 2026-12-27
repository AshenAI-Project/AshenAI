import unittest
from unittest.mock import AsyncMock, patch


class SettingsMediaCredentialCleanupTests(unittest.IsolatedAsyncioTestCase):
    async def test_personal_reset_removes_legacy_and_managed_credentials(self):
        from bot.commands import _remove_personal_media_connection

        with patch("bot.commands.db.execute", new=AsyncMock(side_effect=[0, 1, 1])) as execute:
            await _remove_personal_media_connection(424242, "image", "zhipu")
        self.assertEqual(execute.await_count, 3)
        self.assertIn("DELETE FROM user_keys", execute.await_args_list[0].args[0])
        self.assertIn("DELETE FROM provider_credentials", execute.await_args_list[1].args[0])
        self.assertIn("DELETE FROM meta", execute.await_args_list[2].args[0])

    async def test_fal_personal_key_can_be_reset(self):
        from bot.commands import _remove_personal_media_connection

        with patch("bot.commands.db.execute", new=AsyncMock()) as execute:
            await _remove_personal_media_connection(424242, "image", "fal")
        self.assertEqual(execute.await_args_list[0].args[1], (424242, "media_image_fal"))

    async def test_owner_can_revoke_shared_fal_key(self):
        from bot.commands import _revoke_shared_media_connection

        with patch("bot.commands.db.execute", new=AsyncMock(side_effect=[0, 1, 1])) as execute:
            await _revoke_shared_media_connection(123456, "image")
        self.assertEqual(execute.await_count, 3)
        self.assertIn("global_media_image_*", execute.await_args_list[0].args[1][1])

    async def test_shared_reset_clears_managed_credentials(self):
        from bot.commands import _revoke_shared_media_connection

        with patch("bot.commands.db.execute", new=AsyncMock()) as execute:
            await _revoke_shared_media_connection(123456, "image")
        self.assertEqual(execute.await_count, 3)
        self.assertIn("DELETE FROM provider_credentials", execute.await_args_list[1].args[0])


if __name__ == "__main__":
    unittest.main()
