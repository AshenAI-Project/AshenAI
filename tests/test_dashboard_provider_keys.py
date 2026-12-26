"""Dashboard AI must use only the signed-in user's saved provider keys."""

import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiohttp import web

from bot import provider_api
from core import dashboard_runtime



class DashboardUsageSerializationTests(unittest.IsolatedAsyncioTestCase):
    async def test_same_user_dashboard_requests_are_serialized_through_usage_write(self):
        active = 0
        peak = 0

        async def fake_complete(*args, **kwargs):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            try:
                await asyncio.sleep(0.01)
                return ("answer", {"inputTokens": 1, "outputTokens": 1}, "openai", "model")
            finally:
                active -= 1

        with patch.object(provider_api, "_complete_with_personal_keys_locked", new=AsyncMock(side_effect=fake_complete)):
            results = await asyncio.gather(*(
                provider_api._complete_with_personal_keys(
                    object(), 123, "openai", "model", "", "hello", billing_mode="paid"
                )
                for _ in range(4)
            ))
        self.assertEqual(len(results), 4)
        self.assertEqual(peak, 1)

    async def test_different_dashboard_users_can_run_concurrently(self):
        active = 0
        peak = 0

        async def fake_complete(*args, **kwargs):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            try:
                await asyncio.sleep(0.01)
                return ("answer", {"inputTokens": 1, "outputTokens": 1}, "openai", "model")
            finally:
                active -= 1

        with patch.object(provider_api, "_complete_with_personal_keys_locked", new=AsyncMock(side_effect=fake_complete)):
            results = await asyncio.gather(*(
                provider_api._complete_with_personal_keys(
                    object(), user_id, "openai", "model", "", "hello", billing_mode="paid"
                )
                for user_id in (123, 124)
            ))
        self.assertEqual(len(results), 2)
        self.assertEqual(peak, 2)


class DashboardProviderKeyPoolTests(unittest.IsolatedAsyncioTestCase):
    async def test_quota_failure_tries_another_consented_model_on_same_provider(self):
        async def complete(_client, _provider, model, _key, _system, _message, billing_mode="free", **kwargs):
            if model == "primary-model":
                raise dashboard_runtime.DashboardProviderError("Quota exhausted.", status=402)
            return "answer from alternate model", {"inputTokens": 4, "outputTokens": 2}

        with (
            patch("bot.provider_api.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)),
            patch("bot.provider_api.models.catalog", return_value=["primary-model", "alternate-model"]),
            patch("bot.provider_api.credentials.list_keys", new=AsyncMock(return_value=[{"id": "primary", "key": "personal-key"}])),
            patch("bot.provider_api.db.fetchall", new=AsyncMock(return_value=[{"provider": "openai"}])),
            patch("bot.provider_api.db.fetchone", new=AsyncMock(return_value=None)),
            patch("bot.provider_api.db.execute", new=AsyncMock()),
            patch("bot.provider_api.get_backup_keys_enabled", new=AsyncMock(return_value=True)),
            patch("bot.provider_api._enforce_usage_limits", new=AsyncMock()),
            patch("bot.provider_api._record_provider_attempt_history", new=AsyncMock()),
            patch("bot.provider_api._record_provider_usage", new=AsyncMock()),
            patch("bot.provider_api.dashboard_runtime.complete_personal", new=AsyncMock(side_effect=complete)),
        ):
            answer, usage, used_provider, used_model = await provider_api._complete_with_personal_keys(
                object(), 123, "openai", "primary-model", "", "hello", billing_mode="paid"
            )
        self.assertEqual(answer, "answer from alternate model")
        self.assertEqual(usage, {"inputTokens": 4, "outputTokens": 2, "estimated": False})
        self.assertEqual((used_provider, used_model), ("openai", "alternate-model"))

    async def test_playground_completion_rotates_to_backup_personal_key(self):
        entries = [
            {"id": "first", "key": "personal-key-1"},
            {"id": "second", "key": "personal-key-2"},
        ]
        attempts = []

        async def complete(_client, _provider, _model, key, _system, _message, billing_mode="free", **kwargs):
            attempts.append(key)
            if key == "personal-key-1":
                raise dashboard_runtime.DashboardProviderError("Rate limited.", status=429)
            return "answer from backup", {"inputTokens": 2, "outputTokens": 3}

        with (
            patch("bot.provider_api.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)),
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
        self.assertEqual(usage, {"inputTokens": 2, "outputTokens": 3, "estimated": False})
        self.assertEqual((used_provider, used_model), ("openai", "gpt-4o-mini"))

    async def test_disabling_backup_keys_stops_after_primary_credential(self):
        entries = [
            {"id": "primary", "key": "personal-primary"},
            {"id": "backup", "key": "personal-backup"},
        ]
        attempts = []

        async def complete(_client, _provider, _model, key, _system, _message, billing_mode="free", **kwargs):
            attempts.append(key)
            raise dashboard_runtime.DashboardProviderError("Rate limited.", status=429)

        with (
            patch("bot.provider_api.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)),
            patch("bot.provider_api.models.catalog", return_value=["gpt-4o-mini"]),
            patch("bot.provider_api.credentials.list_keys", new=AsyncMock(return_value=entries)),
            patch("bot.provider_api.db.fetchall", new=AsyncMock(return_value=[])),
            patch("bot.provider_api.db.fetchone", new=AsyncMock(side_effect=[
                None, None, None, {"value": "false"}, None,
            ])),
            patch("bot.provider_api.db.execute", new=AsyncMock()),
            patch("bot.provider_api.dashboard_runtime.complete_personal", new=AsyncMock(side_effect=complete)),
        ):
            with self.assertRaises(dashboard_runtime.DashboardProviderError):
                await provider_api._complete_with_personal_keys(
                    object(), 123, "openai", "gpt-4o-mini", "", "hello", billing_mode="paid"
                )

        self.assertEqual(attempts, ["personal-primary"])

    async def test_failed_dashboard_model_test_does_not_persist_paid_consent(self):
        request = SimpleNamespace(json=AsyncMock(return_value={
            "provider": "openai", "model": "gpt-4o", "apiKey": "valid-personal-key",
            "paidConsent": True,
        }))
        with (
            patch("bot.provider_api._write_session", new=AsyncMock(return_value={"discord_user_id": 123})),
            patch("bot.provider_api.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=False)),
            patch("bot.provider_api.aiohttp.ClientSession") as session_cls,
            patch("bot.provider_api.dashboard_runtime.test_personal_key", new=AsyncMock(
                side_effect=dashboard_runtime.DashboardProviderError("Invalid key.", status=401)
            )),
            patch("bot.provider_api.credentials.add_key", new=AsyncMock()) as add_key,
            patch("bot.provider_api.ai_policy.set_paid_model_consent", new=AsyncMock()) as set_consent,
        ):
            session_cls.return_value.__aenter__ = AsyncMock(return_value=object())
            session_cls.return_value.__aexit__ = AsyncMock(return_value=False)
            response = await provider_api.save_key(request)
        self.assertEqual(response.status, 400)
        add_key.assert_not_awaited()
        set_consent.assert_not_awaited()

    async def test_dashboard_model_consent_is_saved_after_test_and_encrypted_key(self):
        events = []
        async def test_key(*_args, **_kwargs):
            events.append("test")
            return {"protocol": "OpenAI-compatible", "latencyMs": 42}
        async def add_key(*_args, **_kwargs):
            events.append("key")
            return "credential-1"
        async def grant(*_args, **_kwargs):
            events.append("consent")
        request = SimpleNamespace(json=AsyncMock(return_value={
            "provider": "openai", "model": "gpt-4o", "apiKey": "valid-personal-key",
            "paidConsent": True,
        }))
        with (
            patch("bot.provider_api._write_session", new=AsyncMock(return_value={"discord_user_id": 123})),
            patch("bot.provider_api.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=False)),
            patch("bot.provider_api.aiohttp.ClientSession") as session_cls,
            patch("bot.provider_api.dashboard_runtime.test_personal_key", new=AsyncMock(side_effect=test_key)),
            patch("bot.provider_api.credentials.add_key", new=AsyncMock(side_effect=add_key)),
            patch("bot.provider_api.ai_policy.set_paid_model_consent", new=AsyncMock(side_effect=grant)),
            patch("bot.provider_api.db.fetchone", new=AsyncMock(return_value=None)),
            patch("bot.provider_api.db.execute", new=AsyncMock(return_value=1)),
        ):
            session_cls.return_value.__aenter__ = AsyncMock(return_value=object())
            session_cls.return_value.__aexit__ = AsyncMock(return_value=False)
            response = await provider_api.save_key(request)
        self.assertEqual(response.status, 200)
        self.assertEqual(events, ["test", "key", "consent"])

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
            "usage": {"inputTokens": 12, "outputTokens": 8, "estimated": True},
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
        self.assertIn('"estimated":true', serialized)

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


    async def test_estimated_dashboard_usage_counts_toward_limits_without_claiming_provider_report(self):
        stored = {"value": "{}"}

        async def fetchone(_query, args):
            return stored if args[0] == "dashboard_ai_usage_analytics:655" else None

        async def execute(_query, args):
            stored["value"] = args[1]
            return 1

        with (
            patch("bot.provider_api.db.fetchone", new=AsyncMock(side_effect=fetchone)),
            patch("bot.provider_api.db.execute", new=AsyncMock(side_effect=execute)),
        ):
            await provider_api._record_provider_usage(
                655, "openai", "model", "openai", "model",
                [{"provider": "openai", "credentialId": "key-1", "outcome": "success"}],
                {"inputTokens": 12, "outputTokens": 8, "estimated": True},
                "success",
            )

        day = next(iter(__import__("json").loads(stored["value"])["days"].values()))
        self.assertEqual(day["inputTokens"], 12)
        self.assertEqual(day["outputTokens"], 8)
        self.assertEqual(day["reportedUsageRequests"], 0)
        self.assertEqual(day["estimatedUsageRequests"], 1)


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

        async def complete(_client, _provider, _model, key, _system, _message, billing_mode="free", **kwargs):
            attempts.append(key)
            raise dashboard_runtime.DashboardProviderError("Invalid request.", status=400)

        with (
            patch("bot.provider_api.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)),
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
            "openrouter": [{"id": "openrouter-key", "key": "openrouter-personal-key"}],
        }
        calls = []

        async def list_keys(_user_id, provider):
            return entries_by_provider.get(provider, [])

        async def complete(_client, provider, model, key, _system, _message, billing_mode="free", **kwargs):
            calls.append((provider, model, key, billing_mode))
            if provider == "openrouter":
                return "fallback answer", {"inputTokens": 4, "outputTokens": 5}
            return "fallback answer", {"inputTokens": 4, "outputTokens": 5}

        with (
            patch("bot.provider_api.credentials.list_keys", new=AsyncMock(side_effect=list_keys)),
            patch("bot.provider_api.db.fetchall", new=AsyncMock(return_value=[{"provider": "openrouter"}])),
            patch("bot.provider_api.db.fetchone", new=AsyncMock(return_value=None)),
            patch("bot.provider_api.db.execute", new=AsyncMock()),
            patch("bot.provider_api.dashboard_runtime.complete_personal", new=AsyncMock(side_effect=complete)),
        ):
            answer, usage, provider, model = await provider_api._complete_with_personal_keys(
                object(), 123, "openrouter", "openrouter/free", "", "hello", billing_mode="free"
            )

        self.assertEqual(answer, "fallback answer")
        self.assertEqual(provider, "openrouter")
        self.assertEqual(model, "openrouter/free")
        self.assertEqual(calls, [
            ("openrouter", "openrouter/free", "openrouter-personal-key", "paid"),
        ])


    async def test_free_dashboard_skips_account_tier_dependent_provider_keys(self):
        entries_by_provider = {
            "groq": [{"id": "groq-key", "key": "groq-personal-key"}],
            "gemini": [{"id": "gemini-key", "key": "gemini-personal-key"}],
            "sambanova": [{"id": "sambanova-key", "key": "sambanova-personal-key"}],
        }

        async def list_keys(_user_id, provider):
            return entries_by_provider.get(provider, [])

        with (
            patch("bot.provider_api.credentials.list_keys", new=AsyncMock(side_effect=list_keys)),
            patch("bot.provider_api.db.fetchall", new=AsyncMock(return_value=[
                {"provider": "groq"}, {"provider": "gemini"}, {"provider": "sambanova"},
            ])),
            patch("bot.provider_api.db.fetchone", new=AsyncMock(return_value=None)),
            patch("bot.provider_api.db.execute", new=AsyncMock()),
            patch("bot.provider_api.dashboard_runtime.complete_personal", new=AsyncMock()) as complete,
        ):
            with self.assertRaises(web.HTTPBadRequest):
                await provider_api._complete_with_personal_keys(
                    object(), 123, "groq", "openai/gpt-oss-120b", "", "hello", billing_mode="free"
                )

        complete.assert_not_awaited()

    async def test_usage_limit_validation_rejects_boolean_and_negative_values(self):
        with self.assertRaises(web.HTTPBadRequest):
            provider_api._clean_usage_limits({
                "dailyRequests": True, "monthlyRequests": 0,
                "dailyTokens": 0, "monthlyTokens": 0, "stopAtLimit": True,
            })
        with self.assertRaises(web.HTTPBadRequest):
            provider_api._clean_usage_limits({
                "dailyRequests": -1, "monthlyRequests": 0,
                "dailyTokens": 0, "monthlyTokens": 0, "stopAtLimit": True,
            })

    async def test_usage_limit_validation_keeps_zero_as_disabled_and_fixed_warnings(self):
        result = provider_api._clean_usage_limits({
            "dailyRequests": 0, "monthlyRequests": 25,
            "dailyTokens": 1000, "monthlyTokens": 5000, "stopAtLimit": False,
        })
        self.assertEqual(result["dailyRequests"], 0)
        self.assertFalse(result["stopAtLimit"])
        self.assertEqual(result["warningThresholds"], [50, 75, 90, 100])

    async def test_usage_limit_snapshot_calculates_daily_and_monthly_progress(self):
        today = provider_api.datetime.datetime.now(provider_api.datetime.timezone.utc).date().isoformat()
        analytics = {"days": {today: {
            "requests": 5, "successes": 4, "failures": 1,
            "inputTokens": 20, "outputTokens": 30,
        }}}
        with (
            patch("bot.provider_api._get_usage_limits", new=AsyncMock(return_value={
                "dailyRequests": 10, "monthlyRequests": 20,
                "dailyTokens": 100, "monthlyTokens": 200,
                "stopAtLimit": True, "warningThresholds": [50, 75, 90, 100],
            })),
            patch("bot.provider_api.db.fetchone", new=AsyncMock(return_value={
                "value": __import__("json").dumps(analytics),
            })),
        ):
            result = await provider_api._usage_limit_snapshot(246)
        self.assertEqual(result["progress"]["dailyRequests"]["percent"], 50)
        self.assertEqual(result["progress"]["dailyTokens"]["used"], 50)
        self.assertEqual(result["progress"]["monthlyTokens"]["used"], 50)
        self.assertEqual(result["warningPercent"], 50)
        self.assertEqual(result["reached"], [])

    async def test_usage_limit_enforcement_blocks_when_configured_limit_is_reached(self):
        with patch("bot.provider_api._usage_limit_snapshot", new=AsyncMock(return_value={
            "limits": {"stopAtLimit": True},
            "reached": ["dailyRequests"],
        })):
            with self.assertRaises(web.HTTPTooManyRequests):
                await provider_api._enforce_usage_limits(246)

    async def test_usage_limit_enforcement_can_be_disabled_by_user(self):
        with patch("bot.provider_api._usage_limit_snapshot", new=AsyncMock(return_value={
            "limits": {"stopAtLimit": False},
            "reached": ["dailyRequests"],
        })):
            await provider_api._enforce_usage_limits(246)


    async def test_attempt_history_keeps_only_allowlisted_quota_metadata(self):
        captured = {}

        async def execute(_sql, params):
            captured["value"] = params[1]

        with (
            patch("bot.provider_api.db.fetchone", new=AsyncMock(return_value=None)),
            patch("bot.provider_api.db.execute", new=AsyncMock(side_effect=execute)),
        ):
            await provider_api._record_provider_attempt_history(123, {
                "requestedProvider": "openai",
                "requestedModel": "gpt-4o-mini",
                "outcome": "failed",
                "attempts": [{
                    "provider": "openai", "model": "gpt-4o-mini",
                    "credentialId": "cred-1", "status": 429,
                    "outcome": "failed", "quota": {
                        "requestsRemaining": "3",
                        "requestsLimit": "100",
                        "authorization": "Bearer secret",
                        "accountId": "private-account",
                    },
                    "retryAfterSeconds": 20,
                }],
            })
        saved = __import__("json").loads(captured["value"])
        quota = saved[0]["attempts"][0]["quota"]
        self.assertEqual(quota, {"requestsRemaining": "3", "requestsLimit": "100"})
        self.assertNotIn("secret", str(saved))
        self.assertNotIn("private-account", str(saved))
        self.assertEqual(saved[0]["attempts"][0]["retryAfterSeconds"], 20)


    async def test_template_suggestion_uses_personal_key_route_and_requires_approval(self):
        request = SimpleNamespace(json=AsyncMock(return_value={
            "provider": "openai",
            "model": "gpt-4o-mini",
            "instruction": "Add a welcome channel.",
            "template": {"metadata": {"name": "Study Hub"}},
        }))
        suggestion = {"metadata": {"name": "Study Hub Plus"}}
        class FakeClientSession:
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                return None

        with (
            patch.object(provider_api, "_write_session", new=AsyncMock(return_value={"discord_user_id": "123"})),
            patch.object(provider_api.ai_policy, "model_allowed_for_user", new=AsyncMock(return_value=True)),
            patch.object(provider_api, "_complete_with_personal_keys", new=AsyncMock(return_value=(
                json.dumps(suggestion), {"inputTokens": 3, "outputTokens": 4}, "openai", "gpt-4o-mini"
            ))) as complete,
            patch.object(provider_api.aiohttp, "ClientSession", return_value=FakeClientSession()),
            patch.object(provider_api.db, "execute", new=AsyncMock()) as execute,
        ):
            response = await provider_api.suggest_template(request)

        payload = json.loads(response.text)
        self.assertTrue(payload["requiresApproval"])
        self.assertEqual(payload["suggestion"]["metadata"]["name"], "Study Hub Plus")
        self.assertEqual(payload["provider"], "openai")
        self.assertEqual(complete.await_args.args[1:4], (123, "openai", "gpt-4o-mini"))
        self.assertEqual(complete.await_args.kwargs["billing_mode"], "paid")
        self.assertIn("UPDATE user_keys SET last_used", execute.await_args.args[0])
        self.assertNotIn("template", execute.await_args.args[0].lower())

    async def test_template_suggestion_rejects_paid_model_in_free_mode(self):
        request = SimpleNamespace(json=AsyncMock(return_value={
            "provider": "openai",
            "model": "paid-only-model",
            "instruction": "Improve this template.",
            "template": {"metadata": {"name": "Study Hub"}},
        }))
        with (
            patch.object(provider_api, "_write_session", new=AsyncMock(return_value={"discord_user_id": "123"})),
            patch.object(provider_api.ai_policy, "model_allowed_for_user", new=AsyncMock(return_value=False)),
            patch.object(provider_api, "_complete_with_personal_keys", new=AsyncMock()) as complete,
        ):
            with self.assertRaises(web.HTTPForbidden):
                await provider_api.suggest_template(request)
        complete.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
