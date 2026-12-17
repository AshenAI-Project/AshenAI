"""Tests for same-provider credential rotation and safe streaming semantics."""

import unittest
from unittest.mock import patch

from core import gateway


class GatewayCredentialRotationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        gateway.reset_health()

    def tearDown(self):
        gateway.reset_health()

    async def test_rotates_to_next_key_before_any_output(self):
        attempts = []

        async def fake_stream(session, provider, model, api_key, messages, billing_mode="free"):
            attempts.append(api_key)
            if api_key == "bad-key":
                raise gateway.GatewayError("rate limited", 429)
            yield "delta", "hello"
            yield "usage", (1, 2)

        with patch.object(gateway, "_stream_chat_impl", side_effect=fake_stream):
            events = [
                event async for event in gateway.stream_chat(
                    object(), "openai", "model", ["bad-key", "good-key"], [], billing_mode="paid"
                )
            ]

        self.assertEqual(attempts, ["bad-key", "good-key"])
        self.assertEqual(events, [("delta", "hello"), ("usage", (1, 2))])
        health = gateway.health_snapshot()["providers"]["openai"]
        self.assertEqual(health["failures"], 1)
        self.assertEqual(health["successes"], 1)

    async def test_does_not_rotate_after_partial_output(self):
        attempts = []

        async def fake_stream(session, provider, model, api_key, messages, billing_mode="free"):
            attempts.append(api_key)
            yield "delta", "partial"
            raise gateway.GatewayError("upstream disconnected", 503)

        with patch.object(gateway, "_stream_chat_impl", side_effect=fake_stream):
            with self.assertRaises(gateway.GatewayError):
                _ = [
                    event async for event in gateway.stream_chat(
                        object(), "openai", "model", ["first-key", "second-key"], [], billing_mode="paid"
                    )
                ]

        self.assertEqual(attempts, ["first-key"])

    async def test_skips_key_in_cooldown_and_uses_next_key(self):
        attempts = []

        async def fake_stream(session, provider, model, api_key, messages, billing_mode="free"):
            attempts.append(api_key)
            yield "delta", api_key

        gateway._record_health("openai", "cooling-key", False, 429, 10)
        with patch.object(gateway, "_stream_chat_impl", side_effect=fake_stream):
            events = [
                event async for event in gateway.stream_chat(
                    object(), "openai", "model", ["cooling-key", "healthy-key"], [], billing_mode="paid"
                )
            ]

        self.assertEqual(attempts, ["healthy-key"])
        self.assertEqual(events, [("delta", "healthy-key")])


if __name__ == "__main__":
    unittest.main()
