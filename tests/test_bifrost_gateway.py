"""Security contract for the optional Bifrost gateway integration."""

import unittest
from unittest.mock import patch

from core import gateway


class BifrostGatewayTests(unittest.TestCase):
    def test_bifrost_uses_separate_gateway_and_provider_credentials(self):
        with (
            patch.object(gateway.config, "BIFROST_URL", "https://bifrost.example"),
            patch.object(gateway.config, "BIFROST_VIRTUAL_KEY", "sk-bf-runtime"),
        ):
            url, model, headers = gateway._openai_target(
                "openrouter", "openrouter/free", "sk-or-user"
            )

        self.assertEqual(
            url, "https://bifrost.example/v1/chat/completions"
        )
        self.assertEqual(model, "openrouter/openrouter/free")
        self.assertEqual(headers["Authorization"], "Bearer sk-or-user")
        self.assertEqual(headers["x-bf-vk"], "sk-bf-runtime")
        self.assertEqual(headers["x-bf-direct-key"], "true")

    def test_bifrost_fails_closed_without_virtual_key(self):
        with (
            patch.object(gateway.config, "BIFROST_URL", "https://bifrost.example"),
            patch.object(gateway.config, "BIFROST_VIRTUAL_KEY", ""),
        ):
            with self.assertRaises(gateway.GatewayError) as caught:
                gateway._openai_target("openrouter", "openrouter/free", "sk-or-user")

        self.assertIn("Bifrost gateway is missing its virtual key", str(caught.exception))

    def test_direct_mode_does_not_require_bifrost_virtual_key(self):
        with (
            patch.object(gateway.config, "BIFROST_URL", ""),
            patch.object(gateway.config, "BIFROST_VIRTUAL_KEY", ""),
        ):
            url, model, headers = gateway._openai_target(
                "openrouter", "openrouter/free", "sk-or-user"
            )

        self.assertEqual(url, "https://openrouter.ai/api/v1/chat/completions")
        self.assertEqual(model, "openrouter/free")
        self.assertEqual(headers["Authorization"], "Bearer sk-or-user")
        self.assertNotIn("x-bf-vk", headers)
        self.assertNotIn("x-bf-direct-key", headers)

    def test_bifrost_anthropic_uses_native_messages_route_and_separate_credentials(self):
        with (
            patch.object(gateway.config, "BIFROST_URL", "https://bifrost.example"),
            patch.object(gateway.config, "BIFROST_VIRTUAL_KEY", "sk-bf-runtime"),
        ):
            url, model, headers = gateway._anthropic_target(
                "claude-sonnet-4-6", "sk-ant-user"
            )

        self.assertEqual(url, "https://bifrost.example/anthropic/v1/messages")
        self.assertEqual(model, "claude-sonnet-4-6")
        self.assertEqual(headers["x-api-key"], "sk-ant-user")
        self.assertEqual(headers["x-bf-vk"], "sk-bf-runtime")
        self.assertEqual(headers["x-bf-direct-key"], "true")
        self.assertEqual(headers["anthropic-version"], "2023-06-01")
        self.assertNotIn("Authorization", headers)

    def test_bifrost_anthropic_fails_closed_without_virtual_key(self):
        with (
            patch.object(gateway.config, "BIFROST_URL", "https://bifrost.example"),
            patch.object(gateway.config, "BIFROST_VIRTUAL_KEY", ""),
        ):
            with self.assertRaises(gateway.GatewayError):
                gateway._anthropic_target("claude-sonnet-4-6", "sk-ant-user")

    def test_anthropic_system_messages_are_separated_by_real_newlines(self):
        messages = [
            {"role": "system", "content": "persona prompt"},
            {"role": "user", "content": "hello"},
            {"role": "system", "content": "conversation context"},
        ]

        self.assertEqual(
            gateway._anthropic_system(messages),
            "persona prompt\nconversation context",
        )

    def test_direct_anthropic_keeps_native_provider_endpoint(self):
        with (
            patch.object(gateway.config, "BIFROST_URL", ""),
            patch.object(gateway.config, "BIFROST_VIRTUAL_KEY", ""),
        ):
            url, model, headers = gateway._anthropic_target(
                "claude-sonnet-4-6", "sk-ant-user"
            )

        self.assertEqual(url, gateway.ANTHROPIC_URL)
        self.assertEqual(model, "claude-sonnet-4-6")
        self.assertEqual(headers["x-api-key"], "sk-ant-user")
        self.assertNotIn("x-bf-vk", headers)
        self.assertNotIn("x-bf-direct-key", headers)


if __name__ == "__main__":
    unittest.main()
