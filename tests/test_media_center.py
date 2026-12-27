"""Regression tests for the private media command center."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from bot import media_center


class MediaCenterTests(unittest.TestCase):
    def test_center_registers_command_and_all_topics(self):
        names = {command.name for command in media_center.MediaCenterCog.__cog_app_commands__}
        self.assertIn("media", names)
        self.assertEqual(
            {option.value for option in media_center.MediaSectionSelect().options},
            {"generate", "setup", "usage", "manage"},
        )

    def test_media_guidance_matches_supported_features_and_limits(self):
        generate = media_center.media_embed("generate").description
        usage = media_center.media_embed("usage").description
        manage = media_center.media_embed("manage").description
        self.assertIn("/imagine", generate)
        self.assertIn("/speak", generate)
        self.assertIn("video generation is not offered", generate)
        self.assertIn("10 generations per user", usage)
        self.assertIn("UTC day", usage)
        self.assertIn("/mediareset", manage)
        self.assertIn("configured bot owner", manage)

    def test_unknown_section_falls_back_to_generate(self):
        self.assertEqual(
            media_center.media_embed("unknown").description,
            media_center.media_embed("generate").description,
        )


if __name__ == "__main__":
    unittest.main()
