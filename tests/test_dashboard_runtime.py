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

    def test_bifrost_anthropic_uses_native_integration_endpoint(self):
        with patch.object(dashboard_runtime.config, "BIFROST_URL", "https://bifrost.example"), patch.dict(os.environ, {"DASHBOARD_BIFROST_VIRTUAL_KEY": "dashboard-vk"}, clear=False):
            url, headers, payload = dashboard_runtime._request_target("anthropic", "claude-sonnet-4-6", "anthropic-user-key")
        self.assertEqual(url, "https://bifrost.example/anthropic/v1/messages")
        self.assertEqual(headers["x-api-key"], "anthropic-user-key")
        self.assertEqual(headers["x-bf-vk"], "dashboard-vk")
        self.assertEqual(headers["x-bf-direct-key"], "true")
        self.assertEqual(payload["model"], "claude-sonnet-4-6")

    def test_bifrost_openai_compatible_route_keeps_provider_prefix(self):
        with patch.object(dashboard_runtime.config, "BIFROST_URL", "https://bifrost.example"), patch.dict(os.environ, {"DASHBOARD_BIFROST_VIRTUAL_KEY": "dashboard-vk"}, clear=False):
            url, headers, payload = dashboard_runtime._request_target("openrouter", "openrouter/free", "user-secret")
        self.assertEqual(url, "https://bifrost.example/v1/chat/completions")
        self.assertEqual(payload["model"], "openrouter/openrouter/free")
        self.assertEqual(headers["Authorization"], "Bearer user-secret")
        self.assertEqual(headers["x-bf-vk"], "dashboard-vk")

    def test_unknown_provider_is_rejected(self):
        with self.assertRaises(dashboard_runtime.DashboardProviderError):
            dashboard_runtime._request_target("unknown", "model", "user-secret")


if __name__ == "__main__":
    unittest.main()
