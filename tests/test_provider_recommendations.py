"""Tests for safe, approval-only provider fallback suggestions."""
import unittest
from unittest.mock import AsyncMock, patch

from core.provider_recommendations import recommend_alternatives


class ProviderRecommendationTests(unittest.IsolatedAsyncioTestCase):
    async def test_excludes_failed_provider_and_unconfigured_providers(self):
        with patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)):
            result = await recommend_alternatives(
                "openai", ["openai", "groq"], {"providers": {}}, user_id=42
            )
        self.assertEqual([item["provider"] for item in result], ["groq"])

    async def test_orders_observed_success_before_unknown_and_degraded(self):
        health = {"providers": {
            "groq": {"state": "degraded"},
            "openai": {"state": "not_tested"},
            "deepseek": {"state": "healthy"},
        }}
        with (
            patch("core.models.catalog", side_effect=lambda provider: [provider + "-model"]),
            patch("core.models.rank_models_for_task", side_effect=lambda provider, values, task: values),
            patch("core.models.billing_label", return_value="UNVERIFIED"),
            patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)),
        ):
            result = await recommend_alternatives(
                None, ["groq", "openai", "deepseek"], health, user_id=42
            )
        self.assertEqual([item["provider"] for item in result], ["deepseek", "openai", "groq"])
        self.assertEqual(result[0]["billingLabel"], "UNVERIFIED")

    async def test_excludes_provider_still_in_gateway_cooldown(self):
        health = {"providers": {"groq": {"state": "cooling_down"}}}
        with (
            patch("core.models.catalog", return_value=["groq-model"]),
            patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)),
        ):
            result = await recommend_alternatives(
                "openai", ["groq"], health, user_id=42
            )
        self.assertEqual(result, [])

    async def test_skips_providers_without_an_exactly_authorized_model(self):
        with (
            patch("core.models.catalog", return_value=["paid-model"]),
            patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=False)),
        ):
            result = await recommend_alternatives(
                None, ["openai"], {}, user_id=42
            )
        self.assertEqual(result, [])

    async def test_uses_first_exactly_authorized_model_not_first_catalog_entry(self):
        with (
            patch("core.models.catalog", return_value=["paid-a", "free-b"]),
            patch("core.models.rank_models_for_task", side_effect=lambda provider, values, task: values),
            patch("core.models.billing_label", side_effect=lambda provider, model: "PAID" if model == "paid-a" else "FREE"),
            patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(
                side_effect=lambda user, provider, model: model == "free-b"
            )),
        ):
            result = await recommend_alternatives(
                None, ["groq"], {}, user_id=42
            )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["model"], "free-b")
        self.assertEqual(result[0]["billingLabel"], "FREE")


if __name__ == "__main__":
    unittest.main()
