"""Authenticated model picker exposes allow-list status without credentials."""
import json
import unittest
from unittest.mock import AsyncMock, patch

from bot import provider_api
from core import gateway


class ModelPickerEndpointTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_catalog_requires_session(self):
        request = object()
        with patch("bot.provider_api.current_session", new=AsyncMock(return_value=None)):
            with self.assertRaises(Exception) as raised:
                await provider_api.get_model_catalog(request)
        self.assertEqual(getattr(raised.exception, "status", None), 401)

    async def test_model_catalog_returns_allowlist_flags_only(self):
        request = object()
        with patch("bot.provider_api.current_session", new=AsyncMock(return_value={"discord_user_id": 123})), \
             patch("core.models.catalog", return_value=["free-model", "other-model"]), \
             patch("core.models.is_free_model", side_effect=lambda provider, model: model == "free-model"), \
             patch("core.ai_policy.get_mode", new=AsyncMock(return_value="free")):
            response = await provider_api.get_model_catalog(request)
        payload = json.loads(response.text)
        self.assertEqual(payload["billingMode"], "free")
        self.assertEqual(payload["freePolicy"], "explicit_allowlist_only")
        for provider in (*gateway.OPENAI_COMPAT.keys(), "anthropic", "cloudflare"):
            self.assertEqual(payload["providers"][provider], [
                {"id": "free-model", "freeEligible": True},
                {"id": "other-model", "freeEligible": False},
            ])
        self.assertNotIn("apiKey", response.text)
        self.assertNotIn("credential", response.text)


if __name__ == "__main__":
    unittest.main()
