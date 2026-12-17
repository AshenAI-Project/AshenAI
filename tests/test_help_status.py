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
    def _view(self, category=None, **kwargs):
        from bot.commands import UnifiedSetupView
        return UnifiedSetupView(object(), owner_id=123, mode="category" if category else "overview", category=category, **kwargs)

    def test_overview_uses_category_dropdown_and_only_search_action(self):
        import discord
        view = self._view()
        self.assertIsInstance(view, discord.ui.LayoutView)
        self.assertEqual(view.timeout, 300)
        self.assertEqual(len(view.children), 2)
        container, actions = view.children
        self.assertIsInstance(container, discord.ui.Container)
        self.assertIsInstance(container.children[0], discord.ui.TextDisplay)
        self.assertIsInstance(container.children[1], discord.ui.ActionRow)
        self.assertEqual(len(container.children[1].children), 1)
        select = container.children[1].children[0]
        self.assertEqual(select.placeholder, "Choose a setup category...")
        self.assertEqual([o.value for o in select.options], ["ai", "image", "voice"])
        self.assertEqual([o.label for o in select.options], ["AI Chat Providers", "Image Generation", "Great Sage Voice"])
        self.assertEqual([button.label for button in actions.children], ["Search providers"])
        self.assertIn("Encrypted & Private", container.children[0].content)
        self.assertTrue(select.custom_id)
        self.assertTrue(actions.children[0].custom_id)

    def test_category_pages_use_one_compact_back_search_row_without_link_clutter(self):
        import discord
        from bot.commands import UnifiedSetupView, gateway, providers
        expected = {
            "ai": ("Choose your AI provider", gateway.PROVIDERS),
            "image": ("Choose an image provider", list(providers.catalog.IMAGE_PROVIDERS)),
            "voice": ("Choose a voice provider", ["deepgram", "cloudflare"]),
        }
        for category, (placeholder, keys) in expected.items():
            view = UnifiedSetupView(object(), 123, mode="category", category=category)
            self.assertIsInstance(view, discord.ui.LayoutView)
            self.assertEqual(view.timeout, 300)
            self.assertEqual(len(view.children), 2)
            container, controls = view.children
            self.assertIsInstance(container, discord.ui.Container)
            self.assertIsInstance(container.children[0], discord.ui.TextDisplay)
            select = container.children[1].children[0]
            self.assertEqual(select.placeholder, placeholder)
            self.assertEqual([o.value for o in select.options], keys)
            self.assertEqual([b.label for b in controls.children], ["← Back", "Search providers"])
            self.assertEqual(len(controls.children), 2)
            self.assertIsNone(controls.children[0].emoji)
            self.assertTrue(select.custom_id)
            self.assertTrue(all(b.custom_id for b in controls.children))
            ids = [select.custom_id, *[b.custom_id for b in controls.children]]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertFalse(any(child is not container and any(getattr(item, "style", None) == discord.ButtonStyle.link for item in getattr(child, "children", [])) for child in view.children))

    def test_selected_provider_picker_shows_only_its_api_key_link(self):
        import discord
        from bot.commands import SetupModelSelectView, MediaModelSelectView, OpenRouterPicker
        ai = SetupModelSelectView(object(), "groq", 123)
        ai_links = [item for item in ai.children if isinstance(item, discord.ui.Button) and item.style == discord.ButtonStyle.link]
        self.assertEqual(len(ai_links), 1)
        self.assertEqual(ai_links[0].label, "Get Groq API Key")
        self.assertEqual(ai_links[0].url, "https://console.groq.com/keys")

        media = MediaModelSelectView("voice", "deepgram", 123, object())
        media_links = [item for item in media.children if isinstance(item, discord.ui.Button) and item.style == discord.ButtonStyle.link]
        self.assertEqual(len(media_links), 1)
        self.assertEqual(media_links[0].label, "Get Deepgram API Key")

        openrouter = OpenRouterPicker(object(), connected=False)
        router_links = [item for item in openrouter.children if isinstance(item, discord.ui.Button) and item.style == discord.ButtonStyle.link]
        self.assertEqual(len(router_links), 1)
        self.assertEqual(router_links[0].label, "Get OpenRouter API Key")

    def test_great_sage_setup_copy_only_lists_zeus_backends(self):
        from bot.commands import UnifiedSetupView

        view = UnifiedSetupView(object(), 123, mode="overview")
        body = view.children[0].children[0].content
        self.assertIn("Deepgram Aura-2 Zeus", body)
        self.assertIn("Cloudflare Aura-1 Zeus", body)
        self.assertNotIn("Google AI Studio", body)
        self.assertNotIn("Gemini TTS", body)

    def test_voice_catalog_exposes_only_the_two_zeus_backends(self):
        from core.providers.catalog import VOICE_PROVIDERS
        self.assertEqual(set(VOICE_PROVIDERS), {"deepgram", "cloudflare"})
        self.assertIn("aura-2-zeus-en", [m for m, _ in VOICE_PROVIDERS["deepgram"].models])
        self.assertIn("@cf/deepgram/aura-1", [m for m, _ in VOICE_PROVIDERS["cloudflare"].models])

    def test_setup_layout_custom_ids_are_unique_between_views(self):
        first = self._view()
        second = self._view()
        first_id = first.children[0].children[1].children[0].custom_id
        second_id = second.children[0].children[1].children[0].custom_id
        self.assertNotEqual(first_id, second_id)

    def test_setup_copy_uses_custom_assets_without_unicode_emoji(self):
        from bot.commands import UnifiedSetupView
        views = [
            UnifiedSetupView(object(), 123),
            UnifiedSetupView(object(), 123, mode="category", category="ai"),
            UnifiedSetupView(object(), 123, mode="category", category="image"),
            UnifiedSetupView(object(), 123, mode="category", category="voice"),
        ]
        for view in views:
            content = view.children[0].children[0].content
            self.assertFalse(any(ord(char) > 0xFFFF for char in content))
