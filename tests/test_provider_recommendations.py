"""Tests for safe, approval-only provider fallback suggestions."""
import unittest
from unittest.mock import patch

from core.provider_recommendations import recommend_alternatives


class ProviderRecommendationTests(unittest.TestCase):
    def test_excludes_failed_provider_and_unconfigured_providers(self):
        with patch("core.ai_policy.fallback_model", side_effect=lambda mode, provider: provider + "-free"), \
             patch("core.ai_policy.model_allowed", return_value=True):
            result = recommend_alternatives("free", "openai", ["openai", "groq"], {"providers": {}})
        self.assertEqual([item["provider"] for item in result], ["groq"])

    def test_free_mode_uses_only_policy_approved_models(self):
        with patch("core.ai_policy.fallback_model", side_effect=lambda mode, provider: provider + "-free"), \
             patch("core.ai_policy.model_allowed", side_effect=lambda mode, provider, model: provider == "groq"):
            result = recommend_alternatives("free", None, ["groq", "openai"], {"providers": {}})
        self.assertEqual([item["provider"] for item in result], ["groq"])
        self.assertTrue(result[0]["freeEligible"])

    def test_orders_observed_success_before_unknown_and_degraded(self):
        health = {"providers": {
            "groq": {"state": "degraded"},
            "openai": {"state": "not_tested"},
            "deepseek": {"state": "healthy"},
        }}
        with patch("core.ai_policy.fallback_model", side_effect=lambda mode, provider: provider + "-model"), \
             patch("core.ai_policy.model_allowed", return_value=True):
            result = recommend_alternatives("paid", None, ["groq", "openai", "deepseek"], health)
        self.assertEqual([item["provider"] for item in result], ["deepseek", "openai", "groq"])
        self.assertFalse(result[0]["freeEligible"])

    def test_untested_is_not_described_as_healthy(self):
        with patch("core.ai_policy.fallback_model", return_value="groq-free"), \
             patch("core.ai_policy.model_allowed", return_value=True):
            result = recommend_alternatives("free", None, ["groq"], {"providers": {}})
        self.assertEqual(result[0]["observedState"], "not_tested")
        self.assertIn("availability is unknown", result[0]["reason"])

    def test_excludes_provider_still_in_gateway_cooldown(self):
        health = {"providers": {"groq": {"state": "cooling_down"}}}
        with patch("core.ai_policy.fallback_model", return_value="groq-free"), \
             patch("core.ai_policy.model_allowed", return_value=True):
            result = recommend_alternatives("free", "openai", ["groq"], health)
        self.assertEqual(result, [])

    def test_skips_providers_without_an_eligible_model(self):
        with patch("core.ai_policy.fallback_model", return_value=None):
            self.assertEqual(recommend_alternatives("free", None, ["openai"], {}), [])


if __name__ == "__main__":
    unittest.main()
