"""Security contract for the optional Bifrost gateway integration."""

import json
import unittest
from pathlib import Path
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


    def test_bifrost_registers_keyless_native_provider_routes(self):
        config_path = Path(__file__).resolve().parents[1] / "bifrost" / "config.json"
        bifrost_config = json.loads(config_path.read_text(encoding="utf-8"))

        self.assertTrue(bifrost_config["client"]["allow_direct_keys"])
        for provider in (
            "openrouter", "openai", "anthropic", "groq", "deepseek",
            "mistral", "together", "cerebras", "gemini",
        ):
            with self.subTest(provider=provider):
                self.assertIn(provider, bifrost_config["providers"])
                self.assertEqual(bifrost_config["providers"][provider]["keys"], [])

    def test_bifrost_provider_registration_error_is_not_misreported_as_bad_model(self):
        body = json.dumps({
            "is_bifrost_error": False,
            "error": {
                "message": "failed to get config for provider openrouter: not found"
            },
        })
        message = gateway._explain(400, "openrouter", body)

        self.assertIn("missing its openrouter provider registration", message.lower())
        self.assertNotIn("model name may be wrong", message.lower())

    def test_generic_bad_request_does_not_claim_model_name_is_wrong(self):
        message = gateway._explain(400, "openrouter", '{"error":"invalid request"}')

        self.assertIn("rejected the request", message.lower())
        self.assertNotIn("model name may be wrong", message.lower())

    def test_openrouter_401_does_not_tell_oauth_users_to_paste_a_key(self):
        message = gateway._explain(401, "openrouter", '{"error":"invalid api key"}')
        self.assertIn("reconnect", message.lower())
        self.assertIn("oauth", message.lower())
        self.assertNotIn("re-enter it", message.lower())

    def test_bifrost_auth_error_is_not_misreported_as_provider_key_rejection(self):
        body = json.dumps({"is_bifrost_error": True, "error": {"message": "invalid virtual key"}})
        message = gateway._explain(401, "openrouter", body)
        self.assertIn("bifrost gateway", message.lower())
        self.assertIn("virtual key", message.lower())
        self.assertNotIn("reconnect using", message.lower())

    def test_provider_auth_error_without_bifrost_marker_stays_provider_specific(self):
        message = gateway._explain(403, "openai", '{"error":"unauthorized"}')
        self.assertIn("openai rejected", message.lower())
        self.assertIn("/setup", message.lower())

    def test_stream_options_retry_requires_explicit_parameter_rejection(self):
        self.assertTrue(
            gateway._stream_options_unsupported(
                '{"error":"Unrecognized request argument: stream_options"}'
            )
        )
        self.assertFalse(
            gateway._stream_options_unsupported(
                '{"error":"failed to get config for provider openrouter: not found"}'
            )
        )
        self.assertFalse(
            gateway._stream_options_unsupported('{"error":"invalid model"}')
        )


if __name__ == "__main__":
    unittest.main()
