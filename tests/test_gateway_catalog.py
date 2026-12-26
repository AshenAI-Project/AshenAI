"""Tests for the OpenRouter live model catalog adapter."""

import unittest

from core import config, gateway


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status

    async def json(self):
        return self.payload

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.response


class ModelCatalogAdapterTests(unittest.IsolatedAsyncioTestCase):
    def test_additional_openai_compatible_adapters_are_registered(self):
        expected = {
            "chutes": "https://llm.chutes.ai/v1",
            "siliconflow": "https://api.siliconflow.com/v1",
            "zai": "https://api.z.ai/api/paas/v4",
            "llm7": "https://api.llm7.io/v1",
        }
        for provider, base_url in expected.items():
            with self.subTest(provider=provider):
                self.assertEqual(gateway.OPENAI_COMPAT[provider], base_url)
                self.assertIn(provider, gateway.PROVIDERS)
                url, model, headers = gateway._openai_target(provider, "test-model", "personal-secret")
                self.assertEqual(url, base_url + "/chat/completions")
                self.assertEqual(model, "test-model")
                self.assertEqual(headers["Authorization"], "Bearer personal-secret")

    def test_only_reviewed_conditional_free_providers_are_allowlisted(self):
        from core import models
        for provider in ("chutes", "siliconflow", "zai", "llm7", "gemini"):
            with self.subTest(provider=provider):
                self.assertFalse(models.free_models(provider))
                self.assertFalse(models.is_free_model(provider, "any-model"))
        self.assertTrue(models.free_tier_attestation("groq"))
        self.assertTrue(models.free_tier_attestation("sambanova"))
        self.assertTrue(models.is_free_model("groq", "openai/gpt-oss-120b"))
        self.assertTrue(models.is_free_model("sambanova", "gpt-oss-120b"))

    async def asyncSetUp(self):
        self.original_key = config.OPENROUTER_API_KEY
        config.OPENROUTER_API_KEY = "test-openrouter-key"

    async def asyncTearDown(self):
        config.OPENROUTER_API_KEY = self.original_key

    async def test_groups_openrouter_models_by_publisher(self):
        session = FakeSession(
            FakeResponse(
                {
                    "data": [
                        {"id": "openai/gpt-4.1"},
                        {"id": "anthropic/claude-sonnet-4"},
                        {"id": "openai/gpt-4.1"},
                        {"id": "openrouter/free"},
                        {"name": "missing id"},
                        "invalid entry",
                    ]
                }
            )
        )

        result = await gateway.fetch_model_catalog(session)

        self.assertEqual(result["openai"], ["openai/gpt-4.1"])
        self.assertEqual(result["anthropic"], ["anthropic/claude-sonnet-4"])
        self.assertEqual(result["openrouter"], ["openrouter/free"])
        self.assertEqual(session.calls[0][0], "https://openrouter.ai/api/v1/models")
        self.assertEqual(
            session.calls[0][1]["headers"]["Authorization"],
            "Bearer test-openrouter-key",
        )

    async def test_filters_by_publisher(self):
        session = FakeSession(
            FakeResponse(
                {"data": [{"id": "openai/gpt-4.1"}, {"id": "google/gemini-2.5-flash"}]}
            )
        )

        self.assertEqual(
            await gateway.fetch_model_catalog(session, "google"),
            {"google": ["google/gemini-2.5-flash"]},
        )

    async def test_handles_bad_status_and_unexpected_payload(self):
        self.assertEqual(
            await gateway.fetch_model_catalog(FakeSession(FakeResponse({}, status=503))),
            {},
        )
        self.assertEqual(
            await gateway.fetch_model_catalog(FakeSession(FakeResponse({"data": None}))),
            {},
        )

    async def test_skips_network_without_operator_key(self):
        config.OPENROUTER_API_KEY = ""
        session = FakeSession(FakeResponse({"data": [{"id": "openai/gpt-4.1"}]}))
        self.assertEqual(await gateway.fetch_model_catalog(session), {})
        self.assertEqual(session.calls, [])


if __name__ == "__main__":
    unittest.main()
