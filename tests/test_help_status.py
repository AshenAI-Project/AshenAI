"""Help/status formatting and defer-first behavior."""

import asyncio
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from core import config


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
    def test_help_uses_clean_embed_fields(self):
        from bot.commands import AshenCog

        send = AsyncMock()
        interaction = SimpleNamespace(response=SimpleNamespace(send_message=send))
        cog = object.__new__(AshenCog)
        cog.bot = object()

        asyncio.run(AshenCog.help_cmd.callback(cog, interaction))

        embed = send.await_args.kwargs["embed"]
        self.assertEqual(
            [field.name.split(">", 1)[-1].strip() if field.name.startswith("<") else field.name for field in embed.fields],
            [
                "AI & Conversation",
                "Media & Creative",
                "Settings & Profiles",
                "Games & Challenges",
                "Ash Actions",
                "Server & Moderation",
                "Memory & Privacy",
                "Status & Insights",
                "Support & Feedback",
            ],
        )
        self.assertEqual(embed.title, "AshenAI | Command Center")
        self.assertEqual(embed.color.value, 0xE8590C)
        self.assertEqual(embed.thumbnail.url, "https://ashenai-website.pages.dev/brand/ashenai-icon-on-dark-512.png")
        self.assertEqual(embed.image.url, "https://ashenai-website.pages.dev/brand/ashenai-social-preview-1200x630.png")
        categories = {
            (field.name.split(">", 1)[-1].strip() if field.name.startswith("<") else field.name): field.value
            for field in embed.fields
        }
        self.assertIn("/chat", categories["AI & Conversation"])
        self.assertIn("/imagine", categories["Media & Creative"])
        self.assertIn("/speak", categories["Media & Creative"])
        self.assertIn("/profile create", categories["Settings & Profiles"])
        self.assertIn("ash mine", categories["Games & Challenges"])
        self.assertIn("ash help", categories["Ash Actions"])
        self.assertIn("/keyguard", categories["Server & Moderation"])
        self.assertIn("/privacy", categories["Memory & Privacy"])
        self.assertIn("/feedback", categories["Support & Feedback"])
        view = send.await_args.kwargs["view"]
        self.assertEqual(
            [item.label for item in view.children],
            ["Website", "Commands", "Support"],
        )
        self.assertTrue(all(item.url.startswith("https://") for item in view.children))

    def test_help_mentions_starter_and_mode(self):
        from bot.commands import AshenCog

        send = AsyncMock()
        interaction = SimpleNamespace(response=SimpleNamespace(send_message=send))
        cog = object.__new__(AshenCog)
        cog.bot = object()

        asyncio.run(AshenCog.help_cmd.callback(cog, interaction))

        embed = send.await_args.kwargs["embed"]
        settings = next(f for f in embed.fields if f.name.endswith("Settings & Profiles"))
        self.assertIn("/starter", settings.value)
        self.assertIn("/mode", settings.value)

    def test_status_defers_and_shows_failure_hint(self):
        from bot.commands import AshenCog

        defer = AsyncMock()
        send = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            client=SimpleNamespace(
                started_at=time.time() - 3661,
                busy=set(),
                http_session=object(),
            ),
            response=SimpleNamespace(defer=defer, send_message=AsyncMock()),
            followup=SimpleNamespace(send=send),
        )
        cog = object.__new__(AshenCog)
        today = {"n": 15, "f": 12}
        top = {"error_status": 503, "provider": "gemini", "n": 8}
        mine = {"provider": "openrouter", "model": "openai/gpt-4o"}
        with (
            patch.object(config, "BIFROST_URL", ""),
            patch(
                "bot.commands.db.fetchone",
                AsyncMock(side_effect=[today, top, mine]),
            ),
        ):
            asyncio.run(AshenCog.status_cmd.callback(cog, interaction))

        defer.assert_awaited_once()
        message = send.await_args.args[0]
        self.assertIn("Uptime:", message)
        self.assertIn("Requests today:** 15 (12 failed)", message)
        self.assertIn("503", message)
        self.assertIn("openrouter/free", message)
        self.assertIn("Hint:", message)


class AboutFeaturePageTests(unittest.TestCase):
    def test_about_has_overview_credits_and_two_links(self):
        from bot.commands import AboutView
        stats = {"Servers": "3", "Users": "20", "User installs": "5", "Shards": "1", "Uptime": "1h", "Ping": "42 ms"}
        view = AboutView(stats, "Live bot overview")
        self.assertEqual([item.label for item in view.children], ["Overview", "Credits", "Add Bot", "Website"])
        custom_ids = {item.custom_id for item in view.children if getattr(item, "custom_id", None)}
        self.assertEqual(custom_ids, {"about:overview", "about:credits"})

    def test_about_stats_are_first_on_both_pages(self):
        from bot.commands import AboutView
        stats = {"Servers": "3", "Users": "20", "User installs": "5", "Shards": "1", "Uptime": "1h", "Ping": "42 ms"}
        view = AboutView(stats, "Live bot overview")
        for page in ("overview", "credits"):
            embed = view.build_embed(page)
            self.assertEqual(embed.color.value, 0x2B2D31)
            self.assertEqual([field.name for field in embed.fields[:6]], ["Servers", "Users", "User installs", "Shards", "Uptime", "Ping"])

    def test_credits_show_development_and_maintainers(self):
        from bot.commands import AboutView
        embed = AboutView({}, "Live bot overview").build_embed("credits")
        fields = {field.name: field.value for field in embed.fields}
        self.assertIn("Mr xYkel", fields["Development"])
        self.assertIn("Maintainers", fields["Development"])
        self.assertNotIn("Categories", [item.label for item in AboutView({}, "").children])

