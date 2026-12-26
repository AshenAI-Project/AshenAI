import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot.commands import UnifiedSetupView, _setup_connected_providers


class ProviderSetupUiTests(unittest.IsolatedAsyncioTestCase):

    async def test_connected_provider_is_marked_in_provider_selector(self):
        view = UnifiedSetupView(
            SimpleNamespace(), owner_id=424242,
            mode="provider", category="ai",
            connected_providers={"openai"},
        )
        options = {option.value: option for option in view._provider_options()}
        self.assertIn("openai", options)
        self.assertIn("Already set up", options["openai"].description)
        self.assertNotIn("Already set up", options["groq"].description)

    async def test_media_provider_connection_is_marked_from_saved_configuration(self):
        with (
            patch("bot.commands.db.fetchall", new=AsyncMock(return_value=[
                {"provider": "media_image_cloudflare"},
            ])),
            patch("bot.commands.db.fetchone", new=AsyncMock(return_value={
                "value": "cloudflare",
            })),
        ):
            connected = await _setup_connected_providers(424242, "image")
        self.assertEqual(connected, {"cloudflare"})

    async def test_stale_media_selection_without_credential_is_not_marked_connected(self):
        with (
            patch("bot.commands.db.fetchall", new=AsyncMock(return_value=[])),
            patch("bot.commands.db.fetchone", new=AsyncMock(return_value={
                "value": "cloudflare",
            })),
        ):
            connected = await _setup_connected_providers(424242, "image")
        self.assertEqual(connected, set())

    async def test_ai_provider_connections_include_managed_keys_and_oauth(self):
        with (
            patch("bot.commands.db.fetchall", new=AsyncMock(return_value=[
                {"provider": "openai"},
                {"provider": "groq"},
                {"provider": "not-a-supported-provider"},
            ])),
            patch("bot.commands.chat.has_oauth_marker", new=AsyncMock(return_value=True)),
        ):
            connected = await _setup_connected_providers(424242, "ai")
        self.assertEqual(connected, {"openai", "groq", "openrouter"})

    async def test_setup_no_longer_offers_manual_provider_search_or_discovery(self):
        source = (Path(__file__).resolve().parents[1] / "bot" / "commands.py").read_text(
            encoding="utf-8"
        )
        setup_source = source.split("class UnifiedSetupView", 1)[1].split(
            "class SharedMediaRevokeConfirmView", 1
        )[0]
        self.assertNotIn("Search providers", setup_source)
        self.assertNotIn("View discovered providers", setup_source)
        self.assertNotIn("on_discover_providers", setup_source)
        self.assertIn("updated automatically in the background", setup_source.lower())
        self.assertNotIn("class ProviderSearchModal", source)
        self.assertNotIn("class MediaProviderSearchModal", source)


if __name__ == "__main__":
    unittest.main()
