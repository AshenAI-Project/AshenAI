import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot.commands import UnifiedSetupView


class ProviderDiscoveryUiTests(unittest.IsolatedAsyncioTestCase):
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
