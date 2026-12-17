"""Natural `ash <action>` GIF triggers backed by shared nekosbest.Client."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import discord
from nekosbest import APIError, ClientError, NotFound

from bot.nekos import (
    ACTION_ALIASES,
    ACTION_PHRASES,
    ASH_ACTIONS,
    ASH_REACTION_ACTIONS,
    NEW_REACTION_ACTIONS,
    ASH_HELP_CATEGORIES,
    AshHelpView,
    ASH_ACTION_CATEGORIES,
    EMBER_COLOR,
    ash_help_text,
    build_gif_embed,
    download_reaction_gif,
    handle_ash_message,
    load_configured_action_gif,
    parse_ash_trigger,
    resolve_action,
)


class ParseAshTriggerTests(unittest.TestCase):
    def test_case_insensitive_action_and_optional_target_or_text(self):
        self.assertEqual(parse_ash_trigger("ASH HUG"), ("hug", ""))
        self.assertEqual(parse_ash_trigger("ash pat @friend"), ("pat", "@friend"))
        self.assertEqual(
            parse_ash_trigger("AsH wave @friend / hello there"),
            ("wave", "@friend / hello there"),
        )
        self.assertEqual(parse_ash_trigger("ash dance hello"), ("dance", "hello"))

    def test_unsupported_or_non_trigger_messages_do_not_match(self):
        for text in ("ash", "ash danceoff", "please ash hug", "ash hugx", "", None):
            self.assertIsNone(parse_ash_trigger(text))

    def test_required_reaction_categories(self):
        required = {
            # original set
            "hug",
            "pat",
            "wave",
            "wink",
            "dance",
            "smug",
            "cry",
            "slap",
            "bite",
            "bonk",
            "poke",
            "happy",
            "laugh",
            # requested action list 1
            "cuddle",
            "snuggle",
            "kiss",
            "pats",
            "boop",
            "handholding",
            "hold",
            "tickle",
            "nom",
            "lick",
            "greet",
            "highfive",
            "stare",
            "punch",
            "kill",
            "bully",
            "insult",
            # requested action list 2
            "blush",
            "lewd",
            "pout",
            "shrug",
            "sleepy",
            "smile",
            "thumbsup",
            "wag",
            "thinking",
            "triggered",
            "teehee",
            "deredere",
            "thonking",
            "scoff",
            "thumbs",
            "grin",
            # extras discovered on nekos.best
            "angry",
            "baka",
            "tableflip",
            "yeet",
            "kabedon",
            "lurk",
        }
        self.assertTrue(required.issubset(ASH_ACTIONS))

    def test_help_categories_cover_each_action_exactly_once(self):
        categorized = [
            action
            for _title, _asset, _fallback, actions in ASH_ACTION_CATEGORIES
            for action in actions
        ]
        self.assertEqual(set(categorized), set(ASH_REACTION_ACTIONS | NEW_REACTION_ACTIONS))
        self.assertEqual(len(categorized), len(set(categorized)))
        self.assertEqual(len(ASH_REACTION_ACTIONS), 78)

    def test_help_select_switches_category_immediately_for_owner(self):
        view = AshHelpView(owner_id=42)
        select = view.children[0].children[1].children[0]
        select._values = ["0"]
        response = SimpleNamespace(edit_message=AsyncMock(), send_message=AsyncMock(), is_done=MagicMock(return_value=False))
        interaction = SimpleNamespace(user=SimpleNamespace(id=42), response=response)
        asyncio.run(select.callback(interaction))
        response.edit_message.assert_awaited_once()
        updated = response.edit_message.await_args.kwargs["view"]
        self.assertIsInstance(updated, AshHelpView)
        self.assertEqual(updated.category, "0")

    def test_help_select_replies_ephemerally_to_other_users(self):
        view = AshHelpView(owner_id=42)
        select = view.children[0].children[1].children[0]
        select._values = ["1"]
        response = SimpleNamespace(edit_message=AsyncMock(), send_message=AsyncMock())
        interaction = SimpleNamespace(user=SimpleNamespace(id=99), response=response)
        asyncio.run(select.callback(interaction))
        response.send_message.assert_awaited_once()
        self.assertTrue(response.send_message.await_args.kwargs["ephemeral"])
        response.edit_message.assert_not_awaited()

    def test_help_text_uses_branded_categories_and_examples(self):
        output = ash_help_text()
        for title in (
            "AshenAI • Ash Actions",
            "Affection & Care",
            "Greetings & Social",
            "Emotions & Expressions",
            "Playful & Mischief",
            "Action & Combat",
            "Movement & Fun",
            "Gestures & Reactions",
            "ash hug @friend / hi",
        ):
            self.assertIn(title, output)

    def test_every_action_resolves_to_a_nekosbest_gif_category(self):
        from nekosbest.models import CATEGORIES

        png_only = {"neko", "waifu", "husbando", "kitsune"}
        for action in sorted(ASH_REACTION_ACTIONS):
            category = resolve_action(action)
            self.assertIn(category, CATEGORIES, action)
            self.assertNotIn(category, png_only, action)
        for alias, target in ACTION_ALIASES.items():
            self.assertIn(alias, ASH_ACTIONS, alias)
            self.assertIn(target, ASH_ACTIONS, alias)

    def test_every_action_has_solo_and_target_phrasing(self):
        self.assertEqual(set(ACTION_PHRASES), set(ASH_REACTION_ACTIONS))

    def test_status_fan_fact_action_count_matches(self):
        from core import status_extras

        fact = next(
            text
            for text in status_extras.FAN_FACTS
            if "`ash` reaction-GIF actions" in text
        )
        self.assertIn(f"{len(ASH_REACTION_ACTIONS)} shared `ash` reaction-GIF actions", fact)


class GifEmbedTests(unittest.TestCase):
    def _message(self, rest=""):
        return SimpleNamespace(
            author=SimpleNamespace(
                display_name="Ember",
                name="ember",
                display_avatar=SimpleNamespace(
                    url="https://cdn.discordapp.com/avatars/42/a.png"
                ),
                avatar_url="https://cdn.discordapp.com/avatars/42/a.png",
            ),
            mentions=[],
            content="",
        )

    def test_minimal_full_width_gif_card(self):
        result = SimpleNamespace(
            url="https://nekos.best/hug.gif",
            anime_name="Some Anime",
            artist_name="Artist",
            artist_href="https://example.com/artist",
            source_url="https://example.com/source",
            dimensions=SimpleNamespace(width=400, height=300),
        )
        message = self._message()
        embed = build_gif_embed("hug", "@friend", result, message=message)

        self.assertEqual(embed.color.value, 0xE8590C)
        self.assertEqual(EMBER_COLOR, 0xE8590C)
        self.assertEqual(embed.author.name, "Ember hugs friend!!")
        self.assertEqual(
            embed.author.icon_url,
            "https://cdn.discordapp.com/avatars/42/a.png",
        )
        self.assertEqual(embed.image.url, result.url)
        self.assertIsNone(embed.title)
        self.assertIsNone(embed.description)
        self.assertEqual(embed.fields, [])
        self.assertIsNone(embed.thumbnail.url)
        self.assertIsNone(embed.footer.text)
        self.assertNotIn("GIF URL", str(embed.to_dict()))
        self.assertNotIn("Anime", str(embed.to_dict()))
        self.assertNotIn("Artist", str(embed.to_dict()))
        self.assertNotIn("Source", str(embed.to_dict()))

    def test_attachment_url_is_used_for_full_media_rendering(self):
        result = SimpleNamespace(url="https://nekos.best/wave.gif")
        embed = build_gif_embed(
            "wave",
            "",
            result,
            message=self._message(),
            image_url="attachment://ashenai-reaction.gif",
        )
        self.assertEqual(embed.image.url, "attachment://ashenai-reaction.gif")

    def test_missing_metadata_does_not_add_fields_or_footer(self):
        result = SimpleNamespace(url="https://nekos.best/wave.gif")
        embed = build_gif_embed("wave", "", result, message=self._message())
        self.assertEqual(embed.author.name, "Ember waves!!")
        self.assertEqual(embed.fields, [])
        self.assertIsNone(embed.footer.text)
        self.assertIsNone(embed.thumbnail.url)

    def test_all_actions_have_natural_solo_and_target_phrasing(self):
        result = SimpleNamespace(url="https://nekos.best/action.gif")
        for action in sorted(ASH_ACTIONS):
            solo = build_gif_embed(action, "", result, message=self._message())
            targeted = build_gif_embed(
                action, "@friend / hi", result, message=self._message()
            )
            self.assertTrue(solo.author.name, action)
            self.assertTrue(solo.author.name.startswith("Ember"), action)
            self.assertTrue(solo.author.name.endswith("!!"), action)
            self.assertIn("Ember", targeted.author.name, action)
            self.assertIn("friend", targeted.author.name, action)
            self.assertTrue(targeted.author.name.endswith("!!"), action)
            self.assertIsNone(solo.title, action)
            self.assertIsNone(solo.description, action)
            self.assertEqual(solo.fields, [], action)

    def test_unrelated_mention_is_not_treated_as_target(self):
        message = self._message()
        message.mentions = [SimpleNamespace(id=123, display_name="Friend")]
        embed = build_gif_embed(
            "dance", "hello @Friend", SimpleNamespace(url="x"), message=message
        )
        self.assertEqual(embed.author.name, "Ember is dancing!!")

    def test_actual_discord_mention_uses_target_display_name(self):
        message = self._message()
        message.mentions = [
            SimpleNamespace(id=123, display_name="Friend", name="friend")
        ]
        embed = build_gif_embed(
            "dance",
            "<@123> / let's go",
            SimpleNamespace(url="https://nekos.best/dance.gif"),
            message=message,
        )
        self.assertEqual(embed.author.name, "Ember dances with Friend!!")

    def test_direct_calls_without_message_remain_minimal(self):
        embed = build_gif_embed("dance", "", SimpleNamespace(url="x"))
        self.assertEqual(embed.author.name, "Someone is dancing!!")
        self.assertIsNone(embed.title)
        self.assertIsNone(embed.description)
        self.assertEqual(embed.fields, [])
        self.assertIsNone(embed.footer.text)


class HandleAshMessageTests(unittest.TestCase):
    def _message(self, content="ash hug @friend / hi", *, bot=False, channel_id=5):
        return SimpleNamespace(
            content=content,
            author=SimpleNamespace(
                bot=bot,
                id=42,
                display_name="User",
                mention="<@42>",
                display_avatar=SimpleNamespace(
                    url="https://cdn.discordapp.com/avatars/42/a.png"
                ),
            ),
            mentions=[],
            channel=SimpleNamespace(id=channel_id, send=AsyncMock()),
        )

    def test_bot_messages_and_non_triggers_do_nothing(self):
        client = SimpleNamespace(get_image=AsyncMock())
        asyncio.run(handle_ash_message(self._message(bot=True), client))
        asyncio.run(handle_ash_message(self._message("hello"), client))
        client.get_image.assert_not_awaited()

    def test_matching_message_uses_components_v2_card(self):
        result = SimpleNamespace(url="https://nekos.best/hug.gif")
        client = SimpleNamespace(get_image=AsyncMock(return_value=result))
        message = self._message("ASH HUG @friend / hi")
        asyncio.run(handle_ash_message(message, client))
        client.get_image.assert_awaited_once_with("hug")
        kwargs = message.channel.send.await_args.kwargs
        self.assertIsInstance(kwargs["view"], discord.ui.LayoutView)
        self.assertEqual(kwargs["view"].children[0].children[0].content, "User hugs friend!!")
        self.assertNotIn("embed", kwargs)
        self.assertFalse(kwargs["allowed_mentions"].replied_user)

    def test_full_media_attachment_is_sent_when_gif_download_succeeds(self):
        result = SimpleNamespace(url="https://nekos.best/hug.gif")
        client = SimpleNamespace(get_image=AsyncMock(return_value=result))
        message = self._message("ash hug")
        message.channel.send = AsyncMock()
        with (
            patch("bot.nekos.download_reaction_gif", AsyncMock(return_value=b"GIF89aDATA")),
            patch("bot.nekos.send_webhook_or_reply", AsyncMock()) as fallback,
        ):
            asyncio.run(handle_ash_message(message, client, session=object()))

        message.channel.send.assert_awaited_once()
        kwargs = message.channel.send.await_args.kwargs
        self.assertIsInstance(kwargs["view"], discord.ui.LayoutView)
        self.assertEqual(kwargs["file"].filename, "ashenai-reaction.gif")
        fallback.assert_not_awaited()

    def test_components_v2_failure_falls_back_to_embed_with_gif_attachment(self):
        client = SimpleNamespace(get_image=AsyncMock())
        message = self._message("ash dance")
        message.channel.send = AsyncMock(side_effect=[RuntimeError("components unavailable"), None])
        gif_bytes = b"GIF89aCUSTOM"
        with (
            patch("bot.nekos.load_configured_action_gif", AsyncMock(return_value=gif_bytes)),
            patch("bot.nekos.send_webhook_or_reply", AsyncMock()) as reply,
        ):
            asyncio.run(handle_ash_message(message, client, session=object()))

        self.assertEqual(message.channel.send.await_count, 2)
        fallback = message.channel.send.await_args_list[1].kwargs
        self.assertIn("embed", fallback)
        self.assertEqual(fallback["file"].filename, "ashenai-reaction.gif")
        reply.assert_not_awaited()

    def test_avatar_effect_components_v2_failure_falls_back_to_embed(self):
        from bot.owo_effects import handle_avatar_action

        message = self._message("ash headpat")
        message.channel.send = AsyncMock(side_effect=[RuntimeError("components unavailable"), None])
        bot = SimpleNamespace(http_session=SimpleNamespace(closed=False))
        with (
            patch("bot.owo_effects._fetch_image", AsyncMock(return_value=b"GIF89aCUSTOM")),
            patch("bot.owo_effects.avatar_url", return_value="https://cdn.discordapp.com/avatars/42/a.png"),
        ):
            asyncio.run(handle_avatar_action(message, "headpat", "", bot))

        self.assertEqual(message.channel.send.await_count, 2)
        fallback = message.channel.send.await_args_list[1].kwargs
        self.assertIn("embed", fallback)
        self.assertEqual(fallback["file"].filename, "User_pat.gif")
        self.assertFalse(fallback["allowed_mentions"].replied_user)

    def test_gif_downloader_rejects_non_nekos_hosts_without_network(self):
        session = SimpleNamespace(get=AsyncMock())
        result = asyncio.run(
            download_reaction_gif(session, "https://example.com/not-a-gif.gif")
        )
        self.assertIsNone(result)
        session.get.assert_not_called()

    def test_result_list_is_accepted(self):
        result = SimpleNamespace(url="https://nekos.best/pat.gif")
        client = SimpleNamespace(get_image=AsyncMock(return_value=[result]))
        message = self._message("ash pat")
        asyncio.run(handle_ash_message(message, client))
        view = message.channel.send.await_args.kwargs["view"]
        self.assertIsInstance(view.children[0].children[1], discord.ui.MediaGallery)

    def test_bare_ash_gets_help_and_gif_without_type_lists_image_catalog(self):
        client = SimpleNamespace(get_image=AsyncMock())
        with patch("bot.nekos.send_webhook_or_reply", AsyncMock()) as reply:
            asyncio.run(handle_ash_message(self._message("ash"), client))
            self.assertIn("ash help", reply.await_args.args[1])
            reply.reset_mock()
            asyncio.run(handle_ash_message(self._message("ash gif"), client))
            self.assertTrue(reply.await_args.args[1].startswith("Available Image Types:" + chr(10)))
            self.assertIn("`animal_cat`", reply.await_args.args[1])
        client.get_image.assert_not_awaited()

    def test_ash_help_is_an_author_scoped_components_v2_dropdown(self):
        for text in ("ash help", "ASH HELP"):
            client = SimpleNamespace(get_image=AsyncMock())
            message = self._message(text)
            asyncio.run(handle_ash_message(message, client))
            client.get_image.assert_not_awaited()
            view = message.channel.send.await_args.kwargs["view"]
            self.assertIsInstance(view, AshHelpView)
            self.assertEqual(view.timeout, 300)
            self.assertEqual(len(ASH_HELP_CATEGORIES), 9)
            self.assertEqual(len(view.children[0].children[1].children[0].options), 10)
            self.assertIn(f"Browse **{len(ASH_ACTIONS)} commands across 9 categories.**", view.children[0].children[0].content)
            self.assertIn("ash ship @friend", view.children[0].children[0].content)

    def test_alias_action_fetches_the_mapped_category(self):
        result = SimpleNamespace(url="https://nekos.best/cuddle.gif")
        client = SimpleNamespace(get_image=AsyncMock(return_value=result))
        message = self._message("ash snuggle @friend")
        asyncio.run(handle_ash_message(message, client))
        client.get_image.assert_awaited_once_with("cuddle")
        view = message.channel.send.await_args.kwargs["view"]
        self.assertEqual(view.children[0].children[0].content, "User snuggles friend!!")

    def test_valid_ash_dance_logs_safe_progress_without_content_or_gif_url(self):
        result = SimpleNamespace(url="https://nekos.best/private-name.gif")
        client = SimpleNamespace(get_image=AsyncMock(return_value=result))
        message = self._message("ASH DANCE secret phrase not for logs")
        with (
            patch("bot.nekos.send_webhook_or_reply", AsyncMock()),
            self.assertLogs("ashen.nekos", level="INFO") as logs,
        ):
            asyncio.run(handle_ash_message(message, client))

        output = "\n".join(logs.output)
        self.assertIn("ash GIF trigger accepted action=dance", output)
        self.assertIn("ash GIF retrieved action=dance", output)
        self.assertIn("ash GIF delivered as Components V2 card action=dance", output)
        self.assertNotIn("secret phrase", output)
        self.assertNotIn("private-name", output)
        self.assertNotIn("https://", output)

    def test_ash_dance_uses_dance_gif_and_components_v2_delivery(self):
        result = SimpleNamespace(url="https://nekos.best/dance.gif", anime_name="Some Anime", artist_name="Artist", source_url="https://example.com/source")
        client = SimpleNamespace(get_image=AsyncMock(return_value=[result]))
        message = self._message("ASH DANCE @friend / let's go")
        asyncio.run(handle_ash_message(message, client))
        client.get_image.assert_awaited_once_with("dance")
        kwargs = message.channel.send.await_args.kwargs
        self.assertIsInstance(kwargs["view"], discord.ui.LayoutView)
        self.assertEqual(kwargs["view"].children[0].children[0].content, "User dances with friend!!")
        self.assertNotIn("embed", kwargs)
        self.assertFalse(kwargs["allowed_mentions"].replied_user)

    def test_gif_retrieval_and_delivery_errors_are_gracefully_contained(self):
        client = SimpleNamespace(get_image=AsyncMock(side_effect=RuntimeError("x")))
        with patch("bot.nekos.send_webhook_or_reply", AsyncMock()) as reply:
            asyncio.run(handle_ash_message(self._message("ash dance"), client))
        reply.assert_awaited_once()  # safe error reply attempt

        client = SimpleNamespace(
            get_image=AsyncMock(return_value=SimpleNamespace(url="https://x/dance.gif"))
        )
        with patch(
            "bot.nekos.send_webhook_or_reply",
            AsyncMock(side_effect=RuntimeError("x")),
        ):
            asyncio.run(handle_ash_message(self._message("ash dance"), client))

    def test_not_found_api_and_client_errors_are_graceful(self):
        for error in (NotFound(), APIError(503), ClientError("offline")):
            client = SimpleNamespace(get_image=AsyncMock(side_effect=error))
            reply = AsyncMock()
            message = self._message("ash cry")
            with patch("bot.nekos.send_webhook_or_reply", reply):
                asyncio.run(handle_ash_message(message, client))
            reply.assert_awaited_once()
            content = reply.await_args.args[1]
            self.assertNotIn("offline", content)
            if isinstance(error, NotFound):
                self.assertIn("couldn't find", content.lower())
            elif isinstance(error, APIError):
                self.assertIn("api error", content.lower())
            else:
                self.assertIn("connection", content.lower())

    def test_missing_url_is_graceful(self):
        client = SimpleNamespace(
            get_image=AsyncMock(return_value=SimpleNamespace(url=None))
        )
        reply = AsyncMock()
        with patch("bot.nekos.send_webhook_or_reply", reply):
            asyncio.run(handle_ash_message(self._message("ash happy"), client))
        self.assertIn("no gif", reply.await_args.args[1].lower())


    def test_custom_hug_uses_configured_gif_attachment(self):
        gif_bytes = b"GIF89aCUSTOM"
        client = SimpleNamespace(get_image=AsyncMock())
        message = self._message("ASH HUG")
        message.channel.send = AsyncMock()
        with (
            patch("bot.nekos.load_configured_action_gif", AsyncMock(return_value=gif_bytes)),
            patch("bot.nekos.download_reaction_gif", AsyncMock()) as downloader,
            patch("bot.nekos.send_webhook_or_reply", AsyncMock()) as fallback,
        ):
            asyncio.run(handle_ash_message(message, client, session=object()))
        client.get_image.assert_not_awaited()
        downloader.assert_not_awaited()
        kwargs = message.channel.send.await_args.kwargs
        self.assertIsInstance(kwargs["view"], discord.ui.LayoutView)
        self.assertEqual(kwargs["file"].filename, "ashenai-reaction.gif")
        self.assertIn("User shares a hug", kwargs["view"].children[0].children[0].content)
        fallback.assert_not_awaited()

    def test_custom_action_gif_is_used_for_non_hug_actions(self):
        gif_bytes = b"GIF89aCUSTOM"
        client = SimpleNamespace(get_image=AsyncMock())
        message = self._message("ASH DANCE")
        message.channel.send = AsyncMock()
        with (
            patch("bot.nekos.load_configured_action_gif", AsyncMock(return_value=gif_bytes)) as loader,
            patch("bot.nekos.download_reaction_gif", AsyncMock()) as downloader,
            patch("bot.nekos.send_webhook_or_reply", AsyncMock()) as fallback,
        ):
            asyncio.run(handle_ash_message(message, client, session=object()))
        loader.assert_awaited_once()
        self.assertEqual(loader.await_args.args[0], "dance")
        client.get_image.assert_not_awaited()
        downloader.assert_not_awaited()
        self.assertIsInstance(message.channel.send.await_args.kwargs["view"], discord.ui.LayoutView)
        fallback.assert_not_awaited()

    def test_configured_action_gif_folders_are_action_scoped(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            dance = root / "dance"
            shared = root / "shared"
            dance.mkdir()
            shared.mkdir()
            (dance / "one.gif").write_bytes(b"GIF89aDANCE")
            (shared / "shared.gif").write_bytes(b"GIF89aSHARED")
            with patch("bot.nekos.ASH_GIF_ROOT", root):
                result = asyncio.run(load_configured_action_gif("dance", None))
        self.assertIn(result, (b"GIF89aDANCE", b"GIF89aSHARED"))

    def test_custom_hug_uses_mentioned_user_in_action_text(self):
        gif_bytes = b"GIF89aCUSTOM"
        client = SimpleNamespace(get_image=AsyncMock())
        message = self._message("ash hug <@123>")
        message.mentions = [SimpleNamespace(id=123, display_name="Friend", name="friend")]
        message.channel.send = AsyncMock()
        with patch("bot.nekos.load_configured_action_gif", AsyncMock(return_value=gif_bytes)):
            asyncio.run(handle_ash_message(message, client, session=object()))
        self.assertIn("User hugs Friend", message.channel.send.await_args.kwargs["view"].children[0].children[0].content)

if __name__ == "__main__":
    unittest.main()
