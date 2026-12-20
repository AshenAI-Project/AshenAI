"""Contract tests for the unified Chat / Imagine / Great Sage provider registry."""
import unittest

from core.providers.universal import (
    CHAT_CAPABILITIES, IMAGE_CAPABILITIES, VOICE_CAPABILITIES,
    ProviderService, get_provider, list_providers,
)


class UniversalProviderPlatformTests(unittest.TestCase):
    def test_registry_covers_existing_native_services(self):
        chat = list_providers(ProviderService.CHAT)
        image = list_providers(ProviderService.IMAGE)
        voice = list_providers(ProviderService.VOICE)
        self.assertEqual(len(chat), 21)
        self.assertEqual({p.provider_id for p in image}, {"fal", "cloudflare", "zhipu", "aihorde"})
        self.assertEqual({p.provider_id for p in voice}, {"deepgram"})
        self.assertTrue(all(p.native for p in (*chat, *image, *voice)))

    def test_service_capabilities_do_not_bleed_between_services(self):
        self.assertTrue(CHAT_CAPABILITIES.text)
        self.assertTrue(CHAT_CAPABILITIES.streaming)
        self.assertFalse(CHAT_CAPABILITIES.image_generation)
        self.assertTrue(IMAGE_CAPABILITIES.image_generation)
        self.assertFalse(IMAGE_CAPABILITIES.text)
        self.assertTrue(VOICE_CAPABILITIES.text_to_speech)
        self.assertFalse(VOICE_CAPABILITIES.speech_to_text)

    def test_provider_ids_are_service_scoped(self):
        self.assertIsNotNone(get_provider("openrouter", ProviderService.CHAT))
        self.assertIsNone(get_provider("openrouter", ProviderService.IMAGE))
        self.assertIsNotNone(get_provider("deepgram", ProviderService.VOICE))
        self.assertIsNone(get_provider("deepgram", ProviderService.CHAT))

    def test_media_catalog_models_and_branding_are_preserved(self):
        fal = get_provider("fal", ProviderService.IMAGE)
        self.assertEqual(fal.models, ("fal-ai/flux/schnell",))
        self.assertTrue(fal.logo_url)
        deepgram = get_provider("deepgram", ProviderService.VOICE)
        self.assertEqual(deepgram.models, ("flux-cliff-en",))
        self.assertTrue(deepgram.logo_url)

    def test_unknown_discovery_candidate_is_not_executable(self):
        self.assertIsNone(get_provider("replicate", ProviderService.IMAGE))
        self.assertIsNone(get_provider("elevenlabs", ProviderService.VOICE))


if __name__ == "__main__":
    unittest.main()
