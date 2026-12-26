"""Tests for the provider-neutral LLM adapter registry."""
import unittest
from core.llm_adapters import ADAPTERS, NATIVE_ADAPTER_IDS, build_chat_target, capability_report, get_adapter, protocol_for
from core.dashboard_runtime import (
    clear_model_discovery_cache,
    discover_personal_models,
    success_diagnostic,
)

class UniversalAdapterRegistryTests(unittest.TestCase):
    def test_all_existing_native_chat_providers_are_registered(self):
        expected = {"openai", "groq", "deepseek", "openrouter", "mistral", "together",
                    "cerebras", "gemini", "cohere", "xai", "fireworks", "deepinfra",
                    "sambanova", "nvidia", "huggingface", "chutes", "siliconflow",
                    "zai", "llm7", "anthropic", "cloudflare"}
        self.assertEqual(NATIVE_ADAPTER_IDS, expected)
        self.assertEqual(len(ADAPTERS), 21)

    def test_provider_chat_bases_match_current_official_contracts(self):
        self.assertEqual(get_adapter("deepseek").base_url, "https://api.deepseek.com")
        self.assertEqual(get_adapter("xai").base_url, "https://api.grok.com/v1")
        self.assertEqual(get_adapter("zai").base_url, "https://api.z.ai/api/paas/v4")
        url, _, _ = build_chat_target("xai", "grok-model", "secret-key")
        self.assertEqual(url, "https://api.grok.com/v1/chat/completions")

    def test_sambanova_catalog_uses_cloud_catalog_root(self):
        spec = get_adapter("sambanova")
        self.assertEqual(spec.model_list_base_url, "https://api.sambanovacloud.com")
        self.assertEqual(spec.model_list_path, "/api/v1/models")

    def test_openai_compatible_target(self):
        url, model, headers = build_chat_target("groq", "model-x", "secret-key")
        self.assertEqual(url, "https://api.groq.com/openai/v1/chat/completions")
        self.assertEqual(model, "model-x")
        self.assertEqual(headers["Authorization"], "Bearer secret-key")

    def test_xai_uses_its_documented_language_model_catalog(self):
        self.assertEqual(get_adapter("xai").model_list_path, "/language-models")

    def test_unverified_catalogs_are_disabled_instead_of_guessing_models_path(self):
        for provider in ("openai", "groq", "fireworks", "nvidia", "together", "deepinfra", "siliconflow", "zai", "cloudflare"):
            self.assertIsNone(get_adapter(provider).model_list_path)

    def test_cohere_chat_and_model_catalog_use_distinct_official_bases(self):
        spec = get_adapter("cohere")
        self.assertEqual(spec.base_url, "https://api.cohere.ai/compatibility/v1")
        self.assertEqual(spec.model_list_base_url, "https://api.cohere.ai/v1")
        url, model, headers = build_chat_target("cohere", "command-a-plus-05-2026", "secret-key")
        self.assertEqual(url, "https://api.cohere.ai/compatibility/v1/chat/completions")
        self.assertEqual(model, "command-a-plus-05-2026")
        self.assertEqual(headers["Authorization"], "Bearer secret-key")

    def test_xai_uses_its_documented_language_model_catalog(self):
        self.assertEqual(get_adapter("xai").model_list_path, "/language-models")

    def test_anthropic_native_protocol(self):
        url, model, headers = build_chat_target("anthropic", "claude-model", "secret-key")
        self.assertEqual(url, "https://api.anthropic.com/v1/messages")
        self.assertEqual(model, "claude-model")
        self.assertEqual(headers["x-api-key"], "secret-key")
        self.assertEqual(protocol_for("anthropic"), "anthropic_messages")

    def test_cloudflare_account_scoped_target_and_validation(self):
        url, model, headers = build_chat_target("cloudflare", "@cf/model", "a" * 32 + "|token123")
        self.assertEqual(url, "https://api.cloudflare.com/client/v4/accounts/" + "a" * 32 + "/ai/v1/chat/completions")
        self.assertEqual(model, "@cf/model")
        self.assertEqual(headers["Authorization"], "Bearer token123")
        with self.assertRaises(ValueError):
            build_chat_target("cloudflare", "@cf/model", "missing-separator")
        with self.assertRaises(ValueError):
            build_chat_target("cloudflare", "@cf/model", "bad/account/with/slash|token")

    def test_unknown_provider_cannot_inject_endpoint(self):
        self.assertIsNone(get_adapter("https://attacker.example"))
        with self.assertRaises(ValueError):
            build_chat_target("not_tested", "model", "secret")

    def test_model_capabilities_remain_unknown_until_verified(self):
        report = capability_report("groq")
        self.assertEqual(report["transport"]["streaming_chat"], "supported")
        self.assertEqual(report["modelCapabilities"]["vision"], "not_tested")
        self.assertEqual(report["modelCapabilities"]["toolCalling"], "not_tested")
        self.assertFalse(capability_report("not-integrated")["adapterAvailable"])

    def test_dashboard_diagnostic_uses_registry_without_claiming_billing(self):
        result = success_diagnostic("groq", "model-x", 123, None)
        self.assertEqual(result["protocol"], "openai_compatible_chat_completions")
        self.assertTrue(result["capabilities"]["adapterAvailable"])
        self.assertEqual(result["capabilities"]["modelCapabilities"]["vision"], "not_tested")
        self.assertEqual(result["modelVerification"]["textGeneration"], "verified_supported")
        self.assertEqual(result["modelVerification"]["streaming"], "verified_supported")
        self.assertEqual(result["modelVerification"]["vision"], "not_tested")
        self.assertFalse(result["billingVerified"])

class _FakeModelListResponse:
    status = 200

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def json(self, content_type=None):
        return {"models": [{"name": "command-a-plus-05-2026"}]}


class _FakeModelListSession:
    def __init__(self, response=None):
        self.calls = []
        self.response = response or _FakeModelListResponse()

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.response


class _FakeSambaNovaModelListResponse(_FakeModelListResponse):
    async def json(self, content_type=None):
        return {"models": [{
            "metadata": {"name": "resource-id"},
            "spec": {"name": "sambanova-chat-model"},
        }]}


class _FakeGeminiModelListResponse(_FakeModelListResponse):
    async def json(self, content_type=None):
        return {"models": [{
            "name": "models/gemini-3.8-flash",
            "baseModelId": "gemini-3.8-flash",
            "supportedGenerationMethods": ["generateContent"],
        }, {
            "name": "models/text-embedding-004",
            "baseModelId": "text-embedding-004",
            "supportedGenerationMethods": ["embedContent"],
        }]}


class CohereModelDiscoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_discovery_uses_official_catalog_base_and_bearer_key(self):
        clear_model_discovery_cache()
        session = _FakeModelListSession()
        result = await discover_personal_models(session, "cohere", "personal-test-key-123")

        self.assertEqual(len(session.calls), 1)
        url, kwargs = session.calls[0]
        self.assertEqual(url, "https://api.cohere.ai/v1/models?endpoint=chat&page_size=1000")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer personal-test-key-123")
        self.assertEqual(result["models"], ["command-a-plus-05-2026"])
        self.assertEqual(result["source"], "live")
        self.assertFalse(result["billingVerified"])




class FireworksModelDiscoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_unfiltered_account_catalog_uses_curated_fallback(self):
        clear_model_discovery_cache()
        session = _FakeModelListSession()
        result = await discover_personal_models(session, "fireworks", "personal-fireworks-key")
        self.assertFalse(result["supported"])
        self.assertEqual(result["source"], "curated")
        self.assertEqual(session.calls, [])



class _FakeMistralModelListResponse(_FakeModelListResponse):
    async def json(self, content_type=None):
        return {"data": [
            {"id": "mistral-chat", "capabilities": {"completion_chat": True}},
            {"id": "mistral-embed", "capabilities": {"completion_chat": False, "embedding": True}},
        ]}


class _FakeSiliconFlowModelListResponse(_FakeModelListResponse):
    async def json(self, content_type=None):
        return {"data": [{"id": "Qwen/Qwen3.5-32B"}]}


class _FakeLLM7ModelListResponse(_FakeModelListResponse):
    async def json(self, content_type=None):
        return {"data": [
            {"id": "llm7-chat", "modalities": {"output": ["text"]}},
            {"id": "llm7-video", "model_type": "video", "modalities": {"output": ["video"]}},
        ]}


class ProviderChatCatalogFilteringTests(unittest.IsolatedAsyncioTestCase):
    async def test_mistral_catalog_keeps_only_models_with_chat_capability(self):
        clear_model_discovery_cache()
        session = _FakeModelListSession(_FakeMistralModelListResponse())
        result = await discover_personal_models(session, "mistral", "personal-mistral-key")
        self.assertEqual(session.calls[0][0], "https://api.mistral.ai/v1/models")
        self.assertEqual(result["models"], ["mistral-chat"])

    async def test_siliconflow_catalog_requests_text_chat_models(self):
        clear_model_discovery_cache()
        session = _FakeModelListSession(_FakeSiliconFlowModelListResponse())
        result = await discover_personal_models(session, "siliconflow", "personal-siliconflow-key")
        self.assertEqual(session.calls[0][0], "https://api.siliconflow.com/v1/models?type=text&sub_type=chat")
        self.assertEqual(result["models"], ["Qwen/Qwen3.5-32B"])

    async def test_llm7_catalog_keeps_only_text_output_models(self):
        clear_model_discovery_cache()
        session = _FakeModelListSession(_FakeLLM7ModelListResponse())
        result = await discover_personal_models(session, "llm7", "personal-llm7-key")
        self.assertEqual(session.calls[0][0], "https://api.llm7.io/v1/models")
        self.assertEqual(result["models"], ["llm7-chat"])

    async def test_openrouter_catalog_requests_chat_completions_endpoint(self):
        clear_model_discovery_cache()
        session = _FakeModelListSession()
        result = await discover_personal_models(session, "openrouter", "personal-openrouter-key")
        self.assertEqual(
            session.calls[0][0],
            "https://openrouter.ai/api/v1/models?endpoints=%2Fapi%2Fv1%2Fchat%2Fcompletions",
        )
        self.assertEqual(result["source"], "live")


class DeepSeekModelDiscoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_discovery_uses_official_catalog_root_not_chat_base(self):
        clear_model_discovery_cache()
        session = _FakeModelListSession()
        result = await discover_personal_models(session, "deepseek", "personal-deepseek-key")

        self.assertEqual(len(session.calls), 1)
        url, kwargs = session.calls[0]
        self.assertEqual(url, "https://api.deepseek.com/models")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer personal-deepseek-key")
        self.assertEqual(result["models"], ["command-a-plus-05-2026"])
        self.assertEqual(result["source"], "live")
        self.assertFalse(result["billingVerified"])


class AnthropicModelDiscoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_discovery_uses_documented_bearer_auth_and_version(self):
        clear_model_discovery_cache()
        session = _FakeModelListSession()
        result = await discover_personal_models(session, "anthropic", "personal-anthropic-key")

        self.assertEqual(len(session.calls), 1)
        url, kwargs = session.calls[0]
        self.assertEqual(url, "https://api.anthropic.com/v1/models?limit=1000")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer personal-anthropic-key")
        self.assertEqual(kwargs["headers"]["anthropic-version"], "2026-10-21")
        self.assertNotIn("x-api-key", kwargs["headers"])
        self.assertEqual(result["source"], "live")


class SambaNovaModelDiscoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_discovery_uses_cloud_catalog_and_serving_model_name(self):
        clear_model_discovery_cache()
        session = _FakeModelListSession(_FakeSambaNovaModelListResponse())
        result = await discover_personal_models(session, "sambanova", "personal-sambanova-key")

        self.assertEqual(len(session.calls), 1)
        url, kwargs = session.calls[0]
        self.assertEqual(url, "https://api.sambanovacloud.com/api/v1/models?pageSize=50")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer personal-sambanova-key")
        self.assertEqual(result["models"], ["sambanova-chat-model"])
        self.assertEqual(result["source"], "live")
        self.assertFalse(result["billingVerified"])


class GeminiModelDiscoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_discovery_uses_native_catalog_and_api_key_header(self):
        clear_model_discovery_cache()
        session = _FakeModelListSession(_FakeGeminiModelListResponse())
        result = await discover_personal_models(session, "gemini", "personal-gemini-key")

        self.assertEqual(len(session.calls), 1)
        url, kwargs = session.calls[0]
        self.assertEqual(url, "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000")
        self.assertEqual(kwargs["headers"]["x-goog-api-key"], "personal-gemini-key")
        self.assertNotIn("Authorization", kwargs["headers"])
        self.assertEqual(result["models"], ["gemini-3.8-flash"])
        self.assertEqual(result["source"], "live")
        self.assertFalse(result["billingVerified"])

    async def test_xai_uses_chat_and_image_understanding_catalog(self):
        clear_model_discovery_cache()
        session = _FakeModelListSession()
        result = await discover_personal_models(session, "xai", "personal-xai-key")

        self.assertEqual(len(session.calls), 1)
        url, kwargs = session.calls[0]
        self.assertEqual(url, "https://api.grok.com/v1/language-models")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer personal-xai-key")
        self.assertEqual(result["source"], "live")

    async def test_unverified_provider_uses_curated_fallback_without_network(self):
        clear_model_discovery_cache()
        session = _FakeModelListSession()
        result = await discover_personal_models(session, "together", "personal-test-key-123")

        self.assertFalse(result["supported"])
        self.assertEqual(result["source"], "curated")
        self.assertEqual(session.calls, [])


if __name__ == "__main__":
    unittest.main()
