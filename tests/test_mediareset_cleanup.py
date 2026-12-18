import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot.media_cog import MediaCog


class MediaResetCleanupTests(unittest.IsolatedAsyncioTestCase):
    def make_interaction(self, user_id):
        return SimpleNamespace(
            user=SimpleNamespace(id=user_id),
            response=SimpleNamespace(send_message=AsyncMock()),
        )

    async def test_personal_reset_removes_legacy_and_managed_credentials(self):
        cog = MediaCog(object())
        interaction = self.make_interaction(424242)
        choice = SimpleNamespace(value="media_image_zhipu", name="Image · Zhipu")
        with patch("bot.media_cog.db.execute", new=AsyncMock(side_effect=[0, 1, 1])) as execute:
            await MediaCog.mediareset_cmd.callback(cog, interaction, choice)

        self.assertEqual(execute.await_count, 3)
        self.assertIn("DELETE FROM user_keys", execute.await_args_list[0].args[0])
        self.assertIn("DELETE FROM provider_credentials", execute.await_args_list[1].args[0])
        self.assertIn("DELETE FROM meta", execute.await_args_list[2].args[0])
        self.assertIn("key was reset", interaction.response.send_message.await_args.args[0])

    async def test_fal_personal_key_can_be_reset(self):
        cog = MediaCog(object())
        interaction = self.make_interaction(424242)
        choice = SimpleNamespace(value="media_image_fal", name="Image · fal.ai FLUX Schnell")
        with patch("bot.media_cog.db.execute", new=AsyncMock(side_effect=[0, 1, 1])) as execute:
            await MediaCog.mediareset_cmd.callback(cog, interaction, choice)
        self.assertEqual(execute.await_count, 3)
        self.assertIn("fal", execute.await_args_list[0].args[1][1])
        self.assertIn("key was reset", interaction.response.send_message.await_args.args[0])

    async def test_owner_can_revoke_shared_fal_key(self):
        cog = MediaCog(object())
        interaction = self.make_interaction(123456)
        choice = SimpleNamespace(
            value="global_media_image_fal",
            name="OWNER · Revoke shared fal.ai image key",
        )
        with patch("bot.media_cog.config.OWNER_ID", "123456"), patch(
            "bot.media_cog.db.execute", new=AsyncMock(side_effect=[0, 1, 1])
        ) as execute:
            await MediaCog.mediareset_cmd.callback(cog, interaction, choice)
        self.assertEqual(execute.await_count, 3)
        self.assertIn("Shared image default revoked", interaction.response.send_message.await_args.args[0])

    async def test_shared_reset_reports_managed_only_key_as_removed(self):
        cog = MediaCog(object())
        interaction = self.make_interaction(123456)
        choice = SimpleNamespace(
            value="global_media_image_cloudflare",
            name="OWNER · Revoke shared Cloudflare image key",
        )
        with patch("bot.media_cog.config.OWNER_ID", "123456"), patch(
            "bot.media_cog.db.execute", new=AsyncMock(side_effect=[0, 1, 1])
        ) as execute:
            await MediaCog.mediareset_cmd.callback(cog, interaction, choice)

        self.assertEqual(execute.await_count, 3)
        self.assertIn("DELETE FROM user_keys", execute.await_args_list[0].args[0])
        self.assertIn("DELETE FROM provider_credentials", execute.await_args_list[1].args[0])
        self.assertIn("Shared image default revoked", interaction.response.send_message.await_args.args[0])


if __name__ == "__main__":
    unittest.main()
