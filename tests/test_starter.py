"""Tests for the ported (disabled-by-default) starter allowance and routing.

Source: AshenAI v2 Public Launch Plan. No public free-tier backend is enabled.
"""

import asyncio
import unittest
from unittest.mock import patch

from core import config, routing, starter


class BreakerTests(unittest.TestCase):
    def test_opens_after_threshold_failures_and_recovers_after_cooldown(self):
        b = starter.Breaker(threshold=2, window=60, cooldown=300)
        self.assertFalse(b.is_open(now=0))
        b.failure(now=10)
        self.assertFalse(b.is_open(now=20))
        b.failure(now=30)
        self.assertTrue(b.is_open(now=40))
        self.assertTrue(b.is_open(now=100))
        self.assertFalse(b.is_open(now=400))  # cooldown elapsed: trial allowed

    def test_success_resets_failures(self):
        b = starter.Breaker(threshold=2)
        b.failure(now=1)
        b.failure(now=2)
        b.success()
        self.assertFalse(b.is_open(now=3))


class RoutingTests(unittest.TestCase):
    COMPAT = {"openai": "https://api.openai.com/v1"}

    def test_starter_route(self):
        url, model, headers = routing.target(
            "starter",
            "model-x",
            "op-key",
            compat=self.COMPAT,
            starter_url="https://starter.internal",
        )
        self.assertEqual(url, "https://starter.internal/v1/chat/completions")
        self.assertEqual(headers["Authorization"], "Bearer op-key")
        self.assertNotIn("x-bf-direct-key", headers)

    def test_direct_route_and_errors(self):
        url, model, _ = routing.target(
            "openai",
            "gpt-4o",
            "sk-user",
            compat=self.COMPAT,
            starter_url="",
        )
        self.assertEqual(url, "https://api.openai.com/v1/chat/completions")
        with self.assertRaises(routing.RouteError):
            routing.target(
                "starter", "m", "k", compat=self.COMPAT, starter_url=""
            )
        with self.assertRaises(routing.RouteError):
            routing.target(
                "unknown", "m", "k", compat=self.COMPAT, starter_url=""
            )

    def test_clean_via(self):
        self.assertEqual(routing.clean_via("OpenAI%20%3Cscript%3E"), "OpenAI script")
        self.assertEqual(routing.clean_via("x" * 100, limit=10), "x" * 10)


class StarterGateTests(unittest.TestCase):
    def test_disabled_unless_opted_in_and_configured(self):
        self.assertFalse(config.STARTER_ENABLED)
        with (
            patch.object(config, "STARTER_ENABLED", True),
            patch.object(config, "STARTER_URL", ""),
            patch.object(config, "STARTER_KEY", "key"),
        ):
            self.assertFalse(starter.enabled())
        with (
            patch.object(config, "STARTER_ENABLED", True),
            patch.object(config, "STARTER_URL", "https://starter.internal"),
            patch.object(config, "STARTER_KEY", "key"),
        ):
            self.assertTrue(starter.enabled())

    def test_check_requires_consent_and_respects_user_cap(self):
        async def fake_fetchone(sql, params=()):
            if "starter_consent" in sql:
                return {"starter_consent": 0}
            return {"n": 0}

        with patch.object(starter.db, "fetchone", fake_fetchone):
            code, _ = asyncio.run(starter.check(123, now=1000))
        self.assertEqual(code, "consent")

        async def capped_fetchone(sql, params=()):
            if "starter_consent" in sql:
                return {"starter_consent": 1}
            return {"n": config.STARTER_PER_USER_DAILY}

        with patch.object(starter.db, "fetchone", capped_fetchone):
            code, _ = asyncio.run(starter.check(123, now=1000))
        self.assertEqual(code, "user_limit")

    def test_owner_stats_counts_requests_failures_and_hits(self):
        async def fake_fetchone(sql, params=()):
            if "JOIN user_keys" in sql:
                return {"c": 4}
            if "FROM events" in sql:
                return {"c": 2 if params[0] == starter.EVENT_USER_LIMIT else 1}
            if "COUNT(DISTINCT user_id)" in sql:
                return {"c": 5}
            if "status='success'" in sql:
                return {"n": 8}
            return {"n": 10}

        with patch.object(starter.db, "fetchone", fake_fetchone):
            s = asyncio.run(starter.owner_stats(now=1000))
        self.assertEqual(s["requests"], 10)
        self.assertEqual(s["failures"], 2)
        self.assertEqual(s["people"], 5)
        self.assertEqual(s["user_hits"], 2)
        self.assertEqual(s["global_hits"], 1)
        self.assertEqual(s["converted"], 4)
        self.assertFalse(s["enabled"])

class StarterViewTests(unittest.TestCase):
    def test_disabled_backend_disables_starter_consent(self):
        from bot.commands import StarterView

        with patch("bot.commands.starter.enabled", return_value=False):
            view = StarterView(object())

        consent = next(item for item in view.children if item.custom_id == "starter:consent")
        self.assertTrue(consent.disabled)
        self.assertEqual(consent.label, "Starter currently off")

    def test_consent_callback_rechecks_backend_before_saving(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from bot.commands import StarterView

        send = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=123),
            response=SimpleNamespace(send_message=send),
        )
        with patch("bot.commands.starter.enabled", return_value=True):
            view = StarterView(object())
        consent = next(item for item in view.children if item.custom_id == "starter:consent")
        self.assertFalse(consent.disabled)

        # Simulate the backend being disabled after the user opened the view.
        with (
            patch("bot.commands.starter.enabled", return_value=False),
            patch("bot.commands.starter.set_consent", new_callable=AsyncMock) as save_consent,
        ):
            asyncio.run(consent.callback(interaction))

        save_consent.assert_not_awaited()
        self.assertTrue(send.await_args.kwargs["ephemeral"])
        self.assertIn("currently off", send.await_args.args[0])

    def test_own_key_button_opens_general_provider_setup(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from bot.commands import StarterView, UnifiedSetupView

        send = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=123),
            response=SimpleNamespace(send_message=send),
        )
        view = StarterView(object())
        own_key = next(item for item in view.children if item.custom_id == "starter:byok")

        asyncio.run(own_key.callback(interaction))

        sent_view = send.await_args.kwargs["view"]
        self.assertIsInstance(sent_view, UnifiedSetupView)
        self.assertEqual(sent_view.owner_id, 123)
        self.assertTrue(send.await_args.kwargs["ephemeral"])

