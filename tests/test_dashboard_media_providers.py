"""Dashboard media setup must share the exact native provider contract with Discord /setup."""
import unittest

from bot import provider_api


class DashboardMediaProviderContractTests(unittest.TestCase):
    def test_image_catalog_matches_native_media_adapters(self):
        self.assertEqual(
            set(provider_api._media_registry("image")),
            {"cloudflare", "zhipu", "aihorde"},
        )

    def test_voice_catalog_keeps_one_great_sage_engine(self):
        registry = provider_api._media_registry("voice")
        self.assertEqual(set(registry), {"deepgram"})
        self.assertEqual(
            [model for model, _label in registry["deepgram"].models],
            ["flux-cliff-en"],
        )

    def test_unknown_provider_is_not_connectable(self):
        with self.assertRaisesRegex(ValueError, "supported provider"):
            provider_api._validate_media_setup("image", {
                "provider": "some-new-provider",
                "model": "model-x",
                "apiKey": "not-a-real-key",
            })

    def test_unknown_model_is_not_connectable(self):
        with self.assertRaisesRegex(ValueError, "model listed"):
            provider_api._validate_media_setup("voice", {
                "provider": "deepgram",
                "model": "some-other-voice",
                "apiKey": "not-a-real-key",
            })

    def test_cloudflare_account_and_token_are_bound_into_one_secret(self):
        account = "a" * 32
        result = provider_api._validate_media_setup("image", {
            "provider": "cloudflare",
            "model": "@cf/black-forest-labs/flux-1-schnell",
            "accountId": account,
            "apiKey": "not-a-real-token",
        })
        self.assertEqual(result, (
            "cloudflare",
            "@cf/black-forest-labs/flux-1-schnell",
            account + "|not-a-real-token",
        ))

    def test_cloudflare_account_id_rejects_invalid_characters(self):
        with self.assertRaisesRegex(ValueError, "format is invalid"):
            provider_api._validate_media_setup("image", {
                "provider": "cloudflare",
                "model": "@cf/black-forest-labs/flux-1-schnell",
                "accountId": "12345678/evil",
                "apiKey": "not-a-real-token",
            })

    def test_ai_horde_can_use_anonymous_queue(self):
        result = provider_api._validate_media_setup("image", {
            "provider": "aihorde",
            "model": "stable-diffusion",
            "apiKey": "",
        })
        self.assertEqual(result, ("aihorde", "stable-diffusion", ""))

    def test_invalid_service_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Choose image or voice"):
            provider_api._media_registry("video")


if __name__ == "__main__":
    unittest.main()
