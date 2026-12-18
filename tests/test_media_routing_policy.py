"""End-to-end media credential priority and shared-quota policy tests."""
import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot.media_cog import MediaCog
from core.media import MediaError


class MediaRoutingPolicyTests(unittest.IsolatedAsyncioTestCase):
    def make_cog(self):
        bot = SimpleNamespace(http_session=object(), sem=asyncio.Semaphore(1))
        return MediaCog(bot)

    def make_interaction(self, user_id=42):
        return SimpleNamespace(
            user=SimpleNamespace(id=user_id, mention="<@42>"),
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )

    async def test_personal_image_key_bypasses_shared_secret_and_shared_quota(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        png = b"\x89PNG\r\n\x1a\n" + b"test-image"
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="zhipu")),
            patch.object(cog, "_selected_model", new=AsyncMock(return_value="cogview-3-flash")),
            patch.object(cog, "_personal_secret", new=AsyncMock(return_value=["personal-key"])),
            patch.object(cog, "_global_secret", new=AsyncMock()) as shared,
            patch.object(cog, "_reserve_global_use", new=AsyncMock()) as reserve,
            patch.object(cog, "_run_with_credentials", new=AsyncMock(return_value=png)) as run,
        ):
            await MediaCog.imagine_cmd.callback(cog, interaction, "a dragon")

        shared.assert_not_awaited()
        reserve.assert_not_awaited()
        self.assertEqual(run.await_args.args[1], ["personal-key"])
        interaction.followup.send.assert_awaited_once()

    async def test_shared_image_uses_per_user_daily_reservation(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        png = b"\x89PNG\r\n\x1a\n" + b"shared-image"
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="zhipu")),
            patch.object(cog, "_selected_model", new=AsyncMock(return_value="cogview-3-flash")),
            patch.object(cog, "_personal_secret", new=AsyncMock(return_value=None)),
            patch.object(cog, "_global_secret", new=AsyncMock(return_value="shared-key")),
            patch.object(cog, "_reserve_global_use", new=AsyncMock(return_value=True)) as reserve,
            patch.object(cog, "_run_with_credentials", new=AsyncMock(return_value=png)) as run,
        ):
            await MediaCog.imagine_cmd.callback(cog, interaction, "a dragon")

        reserve.assert_awaited_once_with(42, "image")
        self.assertEqual(run.await_args.args[1], ["shared-key"])
        interaction.followup.send.assert_awaited_once()

    async def test_corrupt_personal_image_key_fails_closed_without_shared_fallback(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="zhipu")),
            patch.object(cog, "_personal_secret", new=AsyncMock(side_effect=MediaError("personal key cannot be decrypted"))),
            patch.object(cog, "_global_secret", new=AsyncMock()) as shared,
            patch.object(cog, "_reserve_global_use", new=AsyncMock()) as reserve,
            patch.object(cog, "_run_with_credentials", new=AsyncMock()) as run,
        ):
            await MediaCog.imagine_cmd.callback(cog, interaction, "a dragon")

        shared.assert_not_awaited()
        reserve.assert_not_awaited()
        run.assert_not_awaited()
        interaction.followup.send.assert_awaited_once()
        self.assertTrue(interaction.followup.send.await_args.kwargs["ephemeral"])

    async def test_personal_voice_key_bypasses_shared_secret_and_quota(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="deepgram")),
            patch.object(cog, "_selected_model", new=AsyncMock(return_value="flux-cliff-en")),
            patch.object(cog, "_personal_secret", new=AsyncMock(return_value=["personal-voice-key"])),
            patch.object(cog, "_global_secret", new=AsyncMock()) as shared,
            patch.object(cog, "_reserve_global_use", new=AsyncMock()) as reserve,
            patch.object(cog, "_run_with_credentials", new=AsyncMock(return_value=b"mp3-audio")) as run,
        ):
            await MediaCog.speak_cmd.callback(cog, interaction, "Hello Great Sage")

        shared.assert_not_awaited()
        reserve.assert_not_awaited()
        self.assertEqual(run.await_args.args[1], ["personal-voice-key"])
        interaction.followup.send.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
