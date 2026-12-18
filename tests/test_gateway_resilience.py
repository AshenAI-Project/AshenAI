"""Regression tests for AshenAI's built-in gateway resilience and credential isolation."""

import unittest
from unittest.mock import patch

from core import gateway


class BuiltInGatewayHealthTests(unittest.TestCase):
    def setUp(self):
        gateway.reset_health()

    def tearDown(self):
        gateway.reset_health()

    def test_provider_targets_are_direct_and_gateway_owned(self):
        url, model, headers = gateway._openai_target("openrouter", "openrouter/free", "user-key")
        self.assertEqual(url, "https://openrouter.ai/api/v1/chat/completions")
        self.assertEqual(model, "openrouter/free")
        self.assertEqual(headers["Authorization"], "Bearer user-key")
        self.assertFalse(any(name.startswith("x-bf-") for name in headers))

    def test_anthropic_target_is_direct(self):
        url, model, headers = gateway._anthropic_target("claude-sonnet-4-6", "personal-key")
        self.assertEqual(url, gateway.ANTHROPIC_URL)
        self.assertEqual(model, "claude-sonnet-4-6")
        self.assertEqual(headers["x-api-key"], "personal-key")
        self.assertNotIn("x-bf-vk", headers)

    def test_circuit_state_isolated_per_credential(self):
        gateway._record_health("openai", "key-one", False, 429, 20)
        with self.assertRaises(gateway.GatewayError) as caught:
            gateway._check_circuit("openai", "key-one")
        self.assertEqual(caught.exception.status, 429)
        gateway._check_circuit("openai", "key-two")

    def test_success_closes_circuit(self):
        gateway._record_health("groq", "key-one", False, 503, 30)
        gateway._record_health("groq", "key-one", True, None, 25)
        gateway._check_circuit("groq", "key-one")
        snapshot = gateway.health_snapshot()["providers"]["groq"]
        self.assertEqual(snapshot["successes"], 1)
        self.assertEqual(snapshot["failures"], 1)
        self.assertEqual(snapshot["cooling_keys"], 0)

    def test_recovered_credential_returns_to_healthy_state(self):
        gateway._record_health("groq", "key-one", False, 503, 30)
        gateway._record_health("groq", "key-one", True, None, 25)
        health = gateway.health_for_credentials([("groq", "key-one", "credential-one")])
        self.assertEqual(health["credentials"][0]["state"], "healthy")
        self.assertEqual(health["providers"]["groq"]["state"], "healthy")
        self.assertEqual(health["credentials"][0]["consecutiveFailures"], 0)
        self.assertEqual(health["credentials"][0]["failures"], 1)

    def test_healthy_key_keeps_provider_usable_when_another_key_cools_down(self):
        gateway._record_health("groq", "key-cooling", False, 429, 30)
        gateway._record_health("groq", "key-healthy", True, None, 25)
        health = gateway.health_for_credentials([
            ("groq", "key-cooling", "credential-cooling"),
            ("groq", "key-healthy", "credential-healthy"),
        ])
        self.assertEqual(health["providers"]["groq"]["state"], "healthy")
        self.assertEqual(health["credentials"][0]["state"], "cooling_down")
        self.assertEqual(health["credentials"][1]["state"], "healthy")
        self.assertTrue(health["providers"]["groq"]["coolingDown"])

    def test_health_snapshot_never_exposes_key_or_fingerprint(self):
        gateway._record_health("deepseek", "secret-key-value", True, None, 18)
        snapshot = str(gateway.health_snapshot())
        self.assertNotIn("secret-key-value", snapshot)
        self.assertNotIn(gateway._key_fingerprint("deepseek", "secret-key-value")[1], snapshot)
        self.assertEqual(gateway.health_snapshot()["engine"], "ashenai")
        self.assertTrue(gateway.health_snapshot()["ready"])

    def test_three_consecutive_failures_open_extended_circuit(self):
        with patch.object(gateway.time, "time", return_value=1000):
            for _ in range(3):
                gateway._record_health("mistral", "key-one", False, 503, 10)
            with self.assertRaises(gateway.GatewayError):
                gateway._check_circuit("mistral", "key-one")
            self.assertGreaterEqual(gateway._health_entry("mistral", "key-one")["cooldown_until"], 1045)


    def test_quota_response_metadata_only_keeps_known_numeric_headers(self):
        metadata = gateway._quota_response_metadata({
            "x-ratelimit-limit-requests": "100",
            "x-ratelimit-remaining-requests": "7",
            "x-ratelimit-reset-requests": "12.5",
            "x-ratelimit-remaining-tokens": "2500",
            "retry-after": "30",
            "x-provider-account": "private-account-value",
            "authorization": "Bearer secret",
        })
        self.assertEqual(metadata["requestsLimit"], "100")
        self.assertEqual(metadata["requestsRemaining"], "7")
        self.assertEqual(metadata["requestsReset"], "12.5")
        self.assertEqual(metadata["tokensRemaining"], "2500")
        self.assertEqual(metadata["retryAfterSeconds"], 30)
        self.assertNotIn("private-account-value", str(metadata))
        self.assertNotIn("secret", str(metadata))

    def test_quota_response_metadata_ignores_invalid_values_and_bounds_retry(self):
        metadata = gateway._quota_response_metadata({
            "x-ratelimit-remaining-requests": "unknown",
            "x-ratelimit-limit-tokens": "1e99",
            "retry-after": "999999999",
        })
        self.assertNotIn("requestsRemaining", metadata)
        self.assertNotIn("tokensLimit", metadata)
        self.assertEqual(metadata["retryAfterSeconds"], 86400)


if __name__ == "__main__":
    unittest.main()
