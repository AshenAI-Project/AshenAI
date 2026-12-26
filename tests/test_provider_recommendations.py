"""Tests for safe, approval-only provider fallback suggestions."""
import unittest
from unittest.mock import AsyncMock, patch

from core.provider_recommendations import recommend_alternatives


class ProviderRecommendationTests(unittest.IsolatedAsyncioTestCase):
    async def test_excludes_failed_provider_and_unconfigured_providers(self):
        with patch("core.ai_policy.fallback_model", side_effect=lambda mode, provider: provider + "-free"), \
             patch("core.ai_policy.model_allowed", return_value=True):
            result = await recommend_alternatives("free", "openai", ["openai", "groq"], {"providers": {}})
        self.assertEqual([item["provider"] for item in result], [])

    async def test_free_mode_uses_only_policy_approved_models(self):
        with patch("core.ai_policy.fallback_model", side_effect=lambda mode, provider: provider + "-free"), \
             patch("core.ai_policy.model_allowed", side_effect=lambda mode, provider, model: provider == "groq"):
            result = await recommend_alternatives("free", None, ["groq", "openai"], {"providers": {}})
        self.assertEqual(result, [])

    async def test_orders_observed_success_before_unknown_and_degraded(self):
        health = {"providers": {
            "groq": {"state": "degraded"},
            "openai": {"state": "not_tested"},
            "deepseek": {"state": "healthy"},
        }}
        with patch("core.ai_policy.fallback_model", side_effect=lambda mode, provider: provider + "-model"), \
             patch("core.ai_policy.model_allowed", return_value=True):
            result = await recommend_alternatives("paid", None, ["groq", "openai", "deepseek"], health)
        self.assertEqual([item["provider"] for item in result], ["deepseek", "openai", "groq"])
        self.assertEqual(result[0]["billingLabel"], "UNVERIFIED")

    async def test_untested_is_not_described_as_healthy(self):
        with patch("core.ai_policy.fallback_model", return_value="groq-free"), \
             patch("core.ai_policy.model_allowed", return_value=True):
            result = await recommend_alternatives("free", None, ["groq"], {"providers": {}})
        self.assertEqual(result, [])

    async def test_excludes_provider_still_in_gateway_cooldown(self):
        health = {"providers": {"groq": {"state": "cooling_down"}}}
        with patch("core.ai_policy.fallback_model", return_value="groq-free"), \
             patch("core.ai_policy.model_allowed", return_value=True):
            result = await recommend_alternatives("free", "openai", ["groq"], health)
        self.assertEqual(result, [])

    async def test_skips_providers_without_an_eligible_model(self):
        with patch("core.ai_policy.fallback_model", return_value=None):
            self.assertEqual(await recommend_alternatives("free", None, ["openai"], {}), [])

    async def test_authenticated_recommendations_use_exact_user_model_consent(self):
        with (
            patch("core.models.catalog", return_value=["paid-a", "free-b"]),
            patch("core.models.billing_label", side_effect=lambda provider, model: "PAID" if model == "paid-a" else "FREE"),
            patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(side_effect=lambda user, provider, model: model == "free-b")),
        ):
            result = await recommend_alternatives(
                "per_model_consent", None, ["groq"], {"providers": {}}, user_id=42
            )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["model"], "free-b")
        self.assertEqual(result[0]["billingLabel"], "FREE")


if __name__ == "__main__":
    unittest.main()
