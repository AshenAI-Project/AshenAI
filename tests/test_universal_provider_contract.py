"""Contract tests for service isolation, branding, and media normalization."""
import unittest

from core.providers.universal import (
    ProviderService,
    _detect_audio_type,
    _detect_image_type,
    get_provider,
    list_providers,
)


class UniversalProviderContractTests(unittest.TestCase):
    def test_registry_exposes_only_known_service_entries(self):
        chat = list_providers(ProviderService.CHAT)
        images = list_providers(ProviderService.IMAGE)
        voices = list_providers(ProviderService.VOICE)

        self.assertTrue(chat)
        self.assertEqual({item.provider_id for item in images}, {"fal", "cloudflare", "zhipu", "aihorde"})
        self.assertEqual({item.provider_id for item in voices}, {"deepgram"})
        self.assertTrue(all(item.service == ProviderService.CHAT for item in chat))
        self.assertTrue(all(item.service == ProviderService.IMAGE for item in images))
        self.assertTrue(all(item.service == ProviderService.VOICE for item in voices))
        self.assertTrue(all(item.logo_url for item in images))
        self.assertTrue(all(item.logo_url for item in voices))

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
            (b"\\x89PNG\\r\\n\\x1a\\npayload", "image/png"),
            (b"\\xff\\xd8\\xffpayload", "image/jpeg"),
            (b"GIF89apayload", "image/gif"),
            (b"RIFFxxxxWEBPpayload", "image/webp"),
        )
        for payload, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(_detect_image_type(payload), expected)

    def test_audio_mime_is_detected_from_magic_bytes(self):
        cases = (
            (b"ID3payload", "audio/mpeg"),
            (b"\\xff\\xfbpayload", "audio/mpeg"),
            (b"RIFFxxxxWAVEpayload", "audio/wav"),
            (b"OggSpayload", "audio/ogg"),
            (b"fLaCpayload", "audio/flac"),
            (b"0000ftypM4A payload", "audio/mp4"),
        )
        for payload, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(_detect_audio_type(payload), expected)

    def test_unknown_media_formats_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "unsupported image format"):
            _detect_image_type(b"not-an-image")
        with self.assertRaisesRegex(ValueError, "unsupported audio format"):
            _detect_audio_type(b"not-audio")


if __name__ == "__main__":
    unittest.main()
