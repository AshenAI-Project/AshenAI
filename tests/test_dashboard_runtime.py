"""Security tests for dashboard runtime isolation and BYOK provider setup."""
import os
import unittest
from unittest.mock import patch

from core import dashboard_runtime


class DashboardRuntimeIsolationTests(unittest.TestCase):
    def test_direct_provider_request_uses_only_supplied_personal_key(self):
        with patch.object(dashboard_runtime.config, "BIFROST_URL", ""):
            url, headers, payload = dashboard_runtime._request_target("openai", "gpt-4o-mini", "user-secret")
        self.assertEqual(url, "https://api.openai.com/v1/chat/completions")
        self.assertEqual(headers["Authorization"], "Bearer user-secret")
        self.assertNotIn("x-bf-vk", headers)

    def test_bifrost_requires_separate_dashboard_virtual_key(self):
        with patch.object(dashboard_runtime.config, "BIFROST_URL", "https://bifrost.example"), patch.dict(os.environ, {"DASHBOARD_BIFROST_VIRTUAL_KEY": ""}, clear=False):
            with self.assertRaises(dashboard_runtime.DashboardProviderError):
                dashboard_runtime._request_target("openai", "gpt-4o-mini", "user-secret")

    def test_bifrost_uses_dashboard_virtual_key_not_discord_virtual_key(self):
        with patch.object(dashboard_runtime.config, "BIFROST_URL", "https://bifrost.example"), patch.dict(os.environ, {"DASHBOARD_BIFROST_VIRTUAL_KEY": "dashboard-vk", "BIFROST_VIRTUAL_KEY": "discord-vk"}, clear=False):
            url, headers, payload = dashboard_runtime._request_target("openai", "gpt-4o-mini", "user-secret")
        self.assertEqual(url, "https://bifrost.example/v1/chat/completions")
        self.assertEqual(headers["x-bf-vk"], "dashboard-vk")
        self.assertNotEqual(headers["x-bf-vk"], "discord-vk")
        self.assertEqual(headers["Authorization"], "Bearer user-secret")

    def test_unknown_provider_is_rejected(self):
        with self.assertRaises(dashboard_runtime.DashboardProviderError):
            dashboard_runtime._request_target("unknown", "model", "user-secret")


if __name__ == "__main__":
    unittest.main()
