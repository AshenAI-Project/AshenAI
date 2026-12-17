"""Coverage for the expanded OwO / Waifu image command router."""
import asyncio
import inspect
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import discord

from bot import nekos


class OwoImageCatalogTests(unittest.TestCase):
    def test_all_requested_categories_and_static_pic_types_are_registered(self):
        self.assertGreaterEqual(len(nekos.OWO_CATEGORIES), 100)
        self.assertEqual(len(nekos.OWO_STATIC_CATEGORIES), 31)
        self.assertTrue(nekos.OWO_STATIC_CATEGORIES.issubset(nekos.OWO_CATEGORIES))
        self.assertTrue({"waifu", "nsfw", "animal_cat", "waifu_insult", "eevee", "holo", "husbando", "kitsune", "okami", "senko", "shinobu", "shiro", "tail"}.issubset(nekos.OWO_ACTIONS))
        self.assertTrue(nekos.NEW_REACTION_ACTIONS.issubset(nekos.ASH_ACTIONS))
        self.assertTrue({"random", "combo", "rate", "vs"}.issubset(nekos.ASH_ACTIONS))
        self.assertNotIn("waifu.im", inspect.getsource(nekos._fetch_owo_image))

    def test_underscore_commands_parse(self):
        self.assertEqual(nekos.parse_ash_trigger("ash animal_cat"), ("animal_cat", ""))
        self.assertEqual(nekos.parse_ash_trigger("ash waifu_insult @friend"), ("waifu_insult", "@friend"))

    def test_cat_api_array_payload_is_supported(self):
        self.assertEqual(
            nekos._image_from_payload([{"url": "https://images.example/cat.jpg"}]),
            "https://images.example/cat.jpg",
        )

    def test_custom_gif_starter_is_created_and_loaded(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "custom_gifs.json"
            with patch.object(nekos, "CUSTOM_GIFS_PATH", path):
                loaded = nekos.load_custom_gifs()
                self.assertTrue(path.exists())
                self.assertIn("bang", loaded)
                self.assertEqual(loaded["bang"], [])

    def test_custom_gif_fallback_works_without_http_session(self):
        message = SimpleNamespace(
            content="ash bang",
            author=SimpleNamespace(bot=False, id=42, display_name="User", name="user"),
            mentions=[],
            channel=SimpleNamespace(send=AsyncMock()),
        )
        with patch.dict(nekos.CUSTOM_GIFS, {"bang": ["https://cdn.example/bang.gif"]}):
            asyncio.run(nekos.handle_ash_message(message, SimpleNamespace(), session=None))
        sent = message.channel.send.await_args.kwargs
        self.assertIsInstance(sent["view"], discord.ui.LayoutView)
        self.assertIsInstance(sent["view"].children[0], discord.ui.Container)
        self.assertIsInstance(sent["view"].children[0].children[1], discord.ui.MediaGallery)


    def test_ash_help_has_clean_branding_and_dynamic_category_counts(self):
        text = nekos._ash_help_overview()
        total = sum(len(actions) for _, _, _, actions in nekos.ASH_HELP_CATEGORIES)
        self.assertIn("AshenAI • Ash Actions", text)
        self.assertIn("Ash Images & Waifu", text)
        self.assertNotIn("OwO", text)
        self.assertIn(f"Browse **{total} commands across {len(nekos.ASH_HELP_CATEGORIES)} categories.**", text)
        self.assertIn(f"Browse **{total} commands across {len(nekos.ASH_HELP_CATEGORIES)} categories.**", nekos.ash_help_text())
        self.assertIn("<a:ai_animated_heart_eyes:1582717471851413555> **Ash Images & Waifu**", text)
        self.assertIn("<a:ai_animated_silly:1582717499328167987> **Avatar Overlays, Filters & Memes**", text)
        self.assertNotIn("<:ai_logo_flame:1580214599481958410> **Ash Images & Waifu**", text)
        self.assertNotIn("<:ai_logo_flame:1580214599481958410> **Avatar Overlays, Filters & Memes**", text)
        self.assertIn("<a:ai_animated_heart_eyes:1582717471851413555>", nekos._ash_category_content(str(len(nekos.ASH_HELP_CATEGORIES) - 2)))
        self.assertIn("<a:ai_animated_silly:1582717499328167987>", nekos._ash_category_content(str(len(nekos.ASH_HELP_CATEGORIES) - 1)))
        self.assertIn("`ash airkiss`", nekos._ash_category_content("0"))
        self.assertIn("How to use", nekos._ash_category_content("0"))

    def test_provider_capabilities_are_separate_and_keyless(self):
        self.assertIn("hug", nekos.PURRBOT_GIF_TAGS)
        self.assertIn("airkiss", nekos.OTAKUGIFS_TAGS)
        self.assertIn("neko", nekos.WAIFU_PICS_TAGS)
        self.assertNotIn("nani", nekos.PURRBOT_GIF_TAGS)
        self.assertIn("ClientTimeout(total=8)", inspect.getsource(nekos._get_json))
        self.assertEqual(nekos._image_from_payload({"results": [{"url": "https://cdn.example/hug.gif"}]}, "results.0.url"), "https://cdn.example/hug.gif")
        self.assertIsNone(nekos._image_from_payload({"url": "http://cdn.example/hug.gif"}))
        self.assertIsNone(nekos._image_from_payload({"url": "https://user:pass@cdn.example/hug.gif"}))

    def test_purrbot_uses_documented_v2_route_and_cdn(self):
        async def run():
            with patch("bot.nekos._get_json", new=AsyncMock(return_value={
                "link": "https://cdn.purrbot.site/sfw/hug/gif/hug_001.gif"
            })) as get_json:
                result = await nekos._fetch_owo_image("hug", SimpleNamespace(closed=False))
            self.assertEqual(result, "https://cdn.purrbot.site/sfw/hug/gif/hug_001.gif")
            self.assertEqual(get_json.await_args.args[1], "https://api.waifu.pics/sfw/hug")
            # The first provider is nekos.best; the next configured compatible provider is PurrBot.
            self.assertEqual(get_json.await_args_list[1].args[1], "https://api.purrbot.site/v2/img/sfw/hug/gif")
        asyncio.run(run())

    def test_static_pic_never_uses_gif_only_provider_or_custom_gif(self):
        async def run():
            with patch("bot.nekos._get_json", new=AsyncMock()) as get_json:
                result = await nekos._fetch_owo_image("hug", SimpleNamespace(closed=False), prefer_static=True)
            self.assertIsNone(result)
            get_json.assert_not_awaited()
        asyncio.run(run())

    def test_provider_cdn_host_is_checked(self):
        async def run():
            with patch("bot.nekos._get_json", new=AsyncMock(return_value={
                "link": "https://attacker.example/hug.gif"
            })):
                result = await nekos._try_image_provider(
                    SimpleNamespace(), "PurrBot", "https://api.purrbot.site/v2/img/sfw/hug/gif",
                    "link", allowed_hosts={"cdn.purrbot.site"},
                )
            self.assertIsNone(result)
        asyncio.run(run())

    def test_ash_help_dropdown_is_components_v2_and_uses_animated_emoji(self):
        view = nekos.AshHelpView(owner_id=123)
        self.assertIsInstance(view, discord.ui.LayoutView)
        self.assertEqual(view.timeout, 300)
        self.assertIsInstance(view.children[0], discord.ui.Container)
        select = view.children[0].children[1].children[0]
        self.assertIsInstance(select, discord.ui.Select)
        self.assertEqual(len(select.options), len(nekos.ASH_HELP_CATEGORIES) + 1)
        heart = next(option for option in select.options if option.label == "Affection & Care")
        self.assertEqual(heart.emoji.name, "ai_animated_heart_eyes")
        self.assertTrue(heart.emoji.animated)

    def test_nsfw_text_channel_and_thread_parent_rules(self):
        text_channel = MagicMock(spec=discord.TextChannel)
        text_channel.is_nsfw.return_value = True
        self.assertTrue(nekos._nsfw_channel_allowed(text_channel))
        thread = MagicMock(spec=discord.Thread)
        thread.parent = text_channel
        self.assertTrue(nekos._nsfw_channel_allowed(thread))
        thread.parent = None
        self.assertFalse(nekos._nsfw_channel_allowed(thread))


class OwoImageCommandTests(unittest.TestCase):
    def _message(self, content):
        return SimpleNamespace(
            content=content,
            author=SimpleNamespace(bot=False, id=42, display_name="User", name="user"),
            mentions=[],
            channel=SimpleNamespace(send=AsyncMock()),
        )

    def test_gif_without_type_lists_exact_catalog_heading_and_all_types(self):
        message = self._message("ash gif")
        with patch("bot.nekos.send_webhook_or_reply", AsyncMock()) as reply:
            asyncio.run(nekos.handle_ash_message(message, SimpleNamespace(), session=object()))
        output = reply.await_args.args[1]
        self.assertTrue(output.startswith("Available Image Types:\n"))
        self.assertIn("`animal_cat`", output)
        self.assertIn("`nsfw`", output)
        self.assertTrue(output.endswith("*Some types will not work on pic*"))

    def test_pic_rejects_gif_only_action_and_suggests_gif_command(self):
        message = self._message("ash pic hug")
        with patch("bot.nekos.send_webhook_or_reply", AsyncMock()) as reply:
            asyncio.run(nekos.handle_ash_message(message, SimpleNamespace(), session=object()))
        self.assertIn("does not work on pic", reply.await_args.args[1])
        self.assertIn("ash gif hug", reply.await_args.args[1])

    def test_nsfw_command_stops_before_api_outside_age_restricted_channel(self):
        message = self._message("ash nsfw")
        session = SimpleNamespace(closed=False, get=AsyncMock())
        with (
            patch("bot.nekos._nsfw_channel_allowed", return_value=False),
            patch("bot.nekos._fetch_owo_image", AsyncMock()) as fetch,
            patch("bot.nekos.send_webhook_or_reply", AsyncMock()) as reply,
        ):
            asyncio.run(nekos.handle_ash_message(message, SimpleNamespace(), session=session))
        fetch.assert_not_awaited()
        self.assertEqual(
            reply.await_args.args[1],
            "🔞 This command can only be used in an Age-Restricted (NSFW) channel.",
        )

    def test_gif_nsfw_and_pic_nsfw_are_both_guarded_before_fetch(self):
        session = SimpleNamespace(closed=False, get=AsyncMock())
        for command in ("ash gif nsfw", "ash pic nsfw"):
            message = self._message(command)
            with (
                patch("bot.nekos._nsfw_channel_allowed", return_value=False),
                patch("bot.nekos._fetch_owo_image", AsyncMock()) as fetch,
                patch("bot.nekos.send_webhook_or_reply", AsyncMock()),
            ):
                asyncio.run(nekos.handle_ash_message(message, SimpleNamespace(), session=session))
            fetch.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
