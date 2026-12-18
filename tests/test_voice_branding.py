import unittest

import discord

from bot.commands import UnifiedSetupView
from bot.media_cog import _voice_response_embed
from core import provider_branding


class GreatSageVoiceBrandingTests(unittest.TestCase):
    def test_setup_card_contains_official_logo_and_brand_image(self):
        view = UnifiedSetupView(
            bot=object(),
            owner_id=123,
            mode="category",
            category="voice",
        )

        sections = [
            item for item in view.children
            if isinstance(item, discord.ui.Section)
        ]
        galleries = [
            item for item in view.children
            if isinstance(item, discord.ui.MediaGallery)
        ]

        self.assertEqual(len(sections), 1)
        self.assertIsInstance(sections[0].accessory, discord.ui.Thumbnail)
        self.assertEqual(
            sections[0].accessory.media.url,
            provider_branding.logo_url("deepgram"),
        )
        self.assertEqual(len(galleries), 1)
        self.assertEqual(len(galleries[0].items), 1)
        self.assertEqual(
            galleries[0].items[0].media.url,
            provider_branding.image_url("deepgram"),
        )

    def test_speech_response_uses_the_same_provider_brand_assets(self):
        embed = _voice_response_embed("deepgram", "flux-cliff-en")

        self.assertEqual(embed.thumbnail.url, provider_branding.logo_url("deepgram"))
        self.assertEqual(embed.image.url, provider_branding.image_url("deepgram"))
        self.assertIn("Deepgram", embed.description)
        self.assertIn("flux-cliff-en", embed.description)


if __name__ == "__main__":
    unittest.main()
