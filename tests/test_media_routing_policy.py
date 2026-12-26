"""End-to-end media credential priority and shared-quota policy tests."""
import asyncio
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot.media_cog import MediaCog
from core import gateway
from core.media import MediaError
from core.providers.universal import MediaResult


class MediaRoutingPolicyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.media_consent_patch = patch(
            "bot.media_cog.ai_policy.media_provider_allowed_for_user",
            new=AsyncMock(return_value=True),
        )
        self.media_consent_patch.start()
        self.addCleanup(self.media_consent_patch.stop)

    def make_cog(self):
        bot = SimpleNamespace(http_session=object(), sem=asyncio.Semaphore(1))
        return MediaCog(bot)

    def make_interaction(self, user_id=42):
        return SimpleNamespace(
            user=SimpleNamespace(id=user_id, mention="<@42>"),
            response=SimpleNamespace(defer=AsyncMock(), send_message=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )

    async def test_personal_image_key_bypasses_shared_secret_and_shared_quota(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        png = b"\x89PNG\r\n\x1a\n" + b"test-image"
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="zhipu")),
            patch.object(cog, "_selected_model", new=AsyncMock(return_value="glm-image")),
            patch("bot.media_cog.ai_policy.media_provider_allowed_for_user", new=AsyncMock(return_value=True)),
            patch.object(cog, "_personal_secret", new=AsyncMock(return_value=["personal-key"])),
            patch.object(cog, "_global_secret", new=AsyncMock()) as shared,
            patch.object(cog, "_reserve_global_use", new=AsyncMock()) as reserve,
            patch.object(cog, "_run_with_credentials", new=AsyncMock(return_value=MediaResult(content=png, content_type="image/png"))) as run,
        ):
            await MediaCog.imagine_cmd.callback(cog, interaction, "a dragon")

        shared.assert_not_awaited()
        reserve.assert_not_awaited()
        self.assertEqual(run.await_args.args[1], ["personal-key"])
        interaction.followup.send.assert_awaited_once()

    async def test_personal_image_fails_over_to_another_authorized_personal_provider(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        png = b"\\x89PNG\\r\\n\\x1a\\n" + b"fallback-image"
        run = AsyncMock(side_effect=[
            MediaError("Provider quota exhausted (HTTP 429).", 429),
            MediaResult(content=png, content_type="image/png"),
        ])
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="fal")),
            patch.object(cog, "_selected_model", new=AsyncMock(side_effect=[
                "fal-ai/flux/schnell", "@cf/black-forest-labs/flux-1-schnell",
            ])),
            patch.object(cog, "_personal_secret", new=AsyncMock(side_effect=[
                ["fal-personal-key"], ["cloudflare-personal-key"],
            ])),
            patch.object(cog, "_global_secret", new=AsyncMock()) as shared,
            patch.object(cog, "_reserve_global_use", new=AsyncMock()) as reserve,
            patch.object(cog, "_run_with_credentials", new=run),
            patch("bot.media_cog.providers.catalog.IMAGE_PROVIDERS", {
                "fal": object(), "cloudflare": object(),
            }),
        ):
            await MediaCog.imagine_cmd.callback(cog, interaction, "a dragon")

        self.assertEqual(run.await_count, 2)
        self.assertEqual(run.await_args_list[0].args[:2], ("fal", ["fal-personal-key"]))
        self.assertEqual(run.await_args_list[1].args[:2], ("cloudflare", ["cloudflare-personal-key"]))
        shared.assert_not_awaited()
        reserve.assert_not_awaited()
        self.assertIn("Cloudflare", interaction.followup.send.await_args.kwargs["content"])

    async def test_personal_image_does_not_fail_over_to_unapproved_paid_provider(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        run = AsyncMock(side_effect=MediaError("Provider quota exhausted (HTTP 429).", 429))
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="fal")),
            patch.object(cog, "_selected_model", new=AsyncMock(return_value="fal-ai/flux/schnell")),
            patch.object(cog, "_personal_secret", new=AsyncMock(side_effect=[
                ["fal-personal-key"], ["zhipu-personal-key"],
            ])),
            patch.object(cog, "_run_with_credentials", new=run),
            patch("bot.media_cog.providers.catalog.IMAGE_PROVIDERS", {
                "fal": object(), "zhipu": object(),
            }),
            patch(
                "bot.media_cog.ai_policy.media_provider_allowed_for_user",
                new=AsyncMock(side_effect=[True, False]),
            ),
        ):
            await MediaCog.imagine_cmd.callback(cog, interaction, "a dragon")

        self.assertEqual(run.await_count, 1)
        self.assertEqual(run.await_args.args[:2], ("fal", ["fal-personal-key"]))
        self.assertTrue(interaction.followup.send.await_args.kwargs["ephemeral"])

    async def test_personal_image_timeout_does_not_start_a_second_provider_job(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        run = AsyncMock(side_effect=MediaError("Provider timed out after accepting the request.", 503))
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="fal")),
            patch.object(cog, "_selected_model", new=AsyncMock(return_value="fal-ai/flux/schnell")),
            patch.object(cog, "_personal_secret", new=AsyncMock(side_effect=[
                ["fal-personal-key"], ["cloudflare-personal-key"],
            ])),
            patch.object(cog, "_run_with_credentials", new=run),
            patch("bot.media_cog.providers.catalog.IMAGE_PROVIDERS", {
                "fal": object(), "cloudflare": object(),
            }),
        ):
            await MediaCog.imagine_cmd.callback(cog, interaction, "a dragon")

        self.assertEqual(run.await_count, 1)
        self.assertEqual(run.await_args.args[:2], ("fal", ["fal-personal-key"]))

    async def test_image_prompt_echo_disables_all_discord_mentions(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        png = b"\\x89PNG\\r\\n\\x1a\\n" + b"test-image"
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="zhipu")),
            patch.object(cog, "_selected_model", new=AsyncMock(return_value="glm-image")),
            patch.object(cog, "_personal_secret", new=AsyncMock(return_value=["personal-key"])),
            patch.object(cog, "_run_with_credentials", new=AsyncMock(return_value=MediaResult(content=png, content_type="image/png"))),
        ):
            await MediaCog.imagine_cmd.callback(cog, interaction, "@everyone please inspect this image")

        allowed = interaction.followup.send.await_args.kwargs["allowed_mentions"]
        self.assertFalse(allowed.everyone)
        self.assertFalse(allowed.users)
        self.assertFalse(allowed.roles)
        self.assertFalse(allowed.replied_user)

    async def test_shared_image_uses_per_user_daily_reservation(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        png = b"\x89PNG\r\n\x1a\n" + b"shared-image"
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="zhipu")),
            patch.object(cog, "_selected_model", new=AsyncMock(return_value="glm-image")),
            patch.object(cog, "_personal_secret", new=AsyncMock(return_value=None)),
            patch.object(cog, "_global_secret", new=AsyncMock(return_value="shared-key")),
            patch.object(cog, "_reserve_global_use", new=AsyncMock(return_value=True)) as reserve,
            patch.object(cog, "_run_with_credentials", new=AsyncMock(return_value=MediaResult(content=png, content_type="image/png"))) as run,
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

    async def test_personal_provider_auth_failure_does_not_fall_back_to_shared_key(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="zhipu")),
            patch.object(cog, "_selected_model", new=AsyncMock(return_value="glm-image")),
            patch.object(cog, "_personal_secret", new=AsyncMock(return_value=["rejected-personal-key"])),
            patch.object(cog, "_global_secret", new=AsyncMock()) as shared,
            patch.object(cog, "_reserve_global_use", new=AsyncMock()) as reserve,
            patch.object(cog, "_run_with_credentials", new=AsyncMock(side_effect=MediaError("key rejected", 401))) as run,
        ):
            await MediaCog.imagine_cmd.callback(cog, interaction, "a dragon")
        shared.assert_not_awaited()
        reserve.assert_not_awaited()
        self.assertEqual(run.await_args.args[1], ["rejected-personal-key"])
        interaction.followup.send.assert_awaited_once()

    async def test_shared_image_failure_refunds_the_reserved_daily_use(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="zhipu")),
            patch.object(cog, "_selected_model", new=AsyncMock(return_value="glm-image")),
            patch.object(cog, "_personal_secret", new=AsyncMock(return_value=None)),
            patch.object(cog, "_global_secret", new=AsyncMock(return_value="shared-key")),
            patch.object(cog, "_reserve_global_use", new=AsyncMock(return_value="2026-12-17")),
            patch.object(cog, "_refund_global_use", new=AsyncMock()) as refund,
            patch.object(cog, "_run_with_credentials", new=AsyncMock(side_effect=MediaError("provider unavailable", 503))),
        ):
            await MediaCog.imagine_cmd.callback(cog, interaction, "a dragon")
        refund.assert_awaited_once_with(42, "image", "2026-12-17")
        interaction.followup.send.assert_awaited_once()

    async def test_image_gateway_error_is_reported_and_shared_use_is_refunded(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        failure = gateway.GatewayError("Image provider is temporarily unavailable.", 503)
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="cloudflare")),
            patch.object(cog, "_selected_model", new=AsyncMock(return_value="@cf/black-forest-labs/flux-1-schnell")),
            patch.object(cog, "_personal_secret", new=AsyncMock(return_value=None)),
            patch.object(cog, "_global_secret", new=AsyncMock(return_value="account|token")),
            patch.object(cog, "_reserve_global_use", new=AsyncMock(return_value="2026-12-18")),
            patch.object(cog, "_refund_global_use", new=AsyncMock()) as refund,
            patch.object(cog, "_run_with_credentials", new=AsyncMock(side_effect=failure)),
        ):
            await MediaCog.imagine_cmd.callback(cog, interaction, "a dragon")

        refund.assert_awaited_once_with(42, "image", "2026-12-18")
        interaction.followup.send.assert_awaited_once_with(
            "Image provider is temporarily unavailable.", ephemeral=True
        )

    async def test_voice_gateway_error_is_reported_and_shared_use_is_refunded(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        failure = gateway.GatewayError("Speech provider is temporarily unavailable.", 503)
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="deepgram")),
            patch.object(cog, "_selected_model", new=AsyncMock(return_value="flux-cliff-en")),
            patch.object(cog, "_personal_secret", new=AsyncMock(return_value=None)),
            patch.object(cog, "_global_secret", new=AsyncMock(return_value="shared-voice-key")),
            patch.object(cog, "_reserve_global_use", new=AsyncMock(return_value="2026-12-18")),
            patch.object(cog, "_refund_global_use", new=AsyncMock()) as refund,
            patch.object(cog, "_run_with_credentials", new=AsyncMock(side_effect=failure)),
            patch("bot.media_cog.config.DEEPGRAM_API_KEY", None),
        ):
            await MediaCog.speak_cmd.callback(cog, interaction, "Hello Great Sage")

        refund.assert_awaited_once_with(42, "voice", "2026-12-18")
        interaction.followup.send.assert_awaited_once_with(
            "Speech provider is temporarily unavailable.", ephemeral=True
        )

    async def test_shared_quota_reservation_returns_its_utc_date(self):
        cog = self.make_cog()
        fixed = datetime(2026, 12, 17, 23, 59, tzinfo=timezone.utc)
        with (
            patch("bot.media_cog.datetime") as clock,
            patch("bot.media_cog.db.reserve_media_usage", new=AsyncMock(return_value=True)) as reserve,
        ):
            clock.now.return_value = fixed
            reserved_day = await cog._reserve_global_use(42, "image")
        self.assertEqual(reserved_day, "2026-12-17")
        reserve.assert_awaited_once_with(
            42, "image", "2026-12-17",
            cog.GLOBAL_DAILY_LIMITS["image"], cog.USER_DAILY_LIMIT,
        )

    async def test_shared_quota_refund_targets_original_utc_day(self):
        cog = self.make_cog()
        with patch("bot.media_cog.db.execute_transaction", new=AsyncMock()) as transaction:
            await cog._refund_global_use(42, "image", "2026-12-17")
        transaction.assert_awaited_once()
        statements = transaction.await_args.args[0]
        self.assertEqual(statements[0][1], (42, "image", "2026-12-17"))
        self.assertEqual(statements[1][1], ("image", "2026-12-17"))
        self.assertIn("usage_date=?", statements[0][0])

    async def test_shared_voice_uses_daily_reservation_when_personal_key_is_absent(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="deepgram")),
            patch.object(cog, "_selected_model", new=AsyncMock(return_value="flux-cliff-en")),
            patch.object(cog, "_personal_secret", new=AsyncMock(return_value=None)),
            patch.object(cog, "_global_secret", new=AsyncMock(return_value="shared-voice-key")),
            patch.object(cog, "_reserve_global_use", new=AsyncMock(return_value=True)) as reserve,
            patch.object(cog, "_run_with_credentials", new=AsyncMock(return_value=MediaResult(content=b"ID3mp3-audio", content_type="audio/mpeg"))) as run,
            patch("bot.media_cog.config.DEEPGRAM_API_KEY", None),
        ):
            await MediaCog.speak_cmd.callback(cog, interaction, "Hello Great Sage")
        reserve.assert_awaited_once_with(42, "voice")
        self.assertEqual(run.await_args.args[1], ["shared-voice-key"])
        interaction.followup.send.assert_awaited_once()

    async def test_mediareset_removes_personal_key_and_selection(self):
        from discord import app_commands

        cog = self.make_cog()
        interaction = self.make_interaction()
        with patch("bot.media_cog.db.execute", new=AsyncMock(side_effect=[1, 1, 1])) as execute:
            await MediaCog.mediareset_cmd.callback(
                cog,
                interaction,
                app_commands.Choice(name="Image · Z.AI GLM-Image", value="media_image_zhipu"),
            )
        self.assertEqual(execute.await_count, 3)
        self.assertEqual(execute.await_args_list[0].args[1], (42, "media_image_zhipu"))
        self.assertEqual(execute.await_args_list[1].args[1], (42, "media_image_zhipu"))
        self.assertEqual(
            execute.await_args_list[2].args[1],
            ("media_provider:image:42", "media_model:image:42"),
        )
        interaction.response.send_message.assert_awaited_once()
        self.assertTrue(interaction.response.send_message.await_args.kwargs["ephemeral"])

    async def test_shared_quota_exhaustion_stops_generation(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="zhipu")),
            patch.object(cog, "_selected_model", new=AsyncMock(return_value="glm-image")),
            patch.object(cog, "_personal_secret", new=AsyncMock(return_value=None)),
            patch.object(cog, "_global_secret", new=AsyncMock(return_value="shared-key")),
            patch.object(cog, "_reserve_global_use", new=AsyncMock(return_value=False)),
            patch.object(cog, "_run_with_credentials", new=AsyncMock()) as run,
        ):
            await MediaCog.imagine_cmd.callback(cog, interaction, "a dragon")
        run.assert_not_awaited()
        interaction.followup.send.assert_awaited_once()
        self.assertTrue(interaction.followup.send.await_args.kwargs["ephemeral"])

    async def test_personal_voice_key_bypasses_shared_secret_and_quota(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="deepgram")),
            patch.object(cog, "_selected_model", new=AsyncMock(return_value="flux-cliff-en")),
            patch("bot.media_cog.ai_policy.get_mode", new=AsyncMock(return_value="paid")),
            patch.object(cog, "_personal_secret", new=AsyncMock(return_value=["personal-voice-key"])),
            patch.object(cog, "_global_secret", new=AsyncMock()) as shared,
            patch.object(cog, "_reserve_global_use", new=AsyncMock()) as reserve,
            patch.object(cog, "_run_with_credentials", new=AsyncMock(return_value=MediaResult(content=b"ID3mp3-audio", content_type="audio/mpeg"))) as run,
        ):
            await MediaCog.speak_cmd.callback(cog, interaction, "Hello Great Sage")

        shared.assert_not_awaited()
        reserve.assert_not_awaited()
        self.assertEqual(run.await_args.args[1], ["personal-voice-key"])
        interaction.followup.send.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()


class PersonalMediaBillingGuardTests(unittest.IsolatedAsyncioTestCase):
    def make_cog(self):
        bot = SimpleNamespace(http_session=object(), sem=asyncio.Semaphore(1))
        return MediaCog(bot)

    def make_interaction(self, user_id=42):
        return SimpleNamespace(
            user=SimpleNamespace(id=user_id, mention="<@42>"),
            response=SimpleNamespace(defer=AsyncMock(), send_message=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )

    async def test_free_mode_rejects_paid_personal_image_key_before_generation(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="zhipu")),
            patch.object(cog, "_selected_model", new=AsyncMock(return_value="glm-image")),
            patch("bot.media_cog.ai_policy.media_provider_allowed_for_user", new=AsyncMock(return_value=False)),
            patch.object(cog, "_personal_secret", new=AsyncMock(return_value=["personal-key"])),
            patch.object(cog, "_run_with_credentials", new=AsyncMock()) as run,
        ):
            await MediaCog.imagine_cmd.callback(cog, interaction, "a dragon")
        run.assert_not_awaited()
        self.assertIn("Approve", interaction.followup.send.await_args.args[0])

    async def test_free_mode_rejects_paid_personal_voice_key_before_synthesis(self):
        cog = self.make_cog()
        interaction = self.make_interaction()
        with (
            patch.object(cog, "_selected_provider", new=AsyncMock(return_value="deepgram")),
            patch.object(cog, "_selected_model", new=AsyncMock(return_value="flux-cliff-en")),
            patch("bot.media_cog.ai_policy.media_provider_allowed_for_user", new=AsyncMock(return_value=False)),
            patch.object(cog, "_personal_secret", new=AsyncMock(return_value=["personal-key"])),
            patch.object(cog, "_run_with_credentials", new=AsyncMock()) as run,
        ):
            await MediaCog.speak_cmd.callback(cog, interaction, "Hello Great Sage")
        run.assert_not_awaited()
        self.assertIn("Approve", interaction.followup.send.await_args.args[0])


class DiscordMediaSetupBillingGuardTests(unittest.IsolatedAsyncioTestCase):
    async def test_free_mode_blocks_paid_personal_media_setup_before_provider_test(self):
        from bot.commands import MediaCredentialModal
        modal = SimpleNamespace(
            service="image", provider="zhipu", model="glm-image", global_default=False,
            account_id=None, api_key=SimpleNamespace(value="personal-key"),
            bot=SimpleNamespace(http_session=object()),
        )
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        with patch("bot.commands.ai_policy.media_provider_allowed_for_user", new=AsyncMock(return_value=False)), patch(
            "bot.commands.providers.image.test_connection", new=AsyncMock()
        ) as test_connection, patch("bot.commands.db.execute", new=AsyncMock()) as save:
            await MediaCredentialModal.on_submit(modal, interaction)
        test_connection.assert_not_awaited()
        save.assert_not_awaited()
        self.assertIn("I AGREE", interaction.followup.send.await_args.args[0])
