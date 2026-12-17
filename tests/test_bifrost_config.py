"""Regression tests for the checked-in Bifrost deployment contract."""

import base64
import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class BifrostConfigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = json.loads((ROOT / "bifrost" / "config.json").read_text())

    def test_direct_keys_and_virtual_key_enforcement_are_both_enabled(self):
        client = self.config["client"]
        self.assertTrue(client["allow_direct_keys"])
        self.assertTrue(client["enforce_auth_on_inference"])
        auth = self.config["governance"]["auth_config"]
        self.assertTrue(auth["is_enabled"])
        self.assertTrue(auth["disable_auth_on_inference"])

    def test_prompt_content_is_not_persisted_or_overridden_per_request(self):
        client = self.config["client"]
        self.assertTrue(client["disable_content_logging"])
        self.assertFalse(client["retain_content_in_object_storage"])
        self.assertFalse(client["allow_per_request_content_storage_override"])

    def test_dashboard_and_encryption_secrets_are_environment_references(self):
        self.assertEqual(
            self.config["encryption_key"], "env.BIFROST_ENCRYPTION_KEY"
        )
        self.assertEqual(self.config["setup_token"], "env.BIFROST_SETUP_TOKEN")
        auth = self.config["governance"]["auth_config"]
        self.assertTrue(auth["is_enabled"])
        self.assertEqual(auth["admin_username"], "env.BIFROST_ADMIN_USERNAME")
        self.assertEqual(auth["admin_password"], "env.BIFROST_ADMIN_PASSWORD")

    def test_native_providers_are_registered_without_shared_keys(self):
        expected = {
            "openrouter", "openai", "anthropic", "groq", "deepseek",
            "mistral", "together", "cerebras", "gemini",
        }
        providers = self.config["providers"]
        self.assertEqual(set(providers), expected)
        for provider, config in providers.items():
            with self.subTest(provider=provider):
                self.assertEqual(config["keys"], [])
        together = providers["together"]
        self.assertEqual(together["network_config"]["base_url"], "https://api.together.xyz/v1")
        self.assertEqual(together["custom_provider_config"]["base_provider_type"], "openai")
        self.assertTrue(together["custom_provider_config"]["allowed_requests"]["chat_completion"])
        self.assertTrue(together["custom_provider_config"]["allowed_requests"]["chat_completion_stream"])

    def test_render_bootstrap_config_matches_keyless_provider_registry(self):
        render = (ROOT / "render.yaml").read_text()
        match = re.search(r'key: BIFROST_CONFIG_B64\s+value: "([^"]+)"', render)
        self.assertIsNotNone(match, "Render must define BIFROST_CONFIG_B64")
        runtime_config = json.loads(base64.b64decode(match.group(1)))
        self.assertEqual(
            set(runtime_config["providers"]),
            set(self.config["providers"]),
        )
        for provider in runtime_config["providers"]:
            with self.subTest(provider=provider):
                self.assertEqual(runtime_config["providers"][provider]["keys"], [])
        together_runtime = runtime_config["providers"]["together"]
        self.assertEqual(together_runtime["network_config"]["base_url"], "https://api.together.xyz/v1")
        self.assertEqual(together_runtime["custom_provider_config"], self.config["providers"]["together"]["custom_provider_config"])
        self.assertTrue(runtime_config["client"]["allow_direct_keys"])
        self.assertTrue(runtime_config["client"]["enforce_auth_on_inference"])
        self.assertTrue(runtime_config["client"]["disable_content_logging"])
        self.assertFalse(runtime_config["client"]["retain_content_in_object_storage"])
        self.assertTrue(
            runtime_config["governance"]["auth_config"]["disable_auth_on_inference"]
        )

    def test_pinned_compose_deployment_is_loopback_only_and_persistent(self):
        compose = (ROOT / "bifrost" / "docker-compose.yml").read_text()
        self.assertIn("maximhq/bifrost:v2.9.1", compose)
        self.assertIn('${BIFROST_BIND_ADDRESS:-127.0.0.1}:${BIFROST_HOST_PORT:-8080}:8080', compose)
        self.assertIn("./data:/app/data", compose)
        self.assertIn("./config.json:/app/data/config.json:ro", compose)
        self.assertIn("http://127.0.0.1:8080/health", compose)

    def test_bifrost_env_example_contains_no_real_credentials(self):
        example = (ROOT / "bifrost" / ".env.example").read_text()
        self.assertIn("REPLACE_WITH_32_BYTE_RANDOM_SECRET", example)
        self.assertIn("REPLACE_WITH_RANDOM_BOOTSTRAP_TOKEN", example)
        self.assertIn("REPLACE_WITH_LONG_RANDOM_ADMIN_PASSWORD", example)
        self.assertNotIn("sk-bf-", example)
        self.assertNotIn("sk-or-", example)

    def test_bifrost_is_opt_in_in_bot_environment_template(self):
        env_example = (ROOT / ".env.example").read_text()
        self.assertIn("BIFROST_URL=\n", env_example)


if __name__ == "__main__":
    unittest.main()
