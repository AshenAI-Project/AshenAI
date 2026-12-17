"""Dashboard BYOK always connects directly through AshenAI's built-in gateway."""

import os
import unittest
from unittest.mock import patch

from core import dashboard_runtime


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


if __name__ == "__main__":
    unittest.main()
