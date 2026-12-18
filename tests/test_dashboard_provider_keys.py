"""Dashboard AI must use only the signed-in user's saved provider keys."""

import unittest
from unittest.mock import AsyncMock, patch

from aiohttp import web

from bot import provider_api
from core import dashboard_runtime


class DashboardProviderKeyPoolTests(unittest.IsolatedAsyncioTestCase):
    async def test_playground_completion_rotates_to_backup_personal_key(self):
        entries = [
            {"id": "first", "key": "personal-key-1"},
            {"id": "second", "key": "personal-key-2"},
        ]
        attempts = []

        async def complete(_client, _provider, _model, key, _system, _message, billing_mode="free"):
            attempts.append(key)
            if key == "personal-key-1":
                raise dashboard_runtime.DashboardProviderError("Rate limited.", status=429)
            return "answer from backup", {"inputTokens": 2, "outputTokens": 3}

        with (
            patch("bot.provider_api.credentials.list_keys", new=AsyncMock(return_value=entries)),
            patch("bot.provider_api.db.fetchall", new=AsyncMock(return_value=[])),
            patch("bot.provider_api.db.fetchone", new=AsyncMock(return_value=None)),
            patch("bot.provider_api.db.execute", new=AsyncMock()),
            patch("bot.provider_api.dashboard_runtime.complete_personal", new=AsyncMock(side_effect=complete)),
        ):
            answer, usage, used_provider, used_model = await provider_api._complete_with_personal_keys(
                object(), 123, "openai", "gpt-4o-mini", "", "hello", billing_mode="paid"
            )

        self.assertEqual(attempts, ["personal-key-1", "personal-key-2"])
        self.assertEqual(answer, "answer from backup")
        self.assertEqual(usage, {"inputTokens": 2, "outputTokens": 3})
        self.assertEqual((used_provider, used_model), ("openai", "gpt-4o-mini"))

    async def test_disabling_backup_keys_stops_after_primary_credential(self):
        entries = [
            {"id": "primary", "key": "personal-primary"},
            {"id": "backup", "key": "personal-backup"},
        ]
        attempts = []

        async def complete(_client, _provider, _model, key, _system, _message, billing_mode="free"):
            attempts.append(key)
            raise dashboard_runtime.DashboardProviderError("Rate limited.", status=429)

        with (
            patch("bot.provider_api.credentials.list_keys", new=AsyncMock(return_value=entries)),
            patch("bot.provider_api.db.fetchall", new=AsyncMock(return_value=[])),
            patch("bot.provider_api.db.fetchone", new=AsyncMock(side_effect=[
                None, {"value": "false"}, None,
            ])),
            patch("bot.provider_api.db.execute", new=AsyncMock()),
            patch("bot.provider_api.dashboard_runtime.complete_personal", new=AsyncMock(side_effect=complete)),
        ):
            with self.assertRaises(dashboard_runtime.DashboardProviderError):
                await provider_api._complete_with_personal_keys(
                    object(), 123, "openai", "gpt-4o-mini", "", "hello", billing_mode="paid"
                )

        self.assertEqual(attempts, ["personal-primary"])

    async def test_provider_attempt_history_is_redacted_and_bounded(self):
        stored = {"value": "[]"}
        async def fetchone(_query, args):
            return stored if args[0] == "dashboard_provider_attempt_history:321" else None
        async def execute(_query, args):
            stored["value"] = args[1]
            return 1

        event = {
            "timestamp": 123,
            "requestedProvider": "openai",
            "requestedModel": "gpt-4o-mini",
            "usedProvider": "openai",
            "usedModel": "gpt-4o-mini",
            "outcome": "success",
            "prompt": "must never be persisted",
            "apiKey": "must-never-be-persisted",
            "attempts": [{
                "provider": "openai", "model": "gpt-4o-mini",
                "credentialId": "cred-123", "status": None,
                "latencyMs": 45, "outcome": "success",
                "apiKey": "must-never-be-persisted",
            }],
        }
        with (
            patch("bot.provider_api.db.fetchone", new=AsyncMock(side_effect=fetchone)),
            patch("bot.provider_api.db.execute", new=AsyncMock(side_effect=execute)),
        ):
            await provider_api._record_provider_attempt_history(321, event)
            row = await fetchone("", ("dashboard_provider_attempt_history:321",))
        serialized = row["value"]
        self.assertNotIn("must-never-be-persisted", serialized)
        self.assertNotIn("prompt", serialized)
        self.assertIn("cred-123", serialized)
        self.assertIn('"latencyMs":45', serialized)

    async def test_provider_usage_aggregates_reported_tokens_and_credential_attempts(self):
        stored = {"value": "{}"}
        async def fetchone(_query, args):
            return stored if args[0] == "dashboard_ai_usage_analytics:654" else None
        async def execute(_query, args):
            stored["value"] = args[1]
            return 1

        with (
            patch("bot.provider_api.db.fetchone", new=AsyncMock(side_effect=fetchone)),
            patch("bot.provider_api.db.execute", new=AsyncMock(side_effect=execute)),
        ):
            await provider_api._record_provider_usage(
                654, "groq", "requested-model", "gemini", "gemini-flash",
                [
                    {"provider": "groq", "credentialId": "primary", "outcome": "failed"},
                    {"provider": "gemini", "credentialId": "backup", "outcome": "success"},
                ],
                {"inputTokens": 12, "outputTokens": 8},
                "success",
            )

        data = __import__("json").loads(stored["value"])
        day = next(iter(data["days"].values()))
        self.assertEqual(day["requests"], 1)
        self.assertEqual(day["successes"], 1)
        self.assertEqual(day["inputTokens"], 12)
        self.assertEqual(day["outputTokens"], 8)
        self.assertEqual(day["reportedUsageRequests"], 1)
        self.assertEqual(day["credentials"]["groq|primary"]["failures"], 1)
        self.assertEqual(day["credentials"]["gemini|backup"]["successes"], 1)
        self.assertEqual(day["credentials"]["gemini|backup"]["inputTokens"], 12)

    async def test_provider_usage_does_not_invent_missing_or_invalid_tokens(self):
        stored = {"value": "{}"}
        async def fetchone(_query, _args):
            return stored
        async def execute(_query, args):
            stored["value"] = args[1]
            return 1

        with (
            patch("bot.provider_api.db.fetchone", new=AsyncMock(side_effect=fetchone)),
            patch("bot.provider_api.db.execute", new=AsyncMock(side_effect=execute)),
        ):
            await provider_api._record_provider_usage(
                654, "openai", "model", "openai", "model",
                [{"provider": "openai", "credentialId": "key-1", "outcome": "success"}],
                {"inputTokens": True, "outputTokens": -4},
                "success",
            )

        day = next(iter(__import__("json").loads(stored["value"])["days"].values()))
        self.assertEqual(day["requests"], 1)
        self.assertEqual(day["reportedUsageRequests"], 0)
        self.assertEqual(day["inputTokens"], 0)
        self.assertEqual(day["outputTokens"], 0)

    async def test_usage_analytics_isolated_to_signed_in_user(self):
        request = type("Request", (), {})()
        with (
            patch("bot.provider_api.current_session", new=AsyncMock(return_value={"discord_user_id": "987"})),
            patch("bot.provider_api.db.fetchone", new=AsyncMock(return_value=None)) as fetch,
        ):
            response = await provider_api.get_provider_usage_analytics(request)
        self.assertEqual(fetch.await_args.args[1], ("dashboard_ai_usage_analytics:987",))
        self.assertEqual(response.status, 200)
        payload = __import__("json").loads(response.text)
        self.assertEqual(payload["scope"], "signed_in_user_dashboard_ai_only")
        self.assertIsNone(payload["costEstimate"])
        self.assertEqual(payload["periods"]["currentMonth"]["requests"], 0)

    async def test_backup_key_preference_defaults_to_enabled(self):
        with patch("bot.provider_api.db.fetchone", new=AsyncMock(return_value=None)):
            self.assertTrue(await provider_api.get_backup_keys_enabled(123))

    async def test_saving_backup_key_preference_persists_only_boolean(self):
        with patch("bot.provider_api.db.execute", new=AsyncMock()) as execute:
            result = await provider_api.set_backup_keys_enabled(789, False)
        self.assertFalse(result)
        self.assertEqual(execute.await_args.args[1], (
            "ai_backup_keys_enabled:789", "false",
        ))

    async def test_enabling_backup_key_preference_persists_true(self):
        with patch("bot.provider_api.db.execute", new=AsyncMock()) as execute:
            result = await provider_api.set_backup_keys_enabled(789, True)
        self.assertTrue(result)
        self.assertEqual(execute.await_args.args[1], (
            "ai_backup_keys_enabled:789", "true",
        ))

    async def test_backup_key_preference_is_scoped_to_user(self):
        with patch("bot.provider_api.db.fetchone", new=AsyncMock(return_value={"value": "false"})) as fetch:
            self.assertFalse(await provider_api.get_backup_keys_enabled(456))
        self.assertEqual(fetch.await_args.args[1], ("ai_backup_keys_enabled:456",))

    async def test_dashboard_never_falls_back_to_global_key(self):
        with (
            patch("bot.provider_api.credentials.list_keys", new=AsyncMock(return_value=[])),
            patch("bot.provider_api.db.fetchall", new=AsyncMock(return_value=[])),
            patch("bot.provider_api.db.fetchone", new=AsyncMock(return_value=None)),
            patch("bot.provider_api.db.execute", new=AsyncMock()),
        ):
            with self.assertRaises(web.HTTPBadRequest):
                await provider_api._complete_with_personal_keys(
                    object(), 123, "openai", "gpt-4o-mini", "", "hello", billing_mode="paid"
                )

    async def test_non_retryable_failure_does_not_try_another_key(self):
        entries = [
            {"id": "first", "key": "personal-key-1"},
            {"id": "second", "key": "personal-key-2"},
        ]
        attempts = []

        async def complete(_client, _provider, _model, key, _system, _message, billing_mode="free"):
            attempts.append(key)
            raise dashboard_runtime.DashboardProviderError("Invalid request.", status=400)

        with (
            patch("bot.provider_api.credentials.list_keys", new=AsyncMock(return_value=entries)),
            patch("bot.provider_api.db.fetchall", new=AsyncMock(return_value=[])),
            patch("bot.provider_api.db.fetchone", new=AsyncMock(return_value=None)),
            patch("bot.provider_api.db.execute", new=AsyncMock()),
            patch("bot.provider_api.dashboard_runtime.complete_personal", new=AsyncMock(side_effect=complete)),
        ):
            with self.assertRaises(dashboard_runtime.DashboardProviderError):
                await provider_api._complete_with_personal_keys(
                    object(), 123, "openai", "gpt-4o-mini", "", "hello", billing_mode="paid"
                )

        self.assertEqual(attempts, ["personal-key-1"])

    async def test_free_dashboard_fails_over_only_to_configured_free_provider(self):
        entries_by_provider = {
            "groq": [{"id": "groq-key", "key": "groq-personal-key"}],
            "gemini": [{"id": "gemini-key", "key": "gemini-personal-key"}],
        }
        calls = []

        async def list_keys(_user_id, provider):
            return entries_by_provider.get(provider, [])

        async def complete(_client, provider, model, key, _system, _message, billing_mode="free"):
            calls.append((provider, model, key, billing_mode))
            if provider == "groq":
                raise dashboard_runtime.DashboardProviderError("Quota reached.", status=429)
            return "fallback answer", {"inputTokens": 4, "outputTokens": 5}

        with (
            patch("bot.provider_api.credentials.list_keys", new=AsyncMock(side_effect=list_keys)),
            patch("bot.provider_api.db.fetchall", new=AsyncMock(return_value=[{"provider": "gemini"}])),
            patch("bot.provider_api.db.fetchone", new=AsyncMock(return_value=None)),
            patch("bot.provider_api.db.execute", new=AsyncMock()),
            patch("bot.provider_api.dashboard_runtime.complete_personal", new=AsyncMock(side_effect=complete)),
        ):
            answer, usage, provider, model = await provider_api._complete_with_personal_keys(
                object(), 123, "groq", "openai/gpt-oss-120b", "", "hello", billing_mode="free"
            )

        self.assertEqual(answer, "fallback answer")
        self.assertEqual(provider, "gemini")
        self.assertEqual(model, "gemini-3.5-flash-lite")
        self.assertEqual(calls, [
            ("groq", "openai/gpt-oss-120b", "groq-personal-key", "free"),
            ("gemini", "gemini-3.5-flash-lite", "gemini-personal-key", "free"),
        ])


if __name__ == "__main__":
    unittest.main()
