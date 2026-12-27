"""Regression tests for exact provider/model billing consent."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from core import ai_policy


class ExactModelBillingPolicyTests(unittest.IsolatedAsyncioTestCase):
    async def test_verified_free_model_is_allowed_without_stored_consent(self):
        with (
            patch("core.ai_policy.models.billing_label", return_value="FREE"),
            patch("core.ai_policy.db.fetchone", new=AsyncMock()) as fetch,
        ):
            self.assertTrue(await ai_policy.model_allowed_for_user(42, "openrouter", "openrouter/free"))
        fetch.assert_not_awaited()

    async def test_paid_model_requires_exact_pair_consent(self):
        with (
            patch("core.ai_policy.models.billing_label", return_value="PAID"),
            patch("core.ai_policy.has_paid_model_consent", new=AsyncMock(return_value=False)),
        ):
            self.assertFalse(await ai_policy.model_allowed_for_user(42, "openai", "gpt-4o"))
        with (
            patch("core.ai_policy.models.billing_label", return_value="PAID"),
            patch("core.ai_policy.has_paid_model_consent", new=AsyncMock(return_value=True)) as consent,
        ):
            self.assertTrue(await ai_policy.model_allowed_for_user(42, "openai", "gpt-4o"))
        consent.assert_awaited_once_with(42, "openai", "gpt-4o")

    async def test_conditional_free_requires_attestation_or_exact_paid_consent(self):
        with (
            patch("core.ai_policy.models.billing_label", return_value="CONDITIONAL FREE"),
            patch("core.ai_policy.models.free_tier_attestation", return_value="provider tier evidence"),
            patch("core.ai_policy.has_free_tier_attestation", new=AsyncMock(return_value=False)),
            patch("core.ai_policy.has_paid_model_consent", new=AsyncMock(return_value=False)),
        ):
            self.assertFalse(await ai_policy.model_allowed_for_user(42, "groq", "model-a"))
        with (
            patch("core.ai_policy.models.billing_label", return_value="CONDITIONAL FREE"),
            patch("core.ai_policy.models.free_tier_attestation", return_value="provider tier evidence"),
            patch("core.ai_policy.has_free_tier_attestation", new=AsyncMock(return_value=True)),
        ):
            self.assertTrue(await ai_policy.model_allowed_for_user(42, "groq", "model-a"))

    async def test_unknown_model_needs_exact_consent(self):
        with (
            patch("core.ai_policy.models.billing_label", return_value="UNVERIFIED"),
            patch("core.ai_policy.has_paid_model_consent", new=AsyncMock(return_value=False)),
        ):
            self.assertFalse(await ai_policy.model_allowed_for_user(42, "new-provider", "model-x"))

    async def test_legacy_global_billing_mode_api_is_removed(self):
        for name in ("get_mode", "set_mode", "normalize_mode", "model_allowed", "fallback_model", "describe_mode"):
            self.assertFalse(hasattr(ai_policy, name), name)


class SetupProviderModelSelectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_provider_picker_lists_catalog_models_and_marks_saved_provider(self):
        from bot.commands import UnifiedSetupView

        view = UnifiedSetupView(
            SimpleNamespace(), owner_id=42, mode="provider", category="ai"
        )
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            data={"values": ["groq"]},
            response=SimpleNamespace(edit_message=AsyncMock()),
        )
        with (
            patch("bot.commands._setup_model_names_for_user", new=AsyncMock(
                return_value=(["model-a", "model-b"], "Models are labelled individually.")
            )),
            patch("bot.commands._setup_connected_providers", new=AsyncMock(
                return_value={"groq"}
            )),
            patch("bot.commands.db.fetchone", new=AsyncMock(return_value=None)),
        ):
            await view.on_provider(interaction)
        setup = interaction.response.edit_message.await_args.kwargs["view"]
        self.assertEqual(setup.model_names, ["model-a", "model-b"])
        self.assertIn("Models are labelled individually", setup.notice)
        self.assertIn("groq", setup.connected_providers)


class SetupModalConsentTests(unittest.IsolatedAsyncioTestCase):
    def _modal_and_interaction(self, provider="openai", model="gpt-4o-mini", key="new-secret-key",
                               paid="I AGREE", free=""):
        from bot.commands import SetupModal
        modal = SimpleNamespace(
            bot=SimpleNamespace(http_session=object()),
            provider=provider,
            api_key=SimpleNamespace(value=key),
            model=SimpleNamespace(value=model),
            paid_consent=SimpleNamespace(value=paid),
            free_tier_confirmation=SimpleNamespace(value=free),
        )
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
            message=None,
        )
        return SetupModal, modal, interaction

    async def test_duplicate_key_is_rejected_before_connection_test(self):
        SetupModal, modal, interaction = self._modal_and_interaction(key="already-saved-key")
        with (
            patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)),
            patch("bot.commands.credentials.list_keys", new=AsyncMock(return_value=[
                {"id": "existing", "key": "already-saved-key"},
            ])),
            patch("bot.commands.providers.chat.test_connection", new=AsyncMock()) as test_connection,
            patch("bot.commands.credentials.add_key", new=AsyncMock()) as add_key,
        ):
            await SetupModal.on_submit(modal, interaction)
        test_connection.assert_not_awaited()
        add_key.assert_not_awaited()
        setup_view = interaction.followup.send.await_args.kwargs["view"]
        self.assertIn("already saved", setup_view.notice)

    async def test_paid_model_consent_is_persisted_only_after_key_test_and_save(self):
        SetupModal, modal, interaction = self._modal_and_interaction()
        events = []
        async def test(*_args, **_kwargs):
            events.append("test")
            return (1, 2)
        async def save(*_args, **_kwargs):
            events.append("key")
            return "credential-id"
        async def consent(*_args, **_kwargs):
            events.append("consent")
        with (
            patch("core.ai_policy.models.billing_label", return_value="PAID"),
            patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=False)),
            patch("core.ai_policy.set_paid_model_consent", new=AsyncMock(side_effect=consent)),
            patch("bot.commands.providers.chat.test_connection", new=AsyncMock(side_effect=test)),
            patch("bot.commands.credentials.add_key", new=AsyncMock(side_effect=save)),
            patch("bot.commands.credentials.list_keys", new=AsyncMock(return_value=[])),
            patch("bot.commands.db.execute", new=AsyncMock(return_value=1)),
            patch("bot.commands.db.fetchone", new=AsyncMock(return_value=None)),
            patch("bot.commands.chat.record_usage", new=AsyncMock()),
            patch("bot.commands.insights.record_event", new=AsyncMock()),
        ):
            await SetupModal.on_submit(modal, interaction)
        self.assertEqual(events, ["test", "key", "consent"])

    async def test_conditional_free_requires_confirmation_before_testing(self):
        SetupModal, modal, interaction = self._modal_and_interaction(
            provider="groq", model="openai/gpt-oss-120b", paid="", free=""
        )
        with (
            patch("core.ai_policy.models.billing_label", return_value="CONDITIONAL FREE"),
            patch("core.ai_policy.models.free_tier_attestation", return_value="provider tier evidence"),
            patch("bot.commands.providers.chat.test_connection", new=AsyncMock()) as test_connection,
            patch("bot.commands.credentials.add_key", new=AsyncMock()) as add_key,
        ):
            await SetupModal.on_submit(modal, interaction)
        test_connection.assert_not_awaited()
        add_key.assert_not_awaited()
        setup_view = interaction.followup.send.await_args.kwargs["view"]
        self.assertIn("CONDITIONAL FREE", setup_view.notice)
        self.assertIn("I AGREE", setup_view.notice)


class PaidAutoFailoverPreferenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_paid_auto_failover_is_off_when_no_preference_exists(self):
        with patch("core.ai_policy.db.fetchone", new=AsyncMock(return_value=None)):
            self.assertFalse(await ai_policy.has_paid_auto_failover(42))

    async def test_paid_auto_failover_reads_only_explicit_enabled_marker(self):
        with patch("core.ai_policy.db.fetchone", new=AsyncMock(return_value={"value": "enabled-v1"})):
            self.assertTrue(await ai_policy.has_paid_auto_failover(42))
        with patch("core.ai_policy.db.fetchone", new=AsyncMock(return_value={"value": "disabled"})):
            self.assertFalse(await ai_policy.has_paid_auto_failover(42))

    async def test_paid_auto_failover_can_be_enabled_and_revoked(self):
        with patch("core.ai_policy.db.execute", new=AsyncMock()) as execute:
            await ai_policy.set_paid_auto_failover(42, True)
            await ai_policy.set_paid_auto_failover(42, False)
        self.assertIn("enabled-v1", execute.await_args_list[0].args[1])
        self.assertIn("ai_paid_auto_failover:v1:42", execute.await_args_list[1].args[1])


if __name__ == "__main__":
    unittest.main()
