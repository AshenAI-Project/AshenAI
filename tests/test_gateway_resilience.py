"""Regression tests for AshenAI's built-in gateway resilience and credential isolation."""

import unittest
from unittest.mock import AsyncMock, patch

from core import gateway


class BuiltInGatewayHealthTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.master_key_patch = patch(
            "core.vault.config.master_key", return_value=b"gateway-health-test-master-key-32"
        )
        self.master_key_patch.start()
        self.addCleanup(self.master_key_patch.stop)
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

    def test_retry_policy_distinguishes_credential_and_provider_failover(self):
        self.assertTrue(gateway._retry_failure(401, scope="credential"))
        self.assertTrue(gateway._retry_failure(402, scope="credential"))
        self.assertTrue(gateway._retry_failure(429, scope="credential"))
        self.assertFalse(gateway._retry_failure(403, scope="credential"))
        self.assertTrue(gateway._retry_failure(403, scope="provider_chain"))
        self.assertFalse(gateway._retry_failure(429, scope="provider_chain", emitted=True))
        self.assertFalse(gateway._retry_failure(400, scope="provider_chain"))

    def test_model_not_found_classifier_is_narrow(self):
        self.assertTrue(gateway._model_not_found_response("model not found"))
        self.assertTrue(gateway._model_not_found_response("unknown model id"))
        self.assertFalse(gateway._model_not_found_response("invalid request payload"))
        self.assertFalse(gateway._model_not_found_response("rate limit exceeded"))

    async def test_user_route_is_blocked_before_provider_request_without_exact_consent(self):
        route = {
            "provider": "openai",
            "model": "gpt-4o",
            "keys": ["user-secret"],
            "billing_mode": "paid",
            "request_source": "personal_byok",
            "consent_user_id": 42,
        }
        with patch(
            "core.ai_policy.model_allowed_for_user",
            new=AsyncMock(return_value=False),
        ) as allowed, patch.object(gateway, "stream_chat") as provider_call:
            with self.assertRaises(gateway.GatewayError):
                async for _event in gateway.stream_chat_chain(None, [route], []):
                    pass
        allowed.assert_awaited_once_with(42, "openai", "gpt-4o")
        provider_call.assert_not_called()


    async def test_anthropic_stream_receives_the_configured_output_token_cap(self):
        captured = {}

        async def fake_anthropic(_session, _model, _key, _messages, _timeout, max_tokens=None):
            captured["max_tokens"] = max_tokens
            yield ("delta", "ok")

        with patch.object(gateway, "_stream_anthropic", new=fake_anthropic):
            events = [
                event async for event in gateway._stream_chat_impl(
                    None, "anthropic", "claude-sonnet-4-6", "personal-key", [],
                    billing_mode="paid", max_tokens=384,
                )
            ]
        self.assertEqual(events, [("delta", "ok")])
        self.assertEqual(captured["max_tokens"], 384)

    async def test_non_streaming_completion_forwards_output_token_cap(self):
        captured = {}

        async def fake_stream(*args, **kwargs):
            captured.update(kwargs)
            yield ("delta", "answer")

        with patch.object(gateway, "stream_chat", new=fake_stream):
            answer, usage = await gateway.complete(
                None, "openai", "gpt-4o-mini", "personal-key", [],
                billing_mode="paid", max_tokens=512,
            )
        self.assertEqual(answer, "answer")
        self.assertIsNone(usage)
        self.assertEqual(captured["max_tokens"], 512)

    async def test_direct_completion_requires_consent_when_user_identity_is_supplied(self):
        with patch(
            "core.ai_policy.model_allowed_for_user",
            new=AsyncMock(return_value=False),
        ) as allowed, patch.object(gateway, "stream_chat") as provider_call:
            with self.assertRaises(gateway.GatewayError) as caught:
                await gateway.complete(
                    None, "openai", "gpt-4o", "user-secret", [],
                    billing_mode="paid", consent_user_id=77,
                )
        self.assertEqual(caught.exception.status, 403)
        allowed.assert_awaited_once_with(77, "openai", "gpt-4o")
        provider_call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
