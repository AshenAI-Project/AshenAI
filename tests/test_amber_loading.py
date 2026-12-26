"""Regression tests for AshenAI's amber loading treatment."""

import unittest


class AmberLoadingIndicatorTests(unittest.TestCase):
    def test_loading_embed_uses_amber_brand_color_and_rotating_frames(self):
        from bot.chat import LOADING_AMBER, LOADING_FRAMES, loading_embed

        self.assertEqual(len(LOADING_FRAMES), 4)
        self.assertEqual(len(set(LOADING_FRAMES)), 4)
        for frame in range(len(LOADING_FRAMES)):
            embed = loading_embed(frame, "Generating your answer")
            self.assertEqual(embed.color.value, LOADING_AMBER)
            self.assertIn("AshenAI is thinking", embed.title)
            self.assertEqual(embed.description, "Generating your answer")
            self.assertEqual(embed.footer.text, "AshenAI • live generation")
