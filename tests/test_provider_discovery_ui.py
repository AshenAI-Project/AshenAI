import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot.commands import ProviderSearchModal, UnifiedSetupView


class ProviderDiscoveryUiTests(unittest.IsolatedAsyncioTestCase):

    async def test_provider_search_finds_discovered_model_on_native_adapter(self):
        modal = ProviderSearchModal(SimpleNamespace(), owner_id=424242)
        modal.query = SimpleNamespace(value="groq-discovered-model")
        interaction = SimpleNamespace(
            response=SimpleNamespace(send_message=AsyncMock()),
        )
        snapshot = {
            "providers": {
                "groq": {
                    "name": "Groq",
                    "adapter_id": "groq",
                    "adapter_status": "native",
                    "models": [{"id": "groq-discovered-model"}],
                    "model_count": 1,
                }
            }
        }
        with patch("bot.commands.provider_intelligence.snapshot", return_value=snapshot):
            await modal.on_submit(interaction)

        interaction.response.send_message.assert_awaited_once()
        view = interaction.response.send_message.await_args.kwargs["view"]
        self.assertEqual(view.providers_list, ["groq"])
        self.assertEqual(view.category, "ai")

    async def test_provider_search_shows_unintegrated_discovery_without_connecting(self):
        modal = ProviderSearchModal(SimpleNamespace(), owner_id=424242)
        modal.query = SimpleNamespace(value="aion-labs/new-model")
        interaction = SimpleNamespace(
            response=SimpleNamespace(send_message=AsyncMock()),
        )
        snapshot = {
            "providers": {
                "aion-labs": {
                    "name": "@everyone Aion Labs",
                    "adapter_id": None,
                    "adapter_status": "not_implemented",
                    "models": [{"id": "aion-labs/new-model"}],
                    "model_count": 1,
                    "billing_classification": "@here unverified",
                }
            }
        }
        with patch("bot.commands.provider_intelligence.snapshot", return_value=snapshot):
            await modal.on_submit(interaction)

        interaction.response.send_message.assert_awaited_once()
        kwargs = interaction.response.send_message.await_args.kwargs
        self.assertNotIn("view", kwargs)
        self.assertTrue(kwargs["ephemeral"])
        rendered = kwargs["embed"].description
        self.assertIn("Aion Labs", rendered)
        self.assertIn("adapter not integrated", rendered)
        self.assertNotIn("@everyone", rendered)
        self.assertNotIn("@here", rendered)
        self.assertIn("Discovery does not add an adapter", rendered)


    async def test_malformed_snapshot_entries_and_untrusted_labels_do_not_crash_or_ping(self):
        view = UnifiedSetupView(SimpleNamespace(), owner_id=424242)
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=424242),
            response=SimpleNamespace(send_message=AsyncMock()),
        )
        snapshot = {
            "providers": {
                "broken-record": "not-an-object",
                "safe-provider": {
                    "name": "@everyone **Provider**",
                    "model_count": "not-a-number",
                    "billing_classification": "@here unknown",
                    "adapter_id": None,
                    "adapter_status": "pending",
                },
            },
            "summary": {"provider_count": "invalid", "model_count": -5},
            "generated_at": "@everyone",
        }
        with patch.object(view, "_owner", new=AsyncMock(return_value=True)), patch(
            "bot.commands.provider_intelligence.snapshot", return_value=snapshot
        ):
            await view.on_discover_providers(interaction)

        interaction.response.send_message.assert_awaited_once()
        embed = interaction.response.send_message.await_args.kwargs["embed"]
        rendered = embed.description + " " + " ".join(field.value for field in embed.fields)
        self.assertIn("Provider", rendered)
        self.assertNotIn("@everyone", rendered)
        self.assertNotIn("@here", rendered)
        self.assertIn("2 providers", rendered)
        self.assertIn("0 models", rendered)


if __name__ == "__main__":
    unittest.main()
