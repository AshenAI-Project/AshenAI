"""Per-credential gateway health must stay isolated and secret-free."""
import unittest
from core import gateway


class PerCredentialHealthTests(unittest.TestCase):
    def setUp(self):
        gateway.reset_health()

    def tearDown(self):
        gateway.reset_health()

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
        gateway._record_health(
            "groq", "bounded-key", False, 429, 25,
            {"retryAfterSeconds": 999999},
        )
        result = gateway.health_for_credentials([("groq", "bounded-key", "credential")])
        self.assertLessEqual(result["credentials"][0]["cooldownRemainingSeconds"], 86400)

    def test_retry_after_header_accepts_http_date(self):
        from datetime import datetime, timedelta, timezone
        from email.utils import format_datetime

        retry_date = datetime.now(timezone.utc) + timedelta(seconds=90)
        metadata = gateway._quota_response_metadata({
            "Retry-After": format_datetime(retry_date, usegmt=True),
        })
        self.assertGreaterEqual(metadata["retryAfterSeconds"], 89)
        self.assertLessEqual(metadata["retryAfterSeconds"], 90)

    def test_legacy_two_field_input_remains_supported(self):
        gateway._record_health("anthropic", "legacy-secret", True, None, 12)
        result = gateway.health_for_credentials([("anthropic", "legacy-secret")])
        self.assertEqual(result["providers"]["anthropic"]["successes"], 1)
        self.assertEqual(result["credentials"], [])


if __name__ == "__main__":
    unittest.main()
