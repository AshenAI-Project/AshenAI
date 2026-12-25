"""Tests for per-user saved provider credential management."""
import unittest
from unittest.mock import AsyncMock, patch

from core import credentials


class CredentialManagementTests(unittest.IsolatedAsyncioTestCase):
    async def test_get_key_is_scoped_and_returns_disabled_state_without_exposing_metadata(self):
        row = {
            "ciphertext": b"cipher", "nonce": b"nonce", "created_at": 10,
            "last_used": 20, "last_error": None, "priority": 4, "enabled": 0,
        }
        with patch.object(credentials.db, "fetchone", new=AsyncMock(return_value=row)) as fetch, \
             patch.object(credentials.vault, "decrypt", return_value="personal-secret"):
            result = await credentials.get_key(42, "openai", "cred-1")
        fetch.assert_awaited_once()
        self.assertEqual(fetch.await_args.args[1], (42, "openai", "cred-1"))
        self.assertEqual(result["key"], "personal-secret")
        self.assertFalse(result["enabled"])
        self.assertEqual(result["priority"], 4)
        self.assertNotIn("ciphertext", result)
        self.assertNotIn("nonce", result)

    async def test_get_key_returns_none_for_another_users_credential(self):
        with patch.object(credentials.db, "fetchone", new=AsyncMock(return_value=None)):
            self.assertIsNone(await credentials.get_key(7, "groq", "someone-elses-id"))

    async def test_configure_key_updates_only_the_owned_credential(self):
        with patch.object(credentials.db, "execute", new=AsyncMock(return_value=1)) as execute:
            changed = await credentials.configure_key(
                42, "openai", "cred-1", enabled=False, priority=5
            )
        self.assertTrue(changed)
        self.assertEqual(execute.await_args.args[1], (0, 5, 42, "openai", "cred-1"))

    async def test_list_keys_keeps_explicit_priority_ahead_of_legacy_key(self):
        # Mock the SQL ORDER BY priority DESC result as the database returns it.
        rows = [
            {
                "credential_id": "primary", "ciphertext": b"primary-cipher",
                "nonce": b"primary-nonce", "created_at": 20, "last_used": None,
                "last_error": None, "priority": 5, "enabled": 1,
            },
            {
                "credential_id": "backup", "ciphertext": b"backup-cipher",
                "nonce": b"backup-nonce", "created_at": 10, "last_used": None,
                "last_error": None, "priority": 1, "enabled": 1,
            },
        ]
        legacy = {
            "ciphertext": b"legacy-cipher", "nonce": b"legacy-nonce",
            "created_at": 5, "last_used": None, "last_error": None,
        }
        with patch.object(credentials.db, "fetchall", new=AsyncMock(return_value=rows)), \
             patch.object(credentials.db, "fetchone", new=AsyncMock(return_value=legacy)), \
             patch.object(credentials.vault, "decrypt", side_effect=[
                 "primary-secret", "backup-secret", "legacy-secret",
             ]):
            result = await credentials.list_keys(42, "openai")

        self.assertEqual([item["id"] for item in result], ["primary", "backup", "legacy"])
        self.assertEqual([item["key"] for item in result], [
            "primary-secret", "backup-secret", "legacy-secret",
        ])

    async def test_add_key_uses_priority_above_existing_primary(self):
        with (
            patch.object(credentials, "list_keys", new=AsyncMock(return_value=[])),
            patch.object(credentials.db, "fetchall", new=AsyncMock(return_value=[])),
            patch.object(credentials.db, "fetchone", new=AsyncMock(side_effect=[
                None, {"value": 7},
            ])),
            patch.object(credentials.vault, "encrypt", return_value=(b"cipher", b"nonce")),
            patch.object(credentials.db, "execute", new=AsyncMock(return_value=1)) as execute,
        ):
            credential_id = await credentials.add_key(42, "openai", "new-secret")
        self.assertTrue(credential_id)
        self.assertEqual(execute.await_args.args[1][-1], 8)

    async def test_set_primary_is_scoped_and_only_promotes_enabled_managed_keys(self):
        with (
            patch.object(credentials.db, "fetchone", new=AsyncMock(side_effect=[
                {"1": 1},
                {"value": 5},
            ])) as fetch,
            patch.object(credentials.db, "execute", new=AsyncMock(return_value=1)) as execute,
        ):
            changed = await credentials.set_primary(42, "openai", "cred-2")
        self.assertTrue(changed)
        self.assertEqual(fetch.await_count, 2)
        self.assertEqual(execute.await_args.args[1], (6, 42, "openai", "cred-2"))

    async def test_set_primary_rejects_legacy_or_unowned_credentials(self):
        with patch.object(credentials.db, "fetchone", new=AsyncMock(return_value=None)) as fetch, \
             patch.object(credentials.db, "execute", new=AsyncMock()) as execute:
            self.assertFalse(await credentials.set_primary(42, "openai", "legacy"))
            self.assertFalse(await credentials.set_primary(42, "openai", "not-owned"))
        fetch.assert_awaited_once()
        execute.assert_not_awaited()

    async def test_legacy_credential_is_not_silently_reconfigured(self):
        with patch.object(credentials.db, "execute", new=AsyncMock()) as execute:
            self.assertFalse(await credentials.configure_key(
                42, "openai", "legacy", enabled=False, priority=0
            ))
        execute.assert_not_awaited()

    async def test_list_keys_can_include_disabled_credentials_for_management(self):
        row = {
            "credential_id": "disabled", "ciphertext": b"cipher", "nonce": b"nonce",
            "created_at": 1, "last_used": None, "last_error": None,
            "priority": 0, "enabled": 0,
        }
        with patch.object(credentials.db, "fetchall", new=AsyncMock(return_value=[row])) as fetch, \
             patch.object(credentials.db, "fetchone", new=AsyncMock(return_value=None)), \
             patch.object(credentials.vault, "decrypt", return_value="disabled-secret"):
            result = await credentials.list_keys(42, "openai", include_disabled=True)
        self.assertEqual(result[0]["key"], "disabled-secret")
        self.assertNotIn("enabled=1", fetch.await_args.args[0])

    async def test_add_key_rejects_duplicate_disabled_credential(self):
        with (
            patch.object(credentials, "list_keys", new=AsyncMock(return_value=[{"key": "disabled-secret"}])) as list_keys,
            patch.object(credentials.db, "fetchall", new=AsyncMock()) as fetchall,
            patch.object(credentials.vault, "encrypt") as encrypt,
        ):
            with self.assertRaisesRegex(ValueError, "already saved"):
                await credentials.add_key(42, "openai", "disabled-secret")
        self.assertTrue(list_keys.await_args.kwargs["include_disabled"])
        fetchall.assert_not_awaited()
        encrypt.assert_not_called()

    async def test_add_key_counts_disabled_credentials_toward_provider_cap(self):
        rows = [{"ciphertext": f"cipher-{index}".encode()} for index in range(credentials.MAX_KEYS_PER_PROVIDER)]
        with (
            patch.object(credentials, "list_keys", new=AsyncMock(return_value=[])),
            patch.object(credentials.db, "fetchall", new=AsyncMock(return_value=rows)) as fetchall,
            patch.object(credentials.db, "fetchone", new=AsyncMock(return_value=None)),
            patch.object(credentials.vault, "encrypt") as encrypt,
        ):
            with self.assertRaisesRegex(ValueError, "up to 5 keys"):
                await credentials.add_key(42, "openai", "sixth-key")
        self.assertNotIn("enabled=1", fetchall.await_args.args[0])
        encrypt.assert_not_called()


if __name__ == "__main__":
    unittest.main()
