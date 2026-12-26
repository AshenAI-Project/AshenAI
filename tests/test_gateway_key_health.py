"""Per-credential gateway health must stay isolated and secret-free."""
import unittest
from unittest.mock import AsyncMock, patch

from core import gateway


class PerCredentialHealthTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.master_key_patch = patch(
            "core.vault.config.master_key", return_value=b"gateway-health-test-master-key-32"
        )
        self.master_key_patch.start()
        self.addCleanup(self.master_key_patch.stop)
        gateway.reset_health()

    def tearDown(self):
        gateway.reset_health()

    def test_fingerprint_is_keyed_and_provider_scoped(self):
        first = gateway._key_fingerprint("openai", "same-secret")[1]
        repeat = gateway._key_fingerprint("openai", "same-secret")[1]
        other_provider = gateway._key_fingerprint("groq", "same-secret")[1]
        self.assertEqual(first, repeat)
        self.assertNotEqual(first, other_provider)
        self.assertEqual(len(first), 20)
        self.assertNotIn("same-secret", first)

    def test_health_is_reported_individually_for_each_credential(self):
        gateway._record_health("openai", "secret-primary", True, None, 88)
        gateway._record_health("openai", "secret-backup", False, 429, 240)
        result = gateway.health_for_credentials([
            ("openai", "secret-primary", "id-primary"),
            ("openai", "secret-backup", "id-backup"),
            ("openai", "never-used", "id-unused"),
        ])
        entries = {item["credentialId"]: item for item in result["credentials"]}
        self.assertEqual(entries["id-primary"]["state"], "healthy")
        self.assertEqual(entries["id-primary"]["lastLatencyMs"], 88)
        self.assertEqual(entries["id-backup"]["state"], "cooling_down")
        self.assertEqual(entries["id-backup"]["lastStatus"], 429)
        self.assertGreater(entries["id-backup"]["cooldownRemainingSeconds"], 0)
        self.assertEqual(entries["id-unused"]["state"], "not_tested")
        self.assertEqual(result["providers"]["openai"]["requests"], 2)
        self.assertNotIn("secret-primary", str(result))
        self.assertNotIn("secret-backup", str(result))
        self.assertNotIn("fingerprint", str(result))

    def test_per_key_failure_history_does_not_leak_to_another_key(self):
        gateway._record_health("groq", "one-key", False, 401, 30)
        result = gateway.health_for_credentials([
            ("groq", "one-key", "first"),
            ("groq", "other-key", "second"),
        ])
        entries = {item["credentialId"]: item for item in result["credentials"]}
        self.assertEqual(entries["first"]["state"], "cooling_down")
        self.assertEqual(entries["first"]["lastStatus"], 401)
        self.assertEqual(entries["second"]["state"], "not_tested")
        self.assertEqual(entries["second"]["requests"], 0)

    def test_retry_after_seconds_override_default_rate_limit_cooldown(self):
        gateway._record_health(
            "groq", "limited-key", False, 429, 25,
            {"retryAfterSeconds": 240},
        )
        result = gateway.health_for_credentials([("groq", "limited-key", "credential")])
        entry = result["credentials"][0]
        self.assertGreaterEqual(entry["cooldownRemainingSeconds"], 239)

    def test_retry_after_is_bounded_and_invalid_values_are_ignored(self):
        self.assertEqual(
            gateway._quota_response_metadata({"Retry-After": "999999"})["retryAfterSeconds"],
            86400,
        )
        self.assertNotIn(
            "retryAfterSeconds",
            gateway._quota_response_metadata({"Retry-After": "not-a-date"}),
        )

    def test_retry_after_header_accepts_http_date(self):
        from datetime import datetime, timedelta, timezone
        from email.utils import format_datetime

        retry_date = datetime.now(timezone.utc) + timedelta(seconds=90)
        metadata = gateway._quota_response_metadata({
            "Retry-After": format_datetime(retry_date, usegmt=True),
        })
        self.assertGreaterEqual(metadata["retryAfterSeconds"], 89)
        self.assertLessEqual(metadata["retryAfterSeconds"], 90)

    async def test_persisted_health_is_restored_for_matching_one_way_fingerprint(self):
        fingerprint = gateway._key_fingerprint("openai", "saved-secret")[1]
        row = {
            "provider": "openai", "key_fingerprint": fingerprint,
            "requests": 4, "successes": 2, "failures": 2,
            "consecutive_failures": 2, "cooldown_until": 0,
            "last_status": 429, "last_latency_ms": 180,
            "last_success_at": None,
        }
        with (
            patch("core.gateway.db.fetchall", new=AsyncMock(return_value=[row])),
            patch("core.gateway.db.execute", new=AsyncMock(return_value=1)),
        ):
            await gateway.ensure_health_loaded()
        result = gateway.health_for_credentials([
            ("openai", "saved-secret", "saved-credential")
        ])
        entry = result["credentials"][0]
        self.assertEqual(entry["requests"], 4)
        self.assertEqual(entry["lastStatus"], 429)
        self.assertEqual(entry["lastLatencyMs"], 180)

    async def test_health_persistence_stores_only_fingerprint_not_secret(self):
        gateway._record_health("openai", "never-store-this-secret", False, 429, 20)
        with patch("core.gateway.db.execute", new=AsyncMock()) as execute:
            await gateway.persist_health("openai", "never-store-this-secret")
        execute.assert_awaited_once()
        params = execute.await_args.args[1]
        self.assertEqual(params[0], "openai")
        self.assertEqual(params[1], gateway._key_fingerprint(
            "openai", "never-store-this-secret"
        )[1])
        self.assertNotIn("never-store-this-secret", str(params))
        self.assertEqual(len(params[1]), 20)

    async def test_media_provider_health_is_restored_and_persisted(self):
        with (
            patch("core.gateway.db.fetchall", new=AsyncMock(return_value=[])),
            patch("core.gateway.db.execute", new=AsyncMock(return_value=1)) as execute,
        ):
            result = await gateway.run_media(
                "cloudflare", "media-secret", AsyncMock(return_value=b"image-bytes")
            )
        self.assertEqual(result, b"image-bytes")
        self.assertGreaterEqual(execute.await_count, 2)
        persisted = execute.await_args_list[-1].args[1]
        self.assertEqual(persisted[0], "cloudflare")
        self.assertEqual(persisted[1], gateway._key_fingerprint(
            "cloudflare", "media-secret"
        )[1])
        self.assertNotIn("media-secret", str(persisted))

    def test_legacy_two_field_input_remains_supported(self):
        gateway._record_health("anthropic", "legacy-secret", True, None, 12)
        result = gateway.health_for_credentials([("anthropic", "legacy-secret")])
        self.assertEqual(result["providers"]["anthropic"]["successes"], 1)
        self.assertEqual(result["credentials"], [])


if __name__ == "__main__":
    unittest.main()
