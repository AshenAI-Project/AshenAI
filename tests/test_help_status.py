"""Help/status formatting and defer-first behavior."""

import asyncio
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch



class CompareProviderLabelTests(unittest.TestCase):
    def test_compare_titles_use_provider_labels(self):
        from bot.commands import AshenCog

        async def fake_complete_route(session, route, messages, route_state):
            return f"answer from {route['provider']}", {"total_tokens": 2}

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
        complete_route = AsyncMock(side_effect=fake_complete_route)
        with (
            patch("core.ai_policy.model_allowed_for_user", AsyncMock(return_value=True)),
            patch("bot.commands.chat.load_setup", AsyncMock(return_value=setup)),
            patch("bot.commands.chat.load_key", AsyncMock(return_value="k")),
            patch("bot.commands.limits.check", AsyncMock(return_value=None)),
            patch("bot.commands.limits.reserve_personal_budget", AsyncMock(return_value=(1024, "compare-reservation"))),
            patch("bot.commands.chat.build_system", AsyncMock(return_value=("SYSTEM PROMPT", False))),
            patch("bot.commands.limits.complete_usage", side_effect=lambda usage, messages, text: usage),
            patch("bot.commands.gateway.complete_route", complete_route),
            patch("bot.commands.chat.record_usage_batch", AsyncMock()),
            patch(
                "bot.commands.provider_branding.provider_label",
                side_effect=lambda p: f"LOGO {p}",
            ),
        ):
            awaitable = AshenCog.run_compare(
                cog, interaction, "question", "claude-sonnet-4-5", "anthropic"
            )
            asyncio.run(awaitable)

        kw = send.await_args.kwargs
        self.assertEqual(len(complete_route.await_args_list), 2)
        self.assertTrue(all(
            call.args[2][0]["content"] == "SYSTEM PROMPT"
            for call in complete_route.await_args_list
        ))
        titles = [e.title for e in kw["embeds"]]
        self.assertIn("LOGO openai", titles[0])
        self.assertIn("LOGO anthropic", titles[1])

    def test_compare_remains_available_as_standalone_and_ask_option(self):
        from bot.commands import AshenCog

        self.assertTrue(hasattr(AshenCog, "compare_cmd"))
        self.assertTrue(hasattr(AshenCog, "run_compare"))


class IdentityConfigurationTests(unittest.TestCase):
    def test_custom_identity_name_and_prompt_do_not_change_provider_or_model(self):
        from discord import app_commands
        from bot.commands import AshenCog

        execute = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(send_message=AsyncMock()),
        )
        cog = object.__new__(AshenCog)
        with patch("bot.commands.db.execute", execute):
            asyncio.run(
                AshenCog.identity_cmd.callback(
                    cog,
                    interaction,
                    app_commands.Choice(name="custom", value="custom"),
                    custom_name="Study Partner",
                    custom_text="Teach patiently and use examples.",
                )
            )

        sql, params = execute.await_args.args
        self.assertIn("personality", sql)
        self.assertIn("custom_prompt", sql)
        self.assertNotIn("provider=excluded.provider", sql)
        self.assertNotIn("model=excluded.model", sql)
        self.assertEqual(params[0:3], (
            42,
            "custom",
            "You are Study Partner.\n\nTeach patiently and use examples.",
        ))
        interaction.response.send_message.assert_awaited_once()
        self.assertIn("Study Partner", interaction.response.send_message.await_args.args[0])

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

    def test_settings_command_opens_the_private_setup_hub(self):
        from bot.commands import AshenCog, UnifiedSetupView

        send = AsyncMock()
        followup = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=followup),
        )
        cog = object.__new__(AshenCog)
        cog.bot = object()
        with patch("bot.commands.insights.record_event", AsyncMock()), patch(
            "bot.commands._setup_connection_status", AsyncMock(return_value={"ai": "connected"})
        ):
            asyncio.run(AshenCog.settings_cmd.callback(cog, interaction))

        interaction.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
        followup.assert_awaited_once()
        self.assertTrue(followup.await_args.kwargs["ephemeral"])
        self.assertIsInstance(followup.await_args.kwargs["view"], UnifiedSetupView)

    def test_help_overview_and_all_category_pages_keep_command_copy(self):
        from bot.commands import HelpLayoutView
        view = HelpLayoutView(42)
        overview = view.children[0].children[0].content
        self.assertIn('AI & Conversation', overview)
        self.assertIn('78 animated reaction GIFs', overview)
        self.assertIn('/settings panel', overview)
        self.assertIn('/chat', overview)
        self.assertNotIn('🔥', overview)
        for key, (label, asset, description, body) in HelpLayoutView.CATEGORIES.items():
            page = HelpLayoutView(42, key)
            container = page.children[0]
            self.assertEqual(len(container.children), 2)
            self.assertIn(label, container.children[0].content)
            self.assertEqual(container.children[1].children[0].placeholder, 'Choose a category...')
            self.assertEqual(container.children[0].content.split('\n', 1)[1], body)
        settings = HelpLayoutView(42, "settings").children[0].children[0].content
        self.assertNotIn("/aimode", settings)
        self.assertIn("/settings panel", settings)
        self.assertNotIn("/setup", settings)
        self.assertIn("/settings keys", settings)
        self.assertIn("optional starter availability", settings)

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


class SetupComponentsV2Tests(unittest.IsolatedAsyncioTestCase):
    def _view(self, category=None, **kwargs):
        from bot.commands import UnifiedSetupView
        return UnifiedSetupView(object(), owner_id=123, mode="category" if category else "overview", category=category, **kwargs)

    def test_overview_uses_category_dropdown_search_and_discovery_actions(self):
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
        self.assertEqual([o.value for o in select.options], ["identity", "ai", "image", "voice"])
        self.assertEqual([o.label for o in select.options], ["AI Identity", "AI Chat Providers", "Image Generation", "Great Sage Voice"])
        self.assertEqual([button.label for button in actions.children], ["Open dashboard setup"])
        self.assertIn("Encrypted & Private", container.children[0].content)
        self.assertTrue(select.custom_id)
        self.assertTrue(actions.children[0].url)

    def test_category_pages_use_compact_controls_and_one_fixed_voice(self):
        import discord
        from bot.commands import UnifiedSetupView, gateway, providers

        for category in ("ai", "image"):
            view = UnifiedSetupView(object(), 123, mode="category", category=category)
            self.assertIsInstance(view, discord.ui.LayoutView)
            self.assertEqual(view.timeout, 300)
            self.assertEqual(len(view.children), 2)
            container, controls = view.children
            self.assertIsInstance(container, discord.ui.Container)
            self.assertIsInstance(container.children[0], discord.ui.TextDisplay)
            select = container.children[1].children[0]
            expected = gateway.PROVIDERS if category == "ai" else list(providers.catalog.IMAGE_PROVIDERS)
            self.assertEqual([o.value for o in select.options], list(expected))
            expected_controls = ["← Back"] + (["Fallback order"] if category == "ai" else [])
            self.assertEqual([b.label for b in controls.children], expected_controls)
            self.assertTrue(select.custom_id)
            self.assertTrue(all(b.custom_id for b in controls.children))

        voice = UnifiedSetupView(object(), 123, mode="category", category="voice")
        self.assertEqual(len(voice.children), 4)
        voice_section, brand_gallery, connect_row, back_row = voice.children
        self.assertIsInstance(voice_section, discord.ui.Section)
        self.assertIsInstance(voice_section.accessory, discord.ui.Thumbnail)
        self.assertIsInstance(brand_gallery, discord.ui.MediaGallery)
        self.assertEqual(len(brand_gallery.items), 1)
        connect = connect_row.children[0]
        self.assertIsInstance(connect, discord.ui.Button)
        self.assertEqual(connect.label, "Connect Great Sage Voice API")
        self.assertEqual([b.label for b in back_row.children], ["← Back"])
        self.assertIn("Deepgram Flux Cliff", voice_section.children[0].content)
        self.assertIn("there is no voice picker", voice_section.children[0].content)

    def test_identity_category_offers_default_presets_and_custom_identity(self):
        import discord
        from bot.commands import UnifiedSetupView

        view = UnifiedSetupView(
            object(), 123, mode="identity", category="identity"
        )
        self.assertEqual(len(view.children), 2)
        container, actions = view.children
        self.assertIsInstance(container, discord.ui.Container)
        select = container.children[1].children[0]
        self.assertEqual(select.placeholder, "Choose an AI identity")
        self.assertEqual(
            [option.value for option in select.options],
            ["great_sage", "friendly", "coder", "teacher", "sarcastic", "custom"],
        )
        self.assertTrue(next(option for option in select.options if option.value == "great_sage").default)
        self.assertEqual([button.label for button in actions.children], ["Create custom identity", "← Back"])
        body = container.children[0].content
        self.assertIn("Great Sage (default)", body)
        self.assertIn("independent of your AI provider, model", body)

    def test_selected_provider_picker_shows_only_its_api_key_link(self):
        import discord
        from bot.commands import SetupModelSelectView, MediaModelSelectView, OpenRouterPicker
        ai = SetupModelSelectView(object(), "groq", 123)
        ai_links = [item for item in ai.children if isinstance(item, discord.ui.Button) and item.style == discord.ButtonStyle.link]
        self.assertEqual(len(ai_links), 1)
        self.assertEqual(ai_links[0].label, "Get Groq API Key")
        self.assertEqual(ai_links[0].url, "https://console.groq.com/keys")
        self.assertFalse(any(getattr(item, "label", "") == "Search models" for item in ai.children))

        media = MediaModelSelectView("voice", "deepgram", 123, object())
        media_links = [item for item in media.children if isinstance(item, discord.ui.Button) and item.style == discord.ButtonStyle.link]
        self.assertEqual(len(media_links), 1)
        self.assertEqual(media_links[0].label, "Get Deepgram API Key")
        self.assertFalse(any(getattr(item, "label", "") == "Search models" for item in media.children))

        openrouter = OpenRouterPicker(object(), connected=False)
        router_links = [item for item in openrouter.children if isinstance(item, discord.ui.Button) and item.style == discord.ButtonStyle.link]
        self.assertEqual(len(router_links), 1)
        self.assertEqual(router_links[0].label, "Get OpenRouter API Key")

    def test_great_sage_setup_copy_only_lists_the_fixed_flux_voice(self):
        from bot.commands import UnifiedSetupView

        view = UnifiedSetupView(object(), 123, mode="overview")
        body = view.children[0].children[0].content
        self.assertIn("Deepgram Flux Cliff", body)
        self.assertNotIn("Aura-2 Zeus", body)
        self.assertNotIn("Aura-1 Zeus", body)
        self.assertNotIn("Cloudflare Aura", body)

    def test_voice_catalog_exposes_only_the_fixed_flux_voice(self):
        from core.providers.catalog import VOICE_PROVIDERS
        self.assertEqual(set(VOICE_PROVIDERS), {"deepgram"})
        self.assertEqual(
            [m for m, _ in VOICE_PROVIDERS["deepgram"].models],
            ["flux-cliff-en"],
        )

    def test_setup_layout_custom_ids_are_unique_between_views(self):
        first = self._view()
        second = self._view()
        first_id = first.children[0].children[1].children[0].custom_id
        second_id = second.children[0].children[1].children[0].custom_id
        self.assertNotEqual(first_id, second_id)

    def test_keys_view_never_displays_secret_material(self):
        from bot.commands import ManageKeysView

        view = ManageKeysView(
            object(),
            123,
            "openai",
            [{
                "id": "credential-id",
                "key": "this-is-a-secret",
                "created_at": 10,
                "last_used": None,
                "priority": 2,
            }],
        )
        embed = view.build_embed()
        self.assertIn("Managed credential", embed.description)
        self.assertIn("Primary", embed.description)
        self.assertNotIn("this-is-a-secret", embed.description)
        self.assertEqual(len(view.children), 4)

    async def test_keys_view_rejects_another_users_interaction(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from bot.commands import ManageKeysView

        view = ManageKeysView(
            object(), 123, "openai",
            [{"id": "key-1", "key": "secret", "created_at": 1, "last_used": None}],
        )
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=999),
            response=SimpleNamespace(send_message=AsyncMock()),
        )
        self.assertFalse(await view.interaction_check(interaction))
        interaction.response.send_message.assert_awaited_once()
        self.assertTrue(interaction.response.send_message.await_args.kwargs["ephemeral"])

    def test_setup_copy_uses_custom_assets_without_unicode_emoji(self):
        from bot.commands import UnifiedSetupView
        views = [
            UnifiedSetupView(object(), 123),
            UnifiedSetupView(object(), 123, mode="category", category="ai"),
            UnifiedSetupView(object(), 123, mode="category", category="image"),
            UnifiedSetupView(object(), 123, mode="category", category="voice"),
            UnifiedSetupView(object(), 123, mode="identity", category="identity"),
        ]
        for view in views:
            content = view.children[0].children[0].content
            self.assertFalse(any(ord(char) > 0xFFFF for char in content))


class BotInvitePermissionTests(unittest.TestCase):
    def test_bot_invite_uses_feature_permissions_without_administrator(self):
        from pathlib import Path
        from bot.commands import AboutLayoutView

        permissions = AboutLayoutView.ADD_BOT_PERMISSIONS
        self.assertEqual(permissions, 310043077648)
        self.assertFalse(permissions & 8, "The bot invite must never request Administrator.")
        self.assertIn(f"&permissions={permissions}", AboutLayoutView.ADD_BOT_URL)

        website_index = Path("website/index.html").read_text()
        site_shell = Path("website/site-shell.js").read_text()
        self.assertIn(f"&amp;permissions={permissions}&amp;integration_type=0", website_index)
        self.assertIn(f"&permissions={permissions}&integration_type=0", site_shell)
        self.assertNotIn("&amp;permissions=8&amp;integration_type=0", website_index)
        self.assertNotIn("&permissions=8&integration_type=0", site_shell)

class SingleCardSetupRegressionTests(unittest.TestCase):
    def test_provider_model_and_confirmation_states(self):
        import discord
        from bot.commands import UnifiedSetupView

        provider = UnifiedSetupView(object(), 123, mode="provider", category="ai")
        self.assertEqual(len(provider.children), 2)
        self.assertIsInstance(provider.children[0], discord.ui.Container)
        self.assertEqual(
            [button.label for button in provider.children[1].children],
            ["← Back"],
        )
        self.assertEqual(
            provider.children[0].children[1].children[0].placeholder,
            "Choose your AI provider",
        )

        model = UnifiedSetupView(
            object(), 123, mode="model", category="ai", provider="openai"
        )
        self.assertEqual(len(model.children), 2)
        self.assertEqual(
            model.children[0].children[1].children[0].placeholder,
            "Choose a model",
        )
        self.assertEqual(
            [button.label for button in model.children[1].children],
            ["← Back", "Get OpenAI API Key"],
        )

        voice = UnifiedSetupView(
            object(), 123, mode="model", category="voice", provider="deepgram"
        )
        self.assertEqual(
            voice.children[0].children[1].children[0].label,
            "Enter API Key",
        )

        done = UnifiedSetupView(
            object(), 123, mode="done", category="ai",
            provider="openai", selected_model="gpt-4o-mini",
        )
        confirmation = done.children[0].children[0].content
        self.assertIn("OpenAI Connected", confirmation)
        self.assertIn("gpt-4o-mini", confirmation)
        self.assertIn("saved encrypted at rest", confirmation)

    def test_openrouter_oauth_controls_stay_inside_single_card(self):
        from bot.commands import UnifiedSetupView

        view = UnifiedSetupView(
            object(), 123, mode="model", category="ai", provider="openrouter"
        )
        labels = [item.label for item in view.children[1].children]
        self.assertEqual(
            labels,
            [
                "← Back", "Get OpenRouter API Key",
                "Connect OAuth", "Disconnect OAuth",
            ],
        )

