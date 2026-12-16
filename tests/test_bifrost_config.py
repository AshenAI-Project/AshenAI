"""Regression tests for the checked-in Bifrost deployment contract."""

import json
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

    def test_no_shared_provider_key_pool_is_configured(self):
        self.assertNotIn("providers", self.config)

    def test_bifrost_is_opt_in_in_bot_environment_template(self):
        env_example = (ROOT / ".env.example").read_text()
        self.assertIn("BIFROST_URL=\n", env_example)


if __name__ == "__main__":
    unittest.main()
