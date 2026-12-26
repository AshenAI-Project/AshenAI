"""Regression tests for explicit Free/Paid billing policy."""
import unittest
from unittest.mock import AsyncMock, patch

from core import ai_policy, gateway


class AIBillingPolicyTests(unittest.TestCase):
    def test_missing_or_invalid_mode_is_free(self):
        self.assertEqual(ai_policy.normalize_mode(None), "free")
        self.assertEqual(ai_policy.normalize_mode("unknown"), "free")

    def test_paid_mode_requires_exact_opt_in(self):
        self.assertEqual(ai_policy.normalize_mode("paid"), "paid")
        self.assertEqual(ai_policy.normalize_mode("PAID"), "paid")
        self.assertEqual(ai_policy.normalize_mode("free"), "free")

    def test_free_mode_only_allows_catalogued_free_models(self):
        self.assertTrue(ai_policy.model_allowed("free", "openrouter", "openrouter/free"))
        self.assertTrue(ai_policy.model_allowed("free", "groq", "openai/gpt-oss-120b"))
        self.assertFalse(ai_policy.model_allowed("free", "gemini", "gemini-3.5-flash-lite"))
        self.assertTrue(ai_policy.model_allowed("free", "sambanova", "gpt-oss-120b"))
        self.assertFalse(ai_policy.model_allowed("free", "openai", "gpt-4o"))
        self.assertFalse(ai_policy.model_allowed("free", "anthropic", "claude-sonnet-4-5"))
        self.assertFalse(ai_policy.model_allowed("free", "cloudflare", "@cf/meta/llama-3.2-1b-instruct"))

    def test_conditional_free_providers_require_explicit_attestation(self):
        from core import models
        self.assertIn("Groq Free tier", models.free_tier_attestation("groq"))
        self.assertIn("no payment method", models.free_tier_attestation("sambanova"))
        self.assertIsNone(models.free_tier_attestation("openrouter"))
        self.assertEqual(
            models.free_models("groq"),
            ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"],
        )

    async def test_conditional_free_provider_requires_stored_user_attestation(self):
        with patch("core.ai_policy.db.fetchone", new=AsyncMock(return_value=None)):
            self.assertFalse(await ai_policy.provider_allowed(
                42, "free", "groq", "openai/gpt-oss-120b"
            ))
        with patch("core.ai_policy.db.fetchone", new=AsyncMock(return_value={"value": "confirmed-v1"})):
            self.assertTrue(await ai_policy.provider_allowed(
                42, "free", "groq", "openai/gpt-oss-120b"
            ))
        with patch("core.ai_policy.db.fetchone", new=AsyncMock()) as fetch:
            self.assertTrue(await ai_policy.provider_allowed(
                42, "free", "openrouter", "openrouter/free"
            ))
            fetch.assert_not_awaited()

    def test_paid_mode_allows_paid_models(self):
        self.assertTrue(ai_policy.model_allowed("paid", "openai", "gpt-4o"))
        self.assertTrue(ai_policy.model_allowed("paid", "anthropic", "claude-sonnet-4-5"))
        self.assertTrue(ai_policy.model_allowed("paid", "cloudflare", "@cf/meta/llama-3.2-1b-instruct"))
        self.assertTrue(ai_policy.model_allowed("paid", "groq", "openai/gpt-oss-120b"))
        self.assertTrue(ai_policy.model_allowed("paid", "gemini", "gemini-3.5-flash-lite"))
        self.assertTrue(ai_policy.model_allowed("paid", "sambanova", "gpt-oss-120b"))

    def test_free_fallback_skips_paid_only_provider(self):
        self.assertIsNone(ai_policy.fallback_model("free", "openai"))
        self.assertEqual(ai_policy.fallback_model("free", "groq"), "openai/gpt-oss-120b")
        self.assertIsNone(ai_policy.fallback_model("free", "gemini"))
        self.assertEqual(ai_policy.fallback_model("free", "sambanova"), "gpt-oss-120b")
        self.assertEqual(ai_policy.fallback_model("free", "openrouter"), "openrouter/free")

    def test_paid_fallback_uses_provider_catalog(self):
        self.assertEqual(ai_policy.fallback_model("paid", "openai"), "gpt-4o")



class SetupProviderModelSelectionTests(unittest.IsolatedAsyncioTestCase):
    async def _select_provider(self, billing_mode):
        from types import SimpleNamespace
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
            patch("core.ai_policy.get_mode", new=AsyncMock(return_value=billing_mode)),
            patch("bot.commands.models.free_models", return_value=["free-one"]),
            patch("bot.commands.models.catalog", return_value=["paid-one", "free-one"]),
            patch("core.ai_policy.model_allowed", side_effect=lambda mode, provider, model: model == "free-one"),
            patch("bot.commands.models.model_description", return_value="model"),
        ):
            await view.on_provider(interaction)
        return interaction.response.edit_message.await_args.kwargs["view"]

    async def test_free_setup_picker_only_shows_verified_free_models(self):
        setup = await self._select_provider("free")
        self.assertEqual(setup.model_names, ["paid-one", "free-one"])
        self.assertIn("Models are labelled individually", setup.notice)

    async def test_paid_setup_picker_includes_discovered_catalog_models(self):
        setup = await self._select_provider("paid")
        self.assertEqual(setup.model_names, ["paid-one", "free-one"])
        self.assertIn("exact model", setup.notice)


class GatewayBillingGuardTests(unittest.IsolatedAsyncioTestCase):
    async def test_free_route_skips_paid_only_provider_without_sending_request(self):
        called = []

        async def fake_stream(*args, **kwargs):
            called.append((args, kwargs))
            yield ("delta", "should not happen")

        route_state = {}
        routes = [{
            "provider": "openai",
            "model": "gpt-4o",
            "keys": ["personal-key"],
            "billing_mode": "free",
        }]
        with patch("core.gateway.stream_chat", side_effect=fake_stream):
            with self.assertRaises(gateway.GatewayError):
                _ = [event async for event in gateway.stream_chat_chain(
                    None, routes, [{"role": "user", "content": "hello"}], route_state
                )]
        self.assertEqual(called, [])

    async def test_paid_route_is_forwarded_as_paid(self):
        seen = []

        async def fake_stream(session, provider, model, keys, messages, billing_mode="free"):
            seen.append((provider, model, billing_mode))
            yield ("delta", "paid route")
            yield ("usage", (1, 2))

        routes = [{
            "provider": "openai",
            "model": "gpt-4o",
            "keys": ["personal-key"],
            "billing_mode": "paid",
        }]
        with patch("core.gateway.stream_chat", side_effect=fake_stream):
            events = [event async for event in gateway.stream_chat_chain(
                None, routes, [{"role": "user", "content": "hello"}], {}
            )]
        self.assertEqual(seen, [("openai", "gpt-4o", "paid")])
        self.assertEqual(events[0], ("delta", "paid route"))


class SetupModalBillingGuardTests(unittest.IsolatedAsyncioTestCase):
    async def test_duplicate_key_is_rejected_before_connection_test(self):
        from types import SimpleNamespace
        from bot.commands import SetupModal

        modal = SimpleNamespace(
            bot=SimpleNamespace(http_session=object()),
            provider="openai",
            api_key=SimpleNamespace(value="already-saved-key"),
            model=SimpleNamespace(value="gpt-4o-mini"),
            paid_consent=SimpleNamespace(value="I AGREE"),
        )
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        with (
            patch("core.ai_policy.get_mode", new=AsyncMock(return_value="free")),
            patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)),
            patch("bot.commands.db.execute", new=AsyncMock()),
            patch("bot.commands.credentials.list_keys", new=AsyncMock(return_value=[
                {"id": "existing", "key": "already-saved-key"},
            ])),
            patch("bot.commands.providers.chat.test_connection", new_callable=AsyncMock) as test_connection,
            patch("bot.commands.credentials.add_key", new_callable=AsyncMock) as add_key,
        ):
            await SetupModal.on_submit(modal, interaction)
        test_connection.assert_not_awaited()
        add_key.assert_not_awaited()
        sent = interaction.followup.send.await_args
        self.assertTrue(sent.kwargs["ephemeral"])
        setup_view = sent.kwargs["view"]
        self.assertEqual(setup_view.mode, "model")
        self.assertIn("already saved", setup_view.notice)

    async def test_successful_setup_adds_managed_key_without_overwriting_legacy(self):
        from types import SimpleNamespace
        from bot.commands import SetupModal

        modal = SimpleNamespace(
            bot=SimpleNamespace(http_session=object()),
            provider="openai",
            api_key=SimpleNamespace(value="new-secret-key"),
            model=SimpleNamespace(value="gpt-4o-mini"),
            paid_consent=SimpleNamespace(value="I AGREE"),
        )
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        with (
            patch("core.ai_policy.get_mode", new=AsyncMock(return_value="free")),
            patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)),
            patch("bot.commands.providers.chat.test_connection", new=AsyncMock(return_value=(1, 2))) as test_connection,
            patch("bot.commands.credentials.add_key", new=AsyncMock(return_value="credential-id")) as add_key,
            patch("bot.commands.credentials.list_keys", new=AsyncMock(return_value=[])),
            patch("bot.commands.db.execute", new=AsyncMock(return_value=1)),
            patch("bot.commands.db.fetchone", new=AsyncMock(return_value=None)),
            patch("bot.commands.chat.record_usage", new=AsyncMock()) as record_usage,
            patch("bot.commands.insights.record_event", new=AsyncMock()),
        ):
            await SetupModal.on_submit(modal, interaction)

        test_connection.assert_awaited_once()
        add_key.assert_awaited_once_with(42, "openai", "new-secret-key")
        record_usage.assert_awaited_once()
        sent = interaction.followup.send.await_args
        self.assertTrue(sent.kwargs["ephemeral"])
        setup_view = sent.kwargs["view"]
        self.assertEqual(setup_view.mode, "done")
        self.assertEqual(setup_view.category, "ai")
        self.assertEqual(setup_view.provider, "openai")
        self.assertEqual(setup_view.selected_model, "gpt-4o-mini")
        self.assertTrue(setup_view.credential_saved)

    async def test_free_mode_requires_provider_tier_attestation_before_key_test(self):
        from types import SimpleNamespace
        from bot.commands import SetupModal

        modal = SimpleNamespace(
            bot=SimpleNamespace(http_session=object()),
            provider="groq",
            api_key=SimpleNamespace(value="test-api-key"),
            model=SimpleNamespace(value="openai/gpt-oss-120b"),
            free_tier_confirmation=SimpleNamespace(value=""),
            paid_consent=SimpleNamespace(value=""),
        )
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        with (
            patch("core.ai_policy.get_mode", new=AsyncMock(return_value="free")),
            patch("core.ai_policy.model_allowed", return_value=True),
            patch("bot.commands.providers.chat.test_connection", new_callable=AsyncMock) as test_connection,
            patch("bot.commands.credentials.add_key", new_callable=AsyncMock) as add_key,
        ):
            await SetupModal.on_submit(modal, interaction)

        test_connection.assert_not_awaited()
        add_key.assert_not_awaited()
        setup_view = interaction.followup.send.await_args.kwargs["view"]
        self.assertIn("CONDITIONAL FREE", setup_view.notice)
        self.assertIn("I AGREE", setup_view.notice)

    async def test_conditional_free_model_can_be_authorized_as_paid(self):
        from types import SimpleNamespace
        from bot.commands import SetupModal

        modal = SimpleNamespace(
            bot=SimpleNamespace(http_session=object()),
            provider="groq",
            api_key=SimpleNamespace(value="groq-key"),
            model=SimpleNamespace(value="openai/gpt-oss-120b"),
            free_tier_confirmation=SimpleNamespace(value=""),
            paid_consent=SimpleNamespace(value="I AGREE"),
        )
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        with (
            patch("core.ai_policy.set_paid_model_consent", new=AsyncMock()) as grant,
            patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)),
            patch("bot.commands.providers.chat.test_connection", new=AsyncMock(return_value=(1, 2))) as test_connection,
            patch("bot.commands.credentials.add_key", new=AsyncMock(return_value="credential-id")),
            patch("bot.commands.credentials.list_keys", new=AsyncMock(return_value=[])),
            patch("bot.commands.db.execute", new=AsyncMock(return_value=1)),
            patch("bot.commands.db.fetchone", new=AsyncMock(return_value=None)),
            patch("bot.commands.chat.record_usage", new=AsyncMock()),
            patch("bot.commands.insights.record_event", new=AsyncMock()),
        ):
            await SetupModal.on_submit(modal, interaction)
        grant.assert_awaited_once_with(42, "groq", "openai/gpt-oss-120b", True)
        test_connection.assert_awaited_once()
        self.assertEqual(test_connection.await_args.kwargs["billing_mode"], "paid")
        self.assertFalse(test_connection.await_args.kwargs["free_tier_attested"])

    async def test_free_mode_rejects_paid_model_before_testing_or_saving(self):
        from types import SimpleNamespace
        from bot.commands import SetupModal

        modal = SimpleNamespace(
            bot=SimpleNamespace(http_session=object()),
            provider="openai",
            api_key=SimpleNamespace(value="test-api-key"),
            model=SimpleNamespace(value="gpt-4o"),
        )
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        with (
            patch("core.ai_policy.get_mode", return_value="free"),
            patch("core.ai_policy.model_allowed", return_value=False),
            patch("bot.commands.providers.chat.test_connection", new_callable=AsyncMock) as test_connection,
            patch("bot.commands.vault.encrypt") as encrypt,
            patch("bot.commands.db.execute", new_callable=AsyncMock) as save,
        ):
            await SetupModal.on_submit(modal, interaction)

        test_connection.assert_not_awaited()
        encrypt.assert_not_called()
        save.assert_not_awaited()
        interaction.followup.send.assert_awaited_once()
        sent = interaction.followup.send.await_args
        self.assertTrue(sent.kwargs["ephemeral"])
        setup_view = sent.kwargs["view"]
        self.assertEqual(setup_view.mode, "model")
        self.assertIn("I AGREE", setup_view.notice)


if __name__ == "__main__":
    unittest.main()
