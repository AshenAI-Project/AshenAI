"""Regression tests for the animated private /insights dashboard."""

import asyncio
import io
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from PIL import Image

from core.insights_gif import render_insights_gif


class InsightsGifRendererTests(unittest.TestCase):
    def test_renderer_returns_sixteen_frame_720_by_340_gif_in_memory(self):
        series = [
            (f"2026-12-{day:02d}", day % 4, 0)
            for day in range(5, 19)
        ]
        result = render_insights_gif(series, 1234, 87, 6)

        self.assertIsInstance(result, io.BytesIO)
        self.assertEqual(result.tell(), 0)
        image = Image.open(result)
        self.assertEqual(image.format, "GIF")
        self.assertEqual(image.size, (720, 340))
        self.assertEqual(image.n_frames, 16)

        durations = []
        for frame_index in range(image.n_frames):
            image.seek(frame_index)
            durations.append(image.info.get("duration"))
        self.assertEqual(durations[-1], 4000)
        # GIF stores frame delays in 10ms units; 55ms is quantized by Pillow.
        self.assertIn(durations[0], (50, 60))
        self.assertEqual(image.info.get("loop"), 0)

    def test_renderer_handles_all_zero_days_and_rejects_no_data_shape(self):
        series = [(f"2026-12-{day:02d}", 0, 0) for day in range(1, 15)]
        result = render_insights_gif(series, 0, 0, 0)
        self.assertTrue(result.getvalue().startswith((b"GIF87a", b"GIF89a")))
        image = Image.open(result)
        self.assertEqual(image.n_frames, 16)


class InsightsCommandGifTests(unittest.TestCase):
    def test_insights_sends_ephemeral_components_v2_with_attached_gif_and_failure_tip(self):
        import discord
        from bot.commands import AshenCog

        summary = {
            "requests": 10,
            "ok": 7,
            "failed": 3,
            "success_rate": 70,
            "tokens": 12345,
            "busiest_hour": 19,
            "top_model": "openrouter/free",
            "streak": 4,
            "models": [
                {"provider": "openrouter", "model": "openrouter/openrouter/free", "n": 10, "ok": 7, "failed": 3},
                {"provider": "google", "model": "gemini/flash", "n": 1, "ok": 1, "failed": 0},
            ],
        }
        series = [(f"2026-12-{day:02d}", day, 0) for day in range(1, 15)]
        defer = AsyncMock()
        send = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=defer),
            followup=SimpleNamespace(send=send),
        )
        cog = object.__new__(AshenCog)

        with (
            patch("bot.commands.insights.user_summary", AsyncMock(return_value=summary)),
            patch("bot.commands.insights.daily_counts", AsyncMock(return_value=series)),
        ):
            asyncio.run(AshenCog.insights_cmd.callback(cog, interaction))

        defer.assert_awaited_once_with(ephemeral=True, thinking=True)
        kwargs = send.await_args.kwargs
        self.assertTrue(kwargs["ephemeral"])
        self.assertEqual(kwargs["file"].filename, "insights.gif")
        view = kwargs["view"]
        self.assertIsInstance(view, discord.ui.LayoutView)
        self.assertEqual(len(view.children), 1)
        container = view.children[0]
        self.assertIsInstance(container, discord.ui.Container)
        self.assertIsInstance(container.children[0], discord.ui.MediaGallery)
        self.assertIsInstance(container.children[1], discord.ui.TextDisplay)
        text = container.children[1].content
        self.assertIn("**Most used:** `openrouter/free`\n**Busiest hour:**", text)
        self.assertIn("**Reported tokens:** `12,345`", text)
        self.assertIn("**Top Models**", text)
        self.assertIn("**openrouter/free** — 10 requests", text)
        self.assertNotIn("OpenRouter / openrouter/free", text)
        self.assertIn("**google / gemini/flash** — 1 request", text)
        self.assertNotIn("1 requests", text)
        self.assertIn("More than 1 in 5 requests failed.", text)


class UsageComponentsV2Tests(unittest.TestCase):
    def _interaction(self):
        defer = AsyncMock()
        send = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=defer),
            followup=SimpleNamespace(send=send),
        )
        return interaction, defer, send

    def test_usage_uses_private_components_v2_card_and_cleans_model_ids(self):
        import discord
        from bot.commands import AshenCog

        interaction, defer, send = self._interaction()
        rows = [
            {"provider": "openrouter", "model": "openrouter/openrouter/free",
             "n": 1, "i": 100, "o": 25},
        ]
        rated = [
            {"provider": "openrouter", "model": "openrouter/openrouter/free",
             "avg": 1.0, "n": 1},
        ]
        cog = object.__new__(AshenCog)

        with (
            patch("bot.commands.limits.today", AsyncMock(return_value=(1, 125))),
            patch("bot.commands.db.fetchall", AsyncMock(side_effect=[rows, rated])),
            patch("bot.commands.starter.enabled", return_value=False),
            patch("bot.commands._provider_emoji", return_value="<:openrouter:123>"),
        ):
            asyncio.run(AshenCog.usage_cmd.callback(cog, interaction))

        defer.assert_awaited_once_with(ephemeral=True, thinking=True)
        kwargs = send.await_args.kwargs
        self.assertTrue(kwargs["ephemeral"])
        view = kwargs["view"]
        self.assertIsInstance(view, discord.ui.LayoutView)
        self.assertIsInstance(view.children[0], discord.ui.Container)
        text = view.children[0].children[0].content
        self.assertIn("### 📊 Your AI Usage", text)
        self.assertIn("**Today:** 1/", text)
        self.assertIn("<:openrouter:123> openrouter/free — 1 request", text)
        self.assertNotIn("openrouter/openrouter/free", text)
        self.assertIn("**Your Ratings (Private)**", text)
        self.assertIn("*Tokens appear only when reported by your provider.*", text)

    def test_topmodels_uses_components_v2_and_real_success_percentage(self):
        import discord
        from bot.commands import AshenCog

        interaction, defer, send = self._interaction()
        rows = [
            {"provider": "openrouter", "model": "openrouter/openrouter/free",
             "n": 2, "s": 1, "t": 900},
        ]
        cog = object.__new__(AshenCog)

        with (
            patch("bot.commands.db.fetchall", AsyncMock(return_value=rows)),
            patch("bot.commands._provider_emoji", return_value="<:openrouter:123>"),
        ):
            asyncio.run(AshenCog.topmodels_cmd.callback(cog, interaction))

        defer.assert_awaited_once_with(ephemeral=True, thinking=True)
        kwargs = send.await_args.kwargs
        self.assertTrue(kwargs["ephemeral"])
        view = kwargs["view"]
        self.assertIsInstance(view, discord.ui.LayoutView)
        self.assertIsInstance(view.children[0], discord.ui.Container)
        text = view.children[0].children[0].content
        self.assertIn("### 🏆 Top 1 Models", text)
        self.assertIn("<:openrouter:123> openrouter/free — 2 requests • 50% • 900 tokens", text)
        self.assertNotIn("openrouter/openrouter/free", text)
