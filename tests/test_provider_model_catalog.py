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
             patch("core.ai_policy.get_mode", new=AsyncMock(return_value="free")), \
             patch("core.ai_policy.has_free_tier_attestation", new=AsyncMock(return_value=True)):
            response = await provider_api.get_model_catalog(request)
        payload = json.loads(response.text)
        self.assertEqual(payload["billingMode"], "free")
        self.assertEqual(payload["freePolicy"], "explicit_allowlist_and_account_attestation")
        for provider in (*gateway.OPENAI_COMPAT.keys(), "anthropic", "cloudflare"):
            requires_confirmation = bool(provider_api.models.free_tier_attestation(provider))
            self.assertEqual(payload["providers"][provider], [
                {"id": "free-model", "freeEligible": True, "freeTierConfirmationRequired": requires_confirmation},
                {"id": "other-model", "freeEligible": False, "freeTierConfirmationRequired": requires_confirmation},
            ])
        self.assertNotIn("apiKey", response.text)
        self.assertNotIn("credential", response.text)


class ModelPreferenceTests(unittest.IsolatedAsyncioTestCase):
    def test_clean_preferences_deduplicates_and_limits(self):
        valid = [{"provider": "openai", "model": "gpt-test"}]
        with patch("core.models.catalog", return_value=["gpt-test"]):
            cleaned = provider_api._clean_model_preferences({
                "favorites": valid + valid + [{"provider": "bad", "model": "x"}],
                "recent": valid,
            })
        self.assertEqual(cleaned, {"favorites": valid, "recent": valid})

    def test_clean_preferences_rejects_non_object(self):
        from aiohttp import web
        with self.assertRaises(web.HTTPBadRequest):
            provider_api._clean_model_preferences([])

    async def test_get_preferences_returns_empty_for_missing_row(self):
        request = object()
        with patch("bot.provider_api.current_session", new=AsyncMock(return_value={"discord_user_id": 456})), \
             patch("bot.provider_api.db.fetchone", new=AsyncMock(return_value=None)):
            response = await provider_api.get_model_preferences(request)
        self.assertEqual(json.loads(response.text), {"favorites": [], "recent": []})

    async def test_save_preferences_requires_csrf_and_persists_sanitized_data(self):
        from aiohttp import web

        class Request:
            headers = {"X-CSRF-Token": "csrf-token"}
            match_info = {}
            async def json(self):
                return {
                    "favorites": [{"provider": "openai", "model": "gpt-test"}],
                    "recent": [{"provider": "openai", "model": "unknown"}],
                }

        execute = AsyncMock()
        with patch("bot.provider_api.current_session", new=AsyncMock(return_value={
            "discord_user_id": 789, "csrf_token": "csrf-token"
        })), patch("bot.provider_api.db.execute", new=execute), \
             patch("core.models.catalog", return_value=["gpt-test"]):
            response = await provider_api.save_model_preferences(Request())
        payload = json.loads(response.text)
        self.assertEqual(payload, {
            "favorites": [{"provider": "openai", "model": "gpt-test"}],
            "recent": [],
        })
        self.assertEqual(execute.await_count, 1)
        self.assertIn("dashboard_model_preferences:789", execute.await_args.args[1])


if __name__ == "__main__":
    unittest.main()
