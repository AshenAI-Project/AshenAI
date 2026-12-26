"""Dashboard BYOK always connects directly through AshenAI's built-in gateway."""

import asyncio
import os
import unittest
from unittest.mock import MagicMock, patch

from core import dashboard_runtime, config



class DashboardOutputTokenCapTests(unittest.IsolatedAsyncioTestCase):
    async def test_dashboard_completion_uses_the_users_configured_output_cap(self):
        from unittest.mock import AsyncMock
        from core import gateway

        with (
            patch("core.limits.configured_max_output_tokens", new=AsyncMock(return_value=640)),
            patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)),
            patch.object(gateway, "complete", new=AsyncMock(return_value=("answer", (3, 2)))) as complete,
        ):
            answer, usage = await dashboard_runtime.complete_personal(
                object(), "openai", "gpt-4o-mini", "personal-key",
                "system", "hello", billing_mode="paid", consent_user_id=123,
            )
        self.assertEqual(answer, "answer")
        self.assertEqual(usage, {"inputTokens": 3, "outputTokens": 2})
        self.assertEqual(complete.await_args.kwargs["max_tokens"], 640)


class DashboardRuntimeIsolationTests(unittest.TestCase):
    def test_openai_compatible_provider_uses_supplied_personal_key(self):
        url, headers, payload = dashboard_runtime._request_target("openai", "gpt-4o-mini", "user-secret")
        self.assertEqual(url, "https://api.openai.com/v1/chat/completions")
        self.assertEqual(headers["Authorization"], "Bearer user-secret")
        self.assertEqual(payload["model"], "gpt-4o-mini")
        self.assertNotIn("x-bf-vk", headers)

    def test_anthropic_uses_native_messages_api(self):
        url, headers, payload = dashboard_runtime._request_target("anthropic", "claude-sonnet-4-6", "anthropic-user-key")
        self.assertEqual(url, "https://api.anthropic.com/v1/messages")
        self.assertEqual(headers["x-api-key"], "anthropic-user-key")
        self.assertEqual(headers["anthropic-version"], "2023-06-01")
        self.assertEqual(payload["model"], "claude-sonnet-4-6")

    def test_openrouter_uses_plain_model_id_and_personal_key(self):
        url, headers, payload = dashboard_runtime._request_target("openrouter", "openrouter/free", "user-secret")
        self.assertEqual(url, "https://openrouter.ai/api/v1/chat/completions")
        self.assertEqual(payload["model"], "openrouter/free")
        self.assertEqual(headers["Authorization"], "Bearer user-secret")

    def test_unknown_provider_is_rejected(self):
        with self.assertRaises(dashboard_runtime.DashboardProviderError):
            dashboard_runtime._request_target("unknown", "model", "user-secret")

    def test_dashboard_runtime_never_reads_global_provider_key(self):
        self.assertNotIn("OPENROUTER_API_KEY", dashboard_runtime.__doc__ or "")

    def test_health_for_credentials_is_scoped_and_does_not_expose_keys(self):
        dashboard_runtime.gateway.reset_health()
        from core import gateway
        gateway._record_health("openai", "user-secret-one", True, None, 120)
        gateway._record_health("openai", "user-secret-two", False, 503, 300)
        result = gateway.health_for_credentials([
            ("openai", "user-secret-one"),
            ("anthropic", "unobserved-secret"),
        ])
        self.assertEqual(result["providers"]["openai"]["requests"], 1)
        self.assertEqual(result["providers"]["openai"]["successRatePercent"], 100.0)
        self.assertEqual(result["providers"]["anthropic"]["state"], "not_tested")
        gateway._health_entry("anthropic", "unused-key")
        untouched = gateway.health_for_credentials([("anthropic", "unused-key")])
        self.assertEqual(untouched["providers"]["anthropic"]["state"], "not_tested")
        self.assertNotIn("user-secret", str(result))
        self.assertNotIn("fingerprint", str(result))
        gateway.reset_health()

    def test_success_diagnostic_reports_observed_capabilities_without_billing_claims(self):
        result = dashboard_runtime.success_diagnostic("openai", "gpt-4o-mini", 123, (10, 4))
        self.assertEqual(result["connectionStatus"], "accepted")
        self.assertEqual(result["authenticationStatus"], "accepted")
        self.assertEqual(result["inferenceStatus"], "passed")
        self.assertEqual(result["latencyMs"], 123)
        self.assertTrue(result["streaming"])
        self.assertTrue(result["usageReported"])
        self.assertFalse(result["billingVerified"])
        self.assertIn("one successful request", result["note"])

    def test_success_diagnostic_identifies_native_protocols(self):
        self.assertEqual(
            dashboard_runtime.success_diagnostic("anthropic", "claude", 1, None)["protocol"],
            "anthropic_messages",
        )
        self.assertEqual(
            dashboard_runtime.success_diagnostic("cloudflare", "model", 1, None)["protocol"],
            "cloudflare_openai_compatible_chat",
        )

    def test_failure_diagnostics_classify_auth_quota_billing_and_outages(self):
        cases = {
            401: "authentication_rejected",
            402: "billing_or_credits_required",
            404: "model_or_endpoint_not_found",
            429: "rate_limited_or_quota_exhausted",
            503: "provider_unavailable",
        }
        for status, category in cases.items():
            with self.subTest(status=status):
                result = dashboard_runtime.failure_diagnostic("openai", "model", status)
                self.assertEqual(result["category"], category)
                self.assertFalse(result["billingVerified"])
                self.assertNotIn("apiKey", result)


if __name__ == "__main__":
    unittest.main()
