"""Personal-key model discovery never exposes credentials or billing claims."""

import unittest

from core import dashboard_runtime


class FakeResponse:
    def __init__(self, status=200, payload=None):
        self.status = status
        self.payload = payload or {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def json(self, content_type=None):
        return self.payload


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def get(self, url, headers=None, timeout=None):
        self.calls.append((url, headers, timeout))
        return self.response


class ModelDiscoveryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        dashboard_runtime.clear_model_discovery_cache()

    async def asyncTearDown(self):
        dashboard_runtime.clear_model_discovery_cache()

    def test_model_id_parser_deduplicates_and_rejects_malformed_entries(self):
        parsed = dashboard_runtime._model_ids_from_payload({
            "data": [
                {"id": "z-model"}, {"id": "a-model"}, {"id": "z-model"},
                {"id": ""}, {"id": "x" * 161}, "not-an-object",
            ]
        })
        self.assertEqual(parsed, ["a-model", "z-model"])

    async def test_verified_chat_catalog_discovery_uses_supplied_key(self):
        session = FakeSession(FakeResponse(payload={"data": [{"id": "model-b"}, {"id": "model-a"}]}))
        result = await dashboard_runtime.discover_personal_models(session, "cerebras", "personal-secret")
        self.assertTrue(result["supported"])
        self.assertEqual(result["source"], "live")
        self.assertEqual(result["models"], ["model-a", "model-b"])
        self.assertEqual(session.calls[0][0], "https://api.cerebras.ai/v1/models")
        self.assertEqual(session.calls[0][1]["Authorization"], "Bearer personal-secret")
        self.assertFalse(result["billingVerified"])

    async def test_cache_avoids_repeating_provider_request(self):
        session = FakeSession(FakeResponse(payload={"data": [{"id": "model-a"}]}))
        first = await dashboard_runtime.discover_personal_models(session, "cerebras", "personal-secret")
        second = await dashboard_runtime.discover_personal_models(session, "cerebras", "personal-secret")
        self.assertEqual(len(session.calls), 1)
        self.assertEqual(first["models"], second["models"])
        self.assertEqual(second["source"], "live-cache")
        self.assertTrue(second["cached"])

    async def test_anthropic_uses_native_models_endpoint_and_headers(self):
        session = FakeSession(FakeResponse(payload={"data": [{"id": "claude-model"}]}))
        result = await dashboard_runtime.discover_personal_models(session, "anthropic", "anthropic-secret")
        url, headers, _ = session.calls[0]
        self.assertEqual(url, "https://api.anthropic.com/v1/models?limit=1000")
        self.assertEqual(headers["Authorization"], "Bearer anthropic-secret")
        self.assertEqual(headers["anthropic-version"], "2026-10-21")
        self.assertNotIn("x-api-key", headers)
        self.assertEqual(result["models"], ["claude-model"])

    async def test_auth_rejection_is_safe_and_status_is_preserved(self):
        session = FakeSession(FakeResponse(status=401))
        with self.assertRaises(dashboard_runtime.DashboardProviderError) as raised:
            await dashboard_runtime.discover_personal_models(session, "cerebras", "personal-secret")
        self.assertEqual(raised.exception.status, 401)
        self.assertNotIn("personal-secret", str(raised.exception))

    async def test_cloudflare_uses_curated_fallback_without_guessing_endpoint(self):
        session = FakeSession(FakeResponse())
        result = await dashboard_runtime.discover_personal_models(
            session, "cloudflare", "account-id|personal-token"
        )
        self.assertFalse(result["supported"])
        self.assertEqual(result["source"], "curated")
        self.assertEqual(session.calls, [])

    async def test_unsupported_endpoint_falls_back_without_provider_body(self):
        session = FakeSession(FakeResponse(status=404))
        result = await dashboard_runtime.discover_personal_models(session, "cerebras", "personal-secret")
        self.assertFalse(result["supported"])
        self.assertEqual(result["source"], "curated")
        self.assertNotIn("personal-secret", str(result))


if __name__ == "__main__":
    unittest.main()
