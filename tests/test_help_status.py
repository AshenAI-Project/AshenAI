"""Help/status formatting and defer-first behavior."""

import asyncio
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch



class CompareProviderLabelTests(unittest.TestCase):
    def test_compare_titles_use_provider_labels(self):
        from bot.commands import AshenCog

        async def fake_complete(session, provider, model, key, messages):
            return f"answer from {provider}", None

        send = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            channel_id=5,
            response=SimpleNamespace(defer=AsyncMock(), send_message=send),
            followup=SimpleNamespace(send=send),
        )
        cog = object.__new__(AshenCog)
        cog.bot = SimpleNamespace(sem=asyncio.Semaphore(1), http_session=object())
        cog.allowed_here = AsyncMock(return_value=True)
        setup = {"provider": "openai", "model": "gpt-4o", "key": "k", "system": ""}
        with (
            patch("bot.commands.chat.load_setup", AsyncMock(return_value=setup)),
            patch("bot.commands.chat.load_key", AsyncMock(return_value="k")),
            patch("bot.commands.limits.check", AsyncMock(return_value=None)),
            patch("bot.commands.limits.today", AsyncMock(return_value=(0, 0))),
            patch(
                "bot.commands.gateway.complete", AsyncMock(side_effect=fake_complete)
            ),
            patch("bot.commands.chat.record_usage", AsyncMock()),
            patch(
                "bot.commands.provider_branding.provider_label",
                side_effect=lambda p: f"LOGO {p}",
            ),
        ):
            asyncio.run(
                AshenCog.compare_cmd.callback(
                    cog,
                    interaction,
                    "question",
                    other_model="claude-sonnet-4-5",
                    other_provider=SimpleNamespace(value="anthropic"),
                )
            )

        kw = send.await_args.kwargs
        titles = [e.title for e in kw["embeds"]]
        self.assertIn("LOGO openai", titles[0])
        self.assertIn("LOGO anthropic", titles[1])

    def test_compare_cmd_exists(self):
        from bot.commands import AshenCog

        self.assertTrue(hasattr(AshenCog, "compare_cmd"))


class HelpStatusTests(unittest.TestCase):
    def test_help_uses_components_v2_and_preserves_link_buttons(self):
        import discord
        from bot.commands import AshenCog, HelpLayoutView
        send = AsyncMock()
        interaction = SimpleNamespace(user=SimpleNamespace(id=42), response=SimpleNamespace(send_message=send))
        cog = object.__new__(AshenCog)
        cog.bot = object()
        asyncio.run(AshenCog.help_cmd.callback(cog, interaction))
        sent = send.await_args.kwargs
        self.assertTrue(sent['ephemeral'])
        view = sent['view']
        self.assertIsInstance(view, HelpLayoutView)
        self.assertIsInstance(view, discord.ui.LayoutView)
        self.assertEqual(len(view.children), 2)
        container, links = view.children
        self.assertIsInstance(container, discord.ui.Container)
        self.assertIsInstance(container.children[0], discord.ui.TextDisplay)
        self.assertIsInstance(container.children[1], discord.ui.MediaGallery)
        self.assertIsInstance(container.children[2], discord.ui.ActionRow)
        self.assertEqual(container.children[2].children[0].placeholder, 'Choose a category...')
        self.assertEqual([item.label for item in links.children], ['Website', 'Commands', 'Support'])
        self.assertTrue(all(item.style == discord.ButtonStyle.link for item in links.children))

    def test_help_overview_and_all_category_pages_keep_command_copy(self):
        from bot.commands import HelpLayoutView
        view = HelpLayoutView(42)
        overview = view.children[0].children[0].content
        self.assertIn('AI & Conversation', overview)
        self.assertIn('78 animated reaction GIFs', overview)
        self.assertIn('/setup', overview)
        self.assertNotIn('🔥', overview)
        for key, (label, asset, description, body) in HelpLayoutView.CATEGORIES.items():
            page = HelpLayoutView(42, key)
            container = page.children[0]
            self.assertEqual(len(container.children), 2)
            self.assertIn(label, container.children[0].content)
            self.assertEqual(container.children[1].children[0].placeholder, 'Choose a category...')
            self.assertEqual(container.children[0].content.split('\n', 1)[1], body)

class AboutFeaturePageTests(unittest.TestCase):
    def test_about_uses_components_v2_container_and_link_action_row(self):
        import discord
        from bot.commands import AboutLayoutView
        stats = {"Servers": "3", "Users": "20", "User installs": "5", "Shards": "1", "Uptime": "1h", "Ping": "42 ms"}
        view = AboutLayoutView(stats, owner_id=123)
        self.assertIsInstance(view, discord.ui.LayoutView)
        self.assertEqual(len(view.children), 2)
        container, links = view.children
        self.assertIsInstance(container, discord.ui.Container)
        self.assertIsInstance(links, discord.ui.ActionRow)
        self.assertEqual([item.label for item in links.children], ["Add AshenAI", "Website"])
        self.assertEqual([item.url for item in links.children], [AboutLayoutView.ADD_BOT_URL, AboutLayoutView.WEBSITE_URL])
        self.assertTrue(all(item.style == discord.ButtonStyle.link for item in links.children))

    def test_about_overview_text_is_compact_and_uses_our_assets(self):
        from bot.commands import AboutLayoutView, ICON_STATS
        stats = {"Servers": "3", "Users": "20", "User installs": "5", "Shards": "1", "Uptime": "1h", "Ping": "42 ms"}
        view = AboutLayoutView(stats, owner_id=123)
        container = view.children[0]
        text = container.children[0].content
        self.assertIn(f"### {__import__('bot.commands', fromlist=['icons']).icons.custom(ICON_STATS, '')} About AshenAI", text)
        for label, value in stats.items():
            shown = value.removesuffix(" ms") if label == "Ping" else value
            suffix = "ms" if label == "Ping" else ""
            self.assertIn(f"{label}: **{shown}{suffix}**", text)
        self.assertNotIn("LIVE STATISTICS", text)
        self.assertNotIn("all-in-one AI companion", text)

    def test_about_credits_use_profile_format_and_custom_assets(self):
        from bot.commands import AboutLayoutView, ICON_CROWN
        view = AboutLayoutView({}, owner_id=123, page="credits")
        text = view.children[0].children[0].content
        from bot import commands as command_module
        self.assertIn("### " + command_module.icons.custom(command_module.ICON_STATS, "") + " Credits", text)
        self.assertIn("[xYkel](https://discord.com/users/123)", text)
        self.assertIn(command_module.icons.custom(ICON_CROWN, ""), text)
        self.assertIn("Founder & Main Developer", text)
        self.assertIn("AI & Media Providers", text)
        self.assertNotIn("👑", text)
        self.assertNotIn("📊", text)

    def test_about_select_tracks_active_page_and_restricts_owner(self):
        from bot.commands import AboutLayoutView
        overview = AboutLayoutView({}, owner_id=123)
        select = overview.children[0].children[1].children[0]
        self.assertEqual(select.placeholder, "Overview")
        self.assertTrue(next(option for option in select.options if option.value == "overview").default)
        credits = AboutLayoutView({}, owner_id=123, page="credits")
        select = credits.children[0].children[1].children[0]
        self.assertEqual(select.placeholder, "Credits")
        self.assertTrue(next(option for option in select.options if option.value == "credits").default)


class SetupComponentsV2Tests(unittest.TestCase):
    def test_main_setup_is_components_v2_and_keeps_actions_below_card(self):
        import discord
        from bot.commands import UnifiedSetupView
        view = UnifiedSetupView(object(), owner_id=123)
        self.assertIsInstance(view, discord.ui.LayoutView)
        self.assertEqual(len(view.children), 2)
        container, actions = view.children
        self.assertIsInstance(container, discord.ui.Container)
        self.assertIsInstance(container.children[0], discord.ui.TextDisplay)
        self.assertIsInstance(container.children[1], discord.ui.ActionRow)
        self.assertEqual(
            [button.label for button in actions.children],
            ["Search providers", "Set up Image API", "Set up Great Sage Voice API"],
        )
        self.assertEqual(container.children[1].children[0].placeholder, "Choose your AI provider")

    def test_image_and_voice_panels_keep_picker_inside_container(self):
        import discord
        from bot.commands import MediaSetupLayoutView
        for service, expected, placeholder in (
            ("image", "CogView-3-Flash", "Choose an image provider"),
            ("voice", "Gemini Flash TTS Orus", "Choose a voice provider"),
        ):
            view = MediaSetupLayoutView(service, object(), owner_id=123)
            self.assertIsInstance(view, discord.ui.LayoutView)
            container = view.children[0]
            self.assertIsInstance(container, discord.ui.Container)
            self.assertIsInstance(container.children[0], discord.ui.TextDisplay)
            self.assertIsInstance(container.children[1], discord.ui.ActionRow)
            self.assertEqual(container.children[1].children[0].placeholder, placeholder)
            self.assertIn(expected, container.children[0].content)
            self.assertEqual(view.children[1].children[0].label, "Back to Setup")
            self.assertEqual(view.children[1].children[1].label, "Search providers")
            self.assertTrue(all(
                child.style == discord.ButtonStyle.link
                for row in view.children[2:]
                for child in row.children
            ))

    def test_setup_panel_copy_has_no_unicode_emoji_fallbacks(self):
        from bot.commands import UnifiedSetupView, MediaSetupLayoutView
        views = [
            UnifiedSetupView(object(), 123),
            MediaSetupLayoutView("image", object(), 123),
            MediaSetupLayoutView("voice", object(), 123),
        ]
        for view in views:
            content = view.children[0].children[0].content
            self.assertFalse(any(ord(char) > 0xFFFF for char in content))
