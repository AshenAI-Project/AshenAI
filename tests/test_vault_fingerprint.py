"""Purpose-separated HMAC fingerprints for secret-bound one-use tickets."""
import unittest
from unittest.mock import patch

from core import vault


class VaultFingerprintTests(unittest.TestCase):
    def test_fingerprint_is_deterministic_and_purpose_separated(self):
        with patch("core.vault.config.master_key", return_value=b"a" * 32):
            first = vault.keyed_fingerprint("provider-secret", "media-ticket")
            repeat = vault.keyed_fingerprint("provider-secret", "media-ticket")
            other_purpose = vault.keyed_fingerprint("provider-secret", "other-purpose")
        self.assertEqual(first, repeat)
        self.assertNotEqual(first, other_purpose)

    def test_keyed_mac_is_deterministic_and_purpose_separated(self):
        with patch("core.vault.config.master_key", return_value=b"a" * 32):
            first = vault.keyed_mac("random-ticket", "ticket")
            repeat = vault.keyed_mac("random-ticket", "ticket")
            other_purpose = vault.keyed_mac("random-ticket", "other")
        self.assertEqual(first, repeat)
        self.assertNotEqual(first, other_purpose)

    def test_fingerprint_changes_with_master_key(self):
        with patch("core.vault.config.master_key", return_value=b"a" * 32):
            first = vault.keyed_fingerprint("provider-secret", "media-ticket")
        with patch("core.vault.config.master_key", return_value=b"b" * 32):
            second = vault.keyed_fingerprint("provider-secret", "media-ticket")
        self.assertNotEqual(first, second)


if __name__ == "__main__":
    unittest.main()
