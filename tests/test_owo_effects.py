"""Unit tests for memory-safe OwO avatar effects and the expanded ash catalog."""
import asyncio
import datetime as dt
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord

from bot.owo_effects import (
    ALIASES,
    AVATAR_ACTIONS,
    AVATAR_CATEGORY_MEMES,
    AVATAR_CATEGORY_OVERLAYS,
    EFFECTS,
    EffectCard,
    _cooldown_remaining,
    _ship_score,
    _leading_target_and_text,
    avatar_url,
)
from bot.nekos import ASH_ACTIONS, ASH_HELP_CATEGORIES, ASH_REACTION_ACTIONS, AshHelpView


class OwoEffectCatalogTests(unittest.TestCase):
    def test_all_21_requested_canonical_effects_are_registered(self):
        self.assertEqual(len(EFFECTS), 26)
        self.assertEqual(len(AVATAR_CATEGORY_OVERLAYS), 24)
        self.assertEqual(len(AVATAR_CATEGORY_MEMES), 7)
        self.assertEqual(len(AVATAR_CATEGORY_OVERLAYS) + len(AVATAR_CATEGORY_MEMES), 31)
        self.assertTrue(set(EFFECTS).issubset(AVATAR_ACTIONS))
        self.assertTrue({"ship", "tweet", "quote"}.issubset(AVATAR_ACTIONS))
        self.assertEqual(ALIASES, {"pet": "headpat", "petpet": "headpat", "gray": "greyscale", "simp": "simpcard", "pass": "passed"})

    def test_existing_78_reaction_names_remain_registered(self):
        self.assertEqual(len(ASH_REACTION_ACTIONS), 78)
        self.assertTrue(ASH_REACTION_ACTIONS.issubset(ASH_ACTIONS))

    def test_help_view_contains_nine_categories_and_ten_dropdown_choices(self):
        view = AshHelpView(12345)
        self.assertIsInstance(view, discord.ui.LayoutView)
        self.assertEqual(view.timeout, 300)
        self.assertEqual(len(ASH_HELP_CATEGORIES), 9)
        select = view.children[0].children[1].children[0]
        self.assertEqual(select.placeholder, "Choose an Ash action category...")
        self.assertEqual(len(select.options), 10)
        self.assertIn(f"Browse **{len(ASH_ACTIONS)} commands across 9 categories.**", view.children[0].children[0].content)
        self.assertIn("ash ship @friend", view.children[0].children[0].content)

    def test_effect_card_uses_text_display_and_media_gallery(self):
        view = EffectCard("A pats B!", "attachment://pet.gif")
        self.assertIsInstance(view, discord.ui.LayoutView)
        container = view.children[0]
        self.assertIsInstance(container, discord.ui.Container)
        self.assertIsInstance(container.children[0], discord.ui.TextDisplay)
        self.assertIsInstance(container.children[1], discord.ui.MediaGallery)

    def test_avatar_url_uses_static_png_at_256px(self):
        class Avatar:
            def __init__(self):
                self.format = None
                self.size = None

            def with_format(self, value):
                self.format = value
                return self

            def with_size(self, value):
                self.size = value
                return self

            @property
            def url(self):
                return "https://cdn.discordapp.com/avatar.png"

        avatar = Avatar()
        member = SimpleNamespace(display_avatar=avatar)
        self.assertEqual(avatar_url(member), "https://cdn.discordapp.com/avatar.png")
        self.assertEqual(avatar.format, "png")
        self.assertEqual(avatar.size, 256)

    def test_ship_score_is_deterministic_and_order_independent(self):
        today = dt.date(2026, 12, 18)
        self.assertEqual(_ship_score(1, 2, today), _ship_score(2, 1, today))
        self.assertEqual(_ship_score(1, 2, today), _ship_score(1, 2, today))
        self.assertGreaterEqual(_ship_score(1, 2, today), 0)
        self.assertLessEqual(_ship_score(1, 2, today), 100)

    def test_leading_mention_is_parsed_for_text_commands(self):
        author = SimpleNamespace(id=1, name="author")
        target = SimpleNamespace(id=2, name="friend", display_name="Friend")
        message = SimpleNamespace(author=author, mentions=[target])
        selected, remaining = _leading_target_and_text("<@2> hello world", message)
        self.assertIs(selected, target)
        self.assertEqual(remaining, "hello world")

    def test_three_second_user_cooldown(self):
        _cooldown_remaining.cache_clear() if hasattr(_cooldown_remaining, "cache_clear") else None
        first = _cooldown_remaining(998877, now=100.0)
        second = _cooldown_remaining(998877, now=101.0)
        third = _cooldown_remaining(998877, now=103.1)
        self.assertEqual(first, 0.0)
        self.assertGreater(second, 1.9)
        self.assertEqual(third, 0.0)


if __name__ == "__main__":
    unittest.main()
