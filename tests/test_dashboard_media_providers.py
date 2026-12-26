"""Dashboard media setup must share the exact native provider contract with Discord /setup."""
import json
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiohttp import web

from bot import provider_api


def test_media_fingerprint(secret, purpose="media-setup-credential-v1"):
    with patch("core.vault.config.master_key", return_value=b"t" * 32):
        return provider_api.vault.keyed_fingerprint(secret, purpose)


def test_media_mac(token):
    with patch("core.vault.config.master_key", return_value=b"t" * 32):
        return provider_api.vault.keyed_mac(token, "media-setup-ticket-v1")


class DashboardMediaProviderContractTests(unittest.TestCase):
    def test_image_catalog_matches_native_media_adapters(self):
        image_providers = set(provider_api._media_registry("image"))
        self.assertTrue({"cloudflare", "zhipu", "aihorde", "fal"}.issubset(image_providers))
        self.assertLessEqual(image_providers, {"cloudflare", "zhipu", "aihorde", "fal"})

    def test_voice_catalog_keeps_one_great_sage_engine(self):
        registry = provider_api._media_registry("voice")
        self.assertEqual(set(registry), {"deepgram"})
        self.assertEqual(
            [model for model, _label in registry["deepgram"].models],
            ["flux-cliff-en"],
        )

    def test_fal_image_provider_accepts_only_the_reviewed_model(self):
        result = provider_api._validate_media_setup("image", {
            "provider": "fal",
            "model": "fal-ai/flux/schnell",
            "apiKey": "fal-test-key-123456",
        })
        self.assertEqual(result, ("fal", "fal-ai/flux/schnell", "fal-test-key-123456"))
        with self.assertRaisesRegex(ValueError, "model listed"):
            provider_api._validate_media_setup("image", {
                "provider": "fal",
                "model": "unreviewed-model",
                "apiKey": "fal-test-key-123456",
            })

    def test_unknown_provider_is_not_connectable(self):
        with self.assertRaisesRegex(ValueError, "supported provider"):
            provider_api._validate_media_setup("image", {
                "provider": "some-new-provider",
                "model": "model-x",
                "apiKey": "not-a-real-key",
            })

    def test_unknown_model_is_not_connectable(self):
        with self.assertRaisesRegex(ValueError, "model listed"):
            provider_api._validate_media_setup("voice", {
                "provider": "deepgram",
                "model": "some-other-voice",
                "apiKey": "not-a-real-key",
            })

    def test_cloudflare_account_and_token_are_bound_into_one_secret(self):
        account = "a" * 32
        result = provider_api._validate_media_setup("image", {
            "provider": "cloudflare",
            "model": "@cf/black-forest-labs/flux-1-schnell",
            "accountId": account,
            "apiKey": "not-a-real-token",
        })
        self.assertEqual(result, (
            "cloudflare",
            "@cf/black-forest-labs/flux-1-schnell",
            account + "|not-a-real-token",
        ))

    def test_cloudflare_account_id_rejects_invalid_characters(self):
        with self.assertRaisesRegex(ValueError, "32 hexadecimal"):
            provider_api._validate_media_setup("image", {
                "provider": "cloudflare",
                "model": "@cf/black-forest-labs/flux-1-schnell",
                "accountId": "12345678/evil",
                "apiKey": "not-a-real-token",
            })

    def test_ai_horde_can_use_anonymous_queue(self):
        result = provider_api._validate_media_setup("image", {
            "provider": "aihorde",
            "model": "stable-diffusion",
            "apiKey": "",
        })
        self.assertEqual(result, ("aihorde", "stable-diffusion", ""))

    def test_invalid_service_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Choose image or voice"):
            provider_api._media_registry("video")


class MediaSetupEndpointTests(unittest.IsolatedAsyncioTestCase):
    async def test_test_endpoint_returns_short_lived_ticket_after_real_test(self):
        request = SimpleNamespace(
            match_info={"service": "image"},
            json=AsyncMock(return_value={
                "provider": "cloudflare", "model": "model-x",
                "accountId": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "apiKey": "high-entropy-key",
            }),
        )
        with patch("bot.provider_api._write_session", new=AsyncMock(return_value={"discord_user_id": 123})), patch(
            "bot.provider_api.ai_policy.media_provider_allowed_for_user", new=AsyncMock(return_value=True)
        ), patch(
            "bot.provider_api._validate_media_setup",
            return_value=("cloudflare", "model-x", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa|high-entropy-key"),
        ), patch("bot.provider_api._reserve_media_setup_test_slot", new=AsyncMock()) as reserve, patch(
            "bot.provider_api._run_media_setup_test", new=AsyncMock()
        ) as run_test, patch(
            "bot.provider_api._issue_media_test_ticket",
            new=AsyncMock(return_value=("one-use-ticket", int(time.time()) + 180)),
        ):
            response = await provider_api.test_media_provider_setup(request)
        payload = json.loads(response.text)
        self.assertEqual(response.status, 200)
        self.assertEqual(payload["testTicket"], "one-use-ticket")
        self.assertFalse(payload["billingVerified"])
        reserve.assert_awaited_once_with(123, "image")
        run_test.assert_awaited_once()

    async def test_save_reuses_matching_ticket_without_a_second_generation(self):
        request = SimpleNamespace(
            match_info={"service": "image"},
            json=AsyncMock(return_value={
                "provider": "cloudflare", "model": "model-x",
                "accountId": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "apiKey": "high-entropy-key",
                "testTicket": "one-use-ticket",
            }),
        )
        with patch("bot.provider_api._write_session", new=AsyncMock(return_value={"discord_user_id": 123})), patch(
            "bot.provider_api.ai_policy.media_provider_allowed_for_user", new=AsyncMock(return_value=True)
        ), patch(
            "bot.provider_api._validate_media_setup",
            return_value=("cloudflare", "model-x", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa|high-entropy-key"),
        ), patch(
            "bot.provider_api._consume_media_test_ticket", new=AsyncMock(return_value=True)
        ) as consume, patch(
            "bot.provider_api._reserve_media_setup_test_slot", new=AsyncMock()
        ) as reserve, patch(
            "bot.provider_api._run_media_setup_test", new=AsyncMock()
        ) as run_test, patch(
            "bot.provider_api.vault.encrypt", return_value=("ciphertext", "nonce")
        ), patch("bot.provider_api.db.execute_transaction", new=AsyncMock()):
            response = await provider_api.save_media_provider_setup(request)
        payload = json.loads(response.text)
        self.assertEqual(response.status, 200)
        self.assertTrue(payload["saved"])
        consume.assert_awaited_once_with(
            123, "image", "cloudflare", "model-x", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa|high-entropy-key", "one-use-ticket"
        )
        reserve.assert_not_awaited()
        run_test.assert_not_awaited()


class MediaConsentLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_media_test_confirmation_does_not_persist_consent(self):
        request = SimpleNamespace(
            match_info={"service": "image"},
            json=AsyncMock(return_value={
                "provider": "cloudflare", "model": "model-x",
                "accountId": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                "apiKey": "high-entropy-key", "paidConsent": True,
            }),
        )
        with (
            patch("bot.provider_api._write_session", new=AsyncMock(return_value={"discord_user_id": 123})),
            patch("bot.provider_api.ai_policy.media_provider_allowed_for_user", new=AsyncMock(return_value=False)),
            patch("bot.provider_api._validate_media_setup", return_value=(
                "cloudflare", "model-x",
                "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa|high-entropy-key",
            )),
            patch("bot.provider_api._reserve_media_setup_test_slot", new=AsyncMock()),
            patch("bot.provider_api._run_media_setup_test", new=AsyncMock()),
            patch("bot.provider_api._issue_media_test_ticket", new=AsyncMock(
                return_value=("one-use-ticket", int(time.time()) + 180)
            )),
            patch("bot.provider_api.ai_policy.set_paid_media_consent", new=AsyncMock()) as set_consent,
        ):
            response = await provider_api.test_media_provider_setup(request)
        self.assertEqual(response.status, 200)
        set_consent.assert_not_awaited()

    async def test_media_paid_consent_is_saved_after_configuration_transaction(self):
        events = []
        async def save_transaction(_statements):
            events.append("save")
        async def grant(*_args, **_kwargs):
            events.append("consent")
        request = SimpleNamespace(
            match_info={"service": "image"},
            json=AsyncMock(return_value={
                "provider": "cloudflare", "model": "model-x",
                "accountId": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                "apiKey": "high-entropy-key", "paidConsent": True,
                "testTicket": "one-use-ticket",
            }),
        )
        with (
            patch("bot.provider_api._write_session", new=AsyncMock(return_value={"discord_user_id": 123})),
            patch("bot.provider_api.ai_policy.media_provider_allowed_for_user", new=AsyncMock(return_value=False)),
            patch("bot.provider_api._validate_media_setup", return_value=(
                "cloudflare", "model-x",
                "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa|high-entropy-key",
            )),
            patch("bot.provider_api._consume_media_test_ticket", new=AsyncMock(return_value=True)),
            patch("bot.provider_api.vault.encrypt", return_value=("ciphertext", "nonce")),
            patch("bot.provider_api.db.execute_transaction", new=AsyncMock(side_effect=save_transaction)),
            patch("bot.provider_api.ai_policy.set_paid_media_consent", new=AsyncMock(side_effect=grant)),
        ):
            response = await provider_api.save_media_provider_setup(request)
        self.assertEqual(response.status, 200)
        self.assertEqual(events, ["save", "consent"])


class MediaSetupRateLimitTests(unittest.IsolatedAsyncioTestCase):
    async def test_first_media_test_slot_is_reserved(self):
        with patch("bot.provider_api.db.execute", new=AsyncMock(return_value=1)) as execute:
            await provider_api._reserve_media_setup_test_slot(123, "image")
        self.assertEqual(execute.await_count, 2)
        sql, params = execute.await_args_list[0].args
        self.assertIn("ON CONFLICT(key) DO UPDATE", sql)
        self.assertIn("WHERE CAST(meta.value AS INTEGER) <=", sql)
        self.assertEqual(params[0], "media_setup_test_rate:image:123")
        self.assertIsInstance(params[2], int)
        daily_sql, daily_params = execute.await_args_list[1].args
        self.assertIn("global_media_usage", daily_sql)
        self.assertEqual(daily_params[0], 123)
        self.assertEqual(daily_params[1], "image")
        self.assertEqual(daily_params[3], 10)

    async def test_daily_media_setup_test_cap_is_enforced(self):
        with patch("bot.provider_api.db.execute", new=AsyncMock(side_effect=[1, 0])):
            with self.assertRaises(web.HTTPTooManyRequests) as raised:
                await provider_api._reserve_media_setup_test_slot(123, "image")
        self.assertIn("daily media setup test limit", raised.exception.text)
        self.assertGreater(int(raised.exception.headers.get("Retry-After", "0")), 0)

    async def test_recent_media_test_is_rate_limited(self):
        with patch("bot.provider_api.db.execute", new=AsyncMock(return_value=0)):
            with self.assertRaises(web.HTTPTooManyRequests) as raised:
                await provider_api._reserve_media_setup_test_slot(123, "voice")
        self.assertEqual(getattr(raised.exception, "status", None), 429)
        self.assertEqual(raised.exception.headers.get("Retry-After"), "15")


class MediaSetupErrorSanitizationTests(unittest.TestCase):
    def test_provider_exception_text_is_never_reflected(self):
        from core.media import MediaError

        secret_detail = "api_key=do-not-disclose stacktrace=/srv/private"
        message = provider_api._safe_media_setup_failure(MediaError(secret_detail, 503))
        self.assertNotIn("do-not-disclose", message)
        self.assertNotIn("/srv/private", message)
        self.assertIn("avoid duplicate billing", message)

    def test_provider_statuses_map_to_safe_actionable_messages(self):
        from core.media import MediaError

        self.assertIn("rejected the API key", provider_api._safe_media_setup_failure(MediaError("ignored", 401)))
        self.assertIn("billing or credit", provider_api._safe_media_setup_failure(MediaError("ignored", 402)))
        self.assertIn("rate-limited", provider_api._safe_media_setup_failure(MediaError("ignored", 429)))


class MediaTestTicketTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.master_key_patch = patch("core.vault.config.master_key", return_value=b"t" * 32)
        self.master_key_patch.start()
        self.addCleanup(self.master_key_patch.stop)

    async def test_ticket_is_short_lived_and_stores_only_hashes(self):
        with patch("bot.provider_api.db.execute", new=AsyncMock()) as execute:
            ticket, expires_at = await provider_api._issue_media_test_ticket(
                123, "image", "cloudflare", "model-x", "account|high-entropy-key"
            )
        self.assertGreaterEqual(expires_at, int(time.time()) + 170)
        self.assertLessEqual(expires_at, int(time.time()) + 180)
        stored = json.loads(execute.await_args.args[1][1])
        self.assertNotIn(ticket, str(stored))
        self.assertEqual(
            stored["token_hash"],
            test_media_mac(ticket),
        )
        self.assertEqual(
            stored["credential_fingerprint"],
            test_media_fingerprint("account|high-entropy-key"),
        )

    async def test_ticket_consumes_only_for_exact_user_service_provider_model_and_key(self):
        ticket = "one-time-ticket-value-which-is-long-enough"
        secret = "account|high-entropy-key"
        record = {
            "token_hash": test_media_mac(ticket),
            "provider": "cloudflare",
            "model": "model-x",
            "credential_fingerprint": provider_api._media_test_credential_fingerprint(secret),
            "expires_at": int(time.time()) + 60,
        }
        with patch("bot.provider_api.db.fetchone", new=AsyncMock(return_value={"value": json.dumps(record)})), patch(
            "bot.provider_api.db.execute", new=AsyncMock(return_value=1)
        ) as execute:
            valid = await provider_api._consume_media_test_ticket(
                123, "image", "cloudflare", "model-x", secret, ticket
            )
        self.assertTrue(valid)
        execute.assert_awaited_once_with(
            "DELETE FROM meta WHERE key=? AND value=?",
            ("media_setup_test_ticket:image:123", json.dumps(record)),
        )

    async def test_concurrent_ticket_consumer_fails_when_compare_and_delete_loses_race(self):
        ticket = "one-time-ticket-value-which-is-long-enough"
        secret = "account|high-entropy-key"
        record = {
            "token_hash": test_media_mac(ticket),
            "provider": "cloudflare",
            "model": "model-x",
            "credential_fingerprint": provider_api._media_test_credential_fingerprint(secret),
            "expires_at": int(time.time()) + 60,
        }
        with patch("bot.provider_api.db.fetchone", new=AsyncMock(return_value={"value": json.dumps(record)})), patch(
            "bot.provider_api.db.execute", new=AsyncMock(return_value=0)
        ):
            consumed = await provider_api._consume_media_test_ticket(
                123, "image", "cloudflare", "model-x", secret, ticket
            )
        self.assertFalse(consumed)

    async def test_ticket_cannot_be_reused_for_another_model_or_credential(self):
        ticket = "one-time-ticket-value-which-is-long-enough"
        secret = "account|high-entropy-key"
        record = {
            "token_hash": test_media_mac(ticket),
            "provider": "cloudflare",
            "model": "model-x",
            "credential_fingerprint": provider_api._media_test_credential_fingerprint(secret),
            "expires_at": int(time.time()) + 60,
        }
        with patch("bot.provider_api.db.fetchone", new=AsyncMock(return_value={"value": json.dumps(record)})), patch(
            "bot.provider_api.db.execute", new=AsyncMock()
        ) as execute:
            wrong_model = await provider_api._consume_media_test_ticket(
                123, "image", "cloudflare", "model-y", secret, ticket
            )
            wrong_key = await provider_api._consume_media_test_ticket(
                123, "image", "cloudflare", "model-x", "different-key", ticket
            )
        self.assertFalse(wrong_model)
        self.assertFalse(wrong_key)
        execute.assert_not_awaited()

    async def test_expired_or_malformed_ticket_fails_closed(self):
        ticket = "one-time-ticket-value-which-is-long-enough"
        record = {
            "token_hash": test_media_mac(ticket),
            "provider": "cloudflare",
            "model": "model-x",
            "credential_fingerprint": test_media_fingerprint("key"),
            "expires_at": "not-a-timestamp",
        }
        with patch("bot.provider_api.db.fetchone", new=AsyncMock(return_value={"value": json.dumps(record)})), patch(
            "bot.provider_api.db.execute", new=AsyncMock()
        ) as execute:
            valid = await provider_api._consume_media_test_ticket(
                123, "image", "cloudflare", "model-x", "key", ticket
            )
        self.assertFalse(valid)
        execute.assert_not_awaited()


    def test_dashboard_carries_unpersisted_media_consent_through_save(self):
        root = Path(__file__).resolve().parents[1]
        script = (root / "website" / "dashboard" / "providers.js").read_text(encoding="utf-8")
        self.assertIn("paidConsent:mediaConsentApproved", script)
        self.assertIn("mediaConsentApproved=true;payload.paidConsent=true", script)
        self.assertIn("mediaConsentApproved=false", script)

    def test_media_provider_logo_falls_back_to_shared_registry(self):
        root = Path(__file__).resolve().parents[1]
        script = (root / "website" / "dashboard" / "providers.js").read_text(encoding="utf-8")
        self.assertIn("const registry=window.AshenProviderIcons", script)
        self.assertIn("registry.iconUrl(item?.id)||registry.iconUrl(item?.name)", script)
        self.assertIn("mediaLogo.src=logoUrl", script)
        self.assertIn('(item?.name||item?.id||"Provider")+" logo"', script)


if __name__ == "__main__":
    unittest.main()


class MediaProviderBillingGateTests(unittest.IsolatedAsyncioTestCase):
    async def test_unconsented_paid_personal_provider_is_blocked_before_generation(self):
        request = SimpleNamespace(
            match_info={"service": "image"},
            json=AsyncMock(return_value={"provider": "zhipu", "model": "glm-image", "apiKey": "valid-test-key"}),
        )
        with patch("bot.provider_api._write_session", new=AsyncMock(return_value={"discord_user_id": 123})), patch(
            "bot.provider_api._validate_media_setup", return_value=("zhipu", "glm-image", "valid-test-key")
        ), patch("bot.provider_api.ai_policy.media_provider_allowed_for_user", new=AsyncMock(return_value=False)), patch(
            "bot.provider_api._run_media_setup_test", new=AsyncMock()
        ) as run_test, patch("bot.provider_api._reserve_media_setup_test_slot", new=AsyncMock()) as reserve:
            response = await provider_api.test_media_provider_setup(request)
        self.assertEqual(response.status, 402)
        run_test.assert_not_awaited()
        reserve.assert_not_awaited()

    async def test_consented_provider_passes_pseudonymous_user_id_to_zai_setup_test(self):
        request = SimpleNamespace(
            match_info={"service": "image"},
            json=AsyncMock(return_value={"provider": "zhipu", "model": "glm-image", "apiKey": "valid-test-key"}),
        )
        with patch("bot.provider_api._write_session", new=AsyncMock(return_value={"discord_user_id": 123})), patch(
            "bot.provider_api._validate_media_setup", return_value=("zhipu", "glm-image", "valid-test-key")
        ), patch("bot.provider_api.ai_policy.media_provider_allowed_for_user", new=AsyncMock(return_value=True)), patch(
            "bot.provider_api._reserve_media_setup_test_slot", new=AsyncMock()
        ), patch("bot.provider_api._run_media_setup_test", new=AsyncMock()) as run_test, patch(
            "bot.provider_api.vault.keyed_fingerprint", return_value="pseudonymous-user-id"
        ), patch("bot.provider_api._issue_media_test_ticket", new=AsyncMock(return_value=("ticket", int(time.time()) + 180))):
            response = await provider_api.test_media_provider_setup(request)
        self.assertEqual(response.status, 200)
        self.assertEqual(run_test.await_args.kwargs["user_id"], 123)

    async def test_unconsented_paid_provider_save_is_blocked_before_ticket_or_generation(self):
        request = SimpleNamespace(
            match_info={"service": "image"},
            json=AsyncMock(return_value={"provider": "zhipu", "model": "glm-image", "apiKey": "valid-test-key"}),
        )
        with patch("bot.provider_api._write_session", new=AsyncMock(return_value={"discord_user_id": 123})), patch(
            "bot.provider_api._validate_media_setup", return_value=("zhipu", "glm-image", "valid-test-key")
        ), patch("bot.provider_api.ai_policy.media_provider_allowed_for_user", new=AsyncMock(return_value=False)), patch(
            "bot.provider_api._consume_media_test_ticket", new=AsyncMock()
        ) as consume, patch("bot.provider_api._run_media_setup_test", new=AsyncMock()) as run_test:
            response = await provider_api.save_media_provider_setup(request)
        self.assertEqual(response.status, 402)
        consume.assert_not_awaited()
        run_test.assert_not_awaited()


class MediaSetupPseudonymousIdentityTests(unittest.IsolatedAsyncioTestCase):
    async def test_zai_setup_test_hashes_discord_user_id_before_provider_call(self):
        with patch("bot.provider_api.aiohttp.ClientSession") as client_session, patch(
            "bot.provider_api.vault.keyed_fingerprint", return_value="stable-pseudonymous-id"
        ) as fingerprint, patch(
            "bot.provider_api.providers.image.test_connection", new=AsyncMock()
        ) as test_connection:
            await provider_api._run_media_setup_test(
                "image", "zhipu", "glm-image", "secret", user_id=123
            )
        fingerprint.assert_called_once_with("123", "zai-image-user-v1")
        test_connection.assert_awaited_once_with(
            client_session.return_value.__aenter__.return_value,
            "zhipu", "glm-image", "secret", user_id="stable-pseudonymous-id"
        )
