"""Contract tests for service isolation, branding, and media normalization."""
import unittest
from unittest.mock import AsyncMock, patch

from core import config
from core.llm_adapters import build_chat_target, get_adapter

from core.providers.universal import (
    ChatRequest,
    ChatStreamEvent,
    ImageRequest,
    MediaResult,
    ProviderService,
    VoiceRequest,
    invoke_chat,
    invoke_image,
    invoke_voice,
    media_extension,
    stream_chat,
    stream_chat_chain,
    _detect_audio_type,
    _detect_image_type,
    get_provider,
    list_providers,
)


class UniversalProviderContractTests(unittest.IsolatedAsyncioTestCase):
    def test_registry_exposes_only_known_service_entries(self):
        chat = list_providers(ProviderService.CHAT)
        images = list_providers(ProviderService.IMAGE)
        voices = list_providers(ProviderService.VOICE)

        self.assertTrue(chat)
        image_ids = {item.provider_id for item in images}
        self.assertTrue({"fal", "cloudflare", "zhipu", "aihorde"}.issubset(image_ids))
        self.assertLessEqual(image_ids, {"fal", "cloudflare", "zhipu", "aihorde", "bifrost"})
        self.assertEqual({item.provider_id for item in voices}, {"deepgram"})
        self.assertTrue(all(item.service == ProviderService.CHAT for item in chat))
        self.assertTrue(all(item.service == ProviderService.IMAGE for item in images))
        self.assertTrue(all(item.service == ProviderService.VOICE for item in voices))
        self.assertTrue(all(item.logo_url for item in images))
        self.assertTrue(all(item.logo_url for item in voices))

    def test_service_discovery_exposes_shared_brand_assets(self):
        from core.providers.intelligence import service_catalog

        catalog = service_catalog({
            "providers": {
                "openai": {
                    "adapter_id": "openai",
                    "adapter_status": "native",
                    "name": "OpenAI",
                    "models": [{"id": "gpt-test", "name": "GPT Test"}],
                }
            }
        })
        self.assertTrue(catalog["chat"]["providers"][0]["logoUrl"])
        self.assertTrue(all(item["logoUrl"] for item in catalog["image"]["providers"] if item["connectionStatus"] == "connectable"))
        self.assertTrue(all(item["logoUrl"] for item in catalog["voice"]["providers"] if item["connectionStatus"] == "connectable"))
        chat_model = catalog["chat"]["providers"][0]["models"][0]
        self.assertEqual(chat_model["capabilityEvidence"]["textGeneration"], "supported")
        self.assertEqual(chat_model["capabilityEvidence"]["visionInput"], "not_tested")
        image_model = catalog["image"]["providers"][0]["models"][0]
        self.assertEqual(image_model["capabilityEvidence"]["imageGeneration"], "supported")
        self.assertEqual(image_model["capabilityEvidence"]["imageEditing"], "not_tested")
        voice_model = catalog["voice"]["providers"][0]["models"][0]
        self.assertEqual(voice_model["capabilityEvidence"]["textToSpeech"], "supported")
        self.assertEqual(voice_model["capabilityEvidence"]["speechToText"], "unsupported")

    def test_bifrost_requires_owner_endpoint_and_virtual_key(self):
        self.assertIsNotNone(get_adapter("bifrost"))
        with patch.object(config, "BIFROST_URL", ""):
            with self.assertRaisesRegex(ValueError, "not enabled"):
                build_chat_target("bifrost", "provider/model", "sk-bf-test-key")
        with patch.object(config, "BIFROST_URL", "https://gateway.example.test/prefix"):
            url, model, headers = build_chat_target("bifrost", "provider/model", "sk-bf-test-key")
            self.assertEqual(url, "https://gateway.example.test/prefix/openai/v1/chat/completions")
            self.assertEqual(model, "provider/model")
            self.assertEqual(headers["Authorization"], "Bearer sk-bf-test-key")
            with self.assertRaisesRegex(ValueError, "sk-bf"):
                build_chat_target("bifrost", "provider/model", "provider-api-key")

    def test_bifrost_rejects_insecure_public_http(self):
        with patch.object(config, "BIFROST_URL", "http://gateway.example.test:8080"):
            with self.assertRaisesRegex(ValueError, "HTTPS"):
                build_chat_target("bifrost", "provider/model", "sk-bf-test-key")
        with patch.object(config, "BIFROST_URL", "http://127.0.0.1:8080"):
            url, _, _ = build_chat_target("bifrost", "provider/model", "sk-bf-test-key")
            self.assertTrue(url.startswith("http://127.0.0.1:8080/"))

    def test_bifrost_endpoint_rejects_credentials_queries_and_fragments(self):
        invalid_urls = (
            "https://user:password@gateway.example.test",
            "https://gateway.example.test?token=secret",
            "https://gateway.example.test#fragment",
            "https://gateway.example.test/../admin",
            "https://gateway.example.test/openai/v1",
        )
        for url in invalid_urls:
            with self.subTest(url=url), patch.object(config, "BIFROST_URL", url):
                with self.assertRaisesRegex(ValueError, "clean HTTP"):
                    build_chat_target("bifrost", "provider/model", "sk-bf-user-key")

    def test_bifrost_is_advertised_only_when_validly_configured(self):
        with patch.object(config, "BIFROST_URL", ""):
            self.assertNotIn("bifrost", {item.provider_id for item in list_providers(ProviderService.CHAT)})
        with patch.object(config, "BIFROST_URL", "https://gateway.example.test"):
            self.assertIn("bifrost", {item.provider_id for item in list_providers(ProviderService.CHAT)})

    def test_bifrost_service_catalog_is_owner_configured_and_branded(self):
        from core.providers.intelligence import service_catalog

        with patch.object(config, "BIFROST_URL", ""):
            self.assertFalse(any(
                item["id"] == "bifrost"
                for item in service_catalog({"providers": {}})["chat"]["providers"]
            ))
        with patch.object(config, "BIFROST_URL", "https://gateway.example.test"):
            catalog = service_catalog({"providers": {}})
            bifrost = next(item for item in catalog["chat"]["providers"] if item["id"] == "bifrost")
            image_bifrost = next(item for item in catalog["image"]["providers"] if item["id"] == "bifrost")
            image_ids = {item.provider_id for item in list_providers(ProviderService.IMAGE)}
        self.assertEqual(bifrost["connectionStatus"], "connectable")
        self.assertTrue(bifrost["logoUrl"])
        self.assertEqual(bifrost["documentationUrl"], "https://docs.getbifrost.ai/features/governance/virtual-keys")
        self.assertEqual(bifrost["modelCount"], 0)
        self.assertEqual(image_bifrost["connectionStatus"], "connectable")
        self.assertTrue(image_bifrost["logoUrl"])
        self.assertEqual(image_bifrost["documentationUrl"], "https://docs.getbifrost.ai/providers/supported-providers/openai")
        self.assertIn("bifrost", image_ids)

    def test_provider_ids_are_isolated_by_service(self):
        self.assertIsNotNone(get_provider("deepgram", ProviderService.VOICE))
        self.assertIsNone(get_provider("deepgram", ProviderService.CHAT))
        self.assertIsNotNone(get_provider("fal", ProviderService.IMAGE))
        self.assertIsNone(get_provider("fal", ProviderService.VOICE))
        self.assertIsNone(get_provider("unknown-provider", ProviderService.CHAT))

    def test_chat_registry_uses_shared_provider_branding(self):
        providers = {item.provider_id: item for item in list_providers(ProviderService.CHAT)}
        self.assertTrue(providers["openai"].logo_url)
        self.assertTrue(providers["anthropic"].logo_url)
        self.assertTrue(providers["zai"].logo_url)

    def test_image_mime_is_detected_from_magic_bytes(self):
        cases = (
            (b"\x89PNG\r\n\x1a\npayload", "image/png"),
            (b"\xff\xd8\xffpayload", "image/jpeg"),
            (b"GIF89apayload", "image/gif"),
            (b"RIFFxxxxWEBPpayload", "image/webp"),
        )
        for payload, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(_detect_image_type(payload), expected)

    def test_audio_mime_is_detected_from_magic_bytes(self):
        cases = (
            (b"ID3payload", "audio/mpeg"),
            (b"\xff\xfbbpayload", "audio/mpeg"),
            (b"RIFFxxxxWAVEpayload", "audio/wav"),
            (b"OggSpayload", "audio/ogg"),
            (b"fLaCpayload", "audio/flac"),
            (b"0000ftypM4A payload", "audio/mp4"),
        )
        for payload, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(_detect_audio_type(payload), expected)


    async def test_image_invocation_normalizes_native_adapter_payload(self):
        payload = b"\x89PNG\r\n\x1a\npng"
        request = ImageRequest(model="fal-ai/flux/schnell", credential="test-key", prompt="a tree")
        with patch("core.providers.image.generate", new=AsyncMock(return_value=payload)):
            result = await invoke_image(None, "fal", request)
        self.assertEqual(result, MediaResult(content=payload, content_type="image/png"))

    async def test_bifrost_image_invocation_uses_owner_configured_adapter(self):
        payload = b"\x89PNG\r\n\x1a\npng"
        request = ImageRequest(model="openai/dall-e-3", credential="sk-bf-user-key", prompt="a tree")
        with patch.object(config, "BIFROST_URL", "https://bifrost.example.test"), patch(
            "core.media.generate_bifrost_image", new=AsyncMock(return_value=payload)
        ) as generate:
            result = await invoke_image(None, "bifrost", request)
        self.assertEqual(result, MediaResult(content=payload, content_type="image/png"))
        generate.assert_awaited_once_with(None, "a tree", "sk-bf-user-key", model="openai/dall-e-3")

    async def test_voice_invocation_normalizes_native_adapter_payload(self):
        payload = b"ID3mp3-audio"
        request = VoiceRequest(model="flux-cliff-en", credential="test-key", text="Hello")
        with patch("core.providers.voice.synthesize", new=AsyncMock(return_value=payload)):
            result = await invoke_voice(None, "deepgram", request)
        self.assertEqual(result, MediaResult(content=payload, content_type="audio/mpeg"))

    async def test_chat_completion_normalizes_gateway_usage_tuple(self):
        request = ChatRequest(
            model="test-model",
            credential="test-credential",
            messages=({"role": "user", "content": "hello"},),
        )
        with patch("core.gateway.complete", new=AsyncMock(return_value=("hello", (4, 7)))):
            result = await invoke_chat(None, "openai", request)
        self.assertEqual(result.text, "hello")
        self.assertEqual(result.usage, {"input_tokens": 4, "output_tokens": 7})

    async def test_chat_stream_normalizes_deltas_and_usage(self):
        request = ChatRequest(
            model="test-model",
            credential="test-credential",
            messages=({"role": "user", "content": "hello"},),
        )

        async def fake_stream(*args, **kwargs):
            yield ("delta", "Hello")
            yield ("delta", "")
            yield ("usage", (2, 3))

        with patch("core.gateway.stream_chat", new=fake_stream):
            events = [event async for event in stream_chat(None, "openai", request)]
        self.assertEqual(events, [
            ChatStreamEvent(kind="delta", text="Hello"),
            ChatStreamEvent(kind="usage", usage={"input_tokens": 2, "output_tokens": 3}),
        ])

    async def test_routed_chat_stream_preserves_gateway_route_state(self):
        route_state = {"provider": "openai", "model": "test-model"}

        async def fake_chain(session, routes, messages, route_state=None):
            route_state.update({"provider": "groq", "model": "verified-model"})
            yield ("delta", "Routed")
            yield ("usage", (5, 8))

        with patch("core.gateway.stream_chat_chain", new=fake_chain):
            events = [event async for event in stream_chat_chain(
                None, [{"provider": "openai", "model": "test-model", "keys": ["secret"]}],
                [{"role": "user", "content": "hello"}], route_state,
            )]
        self.assertEqual(route_state, {"provider": "groq", "model": "verified-model"})
        self.assertEqual(events[0], ChatStreamEvent(kind="delta", text="Routed"))
        self.assertEqual(events[1], ChatStreamEvent(
            kind="usage", usage={"input_tokens": 5, "output_tokens": 8}
        ))

    def test_media_extensions_follow_normalized_content_types(self):
        self.assertEqual(media_extension("image/jpeg"), "jpg")
        self.assertEqual(media_extension("audio/mpeg"), "mp3")
        self.assertEqual(media_extension("audio/mp4"), "m4a")
        with self.assertRaisesRegex(ValueError, "Unsupported normalized media"):
            media_extension("application/octet-stream")

    def test_video_mp4_is_not_misclassified_as_audio(self):
        with self.assertRaisesRegex(ValueError, "unsupported audio format"):
            _detect_audio_type(b"0000ftypisomvideo")

    def test_unknown_media_formats_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "unsupported image format"):
            _detect_image_type(b"not-an-image")
        with self.assertRaisesRegex(ValueError, "unsupported audio format"):
            _detect_audio_type(b"not-audio")


if __name__ == "__main__":
    unittest.main()
