"""Tests for per-model and per-media paid-use consent."""
import unittest
from unittest.mock import AsyncMock, patch

from core import ai_policy


class PerModelConsentTests(unittest.IsolatedAsyncioTestCase):
    async def test_paid_model_is_denied_until_exact_model_is_authorized(self):
        with patch("core.ai_policy.db.fetchone", new=AsyncMock(return_value=None)):
            self.assertFalse(await ai_policy.model_allowed_for_user(42, "openai", "gpt-4o"))
        with patch("core.ai_policy.db.fetchone", new=AsyncMock(return_value={"value": "confirmed-v1"})):
            self.assertTrue(await ai_policy.model_allowed_for_user(42, "openai", "gpt-4o"))

    async def test_consent_is_scoped_to_provider_and_model(self):
        async def lookup(_sql, args):
            return {"value": "confirmed-v1"} if args[0].endswith(":openai:gpt-4o") else None

        with patch("core.ai_policy.db.fetchone", new=AsyncMock(side_effect=lookup)):
            self.assertTrue(await ai_policy.has_paid_model_consent(42, "openai", "gpt-4o"))
            self.assertFalse(await ai_policy.has_paid_model_consent(42, "openai", "gpt-4o-mini"))
            self.assertFalse(await ai_policy.has_paid_model_consent(42, "anthropic", "gpt-4o"))

    async def test_verified_free_model_needs_no_paid_consent(self):
        with patch("core.ai_policy.db.fetchone", new=AsyncMock()) as lookup:
            self.assertTrue(await ai_policy.model_allowed_for_user(42, "openrouter", "openrouter/free"))
            lookup.assert_not_awaited()

    async def test_conditional_free_model_requires_account_tier_attestation(self):
        with patch("core.ai_policy.db.fetchone", new=AsyncMock(return_value=None)):
            self.assertFalse(await ai_policy.model_allowed_for_user(42, "groq", "openai/gpt-oss-120b"))
        with patch("core.ai_policy.db.fetchone", new=AsyncMock(return_value={"value": "confirmed-v1"})):
            self.assertTrue(await ai_policy.model_allowed_for_user(42, "groq", "openai/gpt-oss-120b"))

    async def test_conditional_free_model_can_be_used_on_paid_tier_with_exact_consent(self):
        with patch("core.ai_policy.db.fetchone", new=AsyncMock(side_effect=[
            None, {"value": "confirmed-v1"},
        ])):
            self.assertTrue(await ai_policy.model_allowed_for_user(42, "groq", "openai/gpt-oss-120b"))

    async def test_unknown_model_requires_explicit_model_consent(self):
        with patch("core.ai_policy.db.fetchone", new=AsyncMock(return_value=None)):
            self.assertFalse(await ai_policy.model_allowed_for_user(42, "openai", "new-undocumented-model"))
        with patch("core.ai_policy.db.fetchone", new=AsyncMock(return_value={"value": "confirmed-v1"})):
            self.assertTrue(await ai_policy.model_allowed_for_user(42, "openai", "new-undocumented-model"))

    async def test_setting_and_revoking_paid_model_consent(self):
        with patch("core.ai_policy.db.execute", new=AsyncMock()) as execute:
            await ai_policy.set_paid_model_consent(42, "OpenAI", "gpt-4o", True)
            await ai_policy.set_paid_model_consent(42, "openai", "gpt-4o", False)
        self.assertEqual(execute.await_count, 2)
        self.assertIn("ai_paid_model_consent:v1:42:openai:gpt-4o", execute.await_args_list[0].args[1])
        self.assertEqual(execute.await_args_list[0].args[1][1], "confirmed-v1")
        self.assertIn("DELETE FROM meta", execute.await_args_list[1].args[0])

    async def test_paid_media_consent_is_service_and_provider_scoped(self):
        async def lookup(_sql, args):
            return {"value": "confirmed-v1"} if args[0].endswith(":image:replicate") else None

        with patch("core.ai_policy.db.fetchone", new=AsyncMock(side_effect=lookup)):
            self.assertTrue(await ai_policy.has_paid_media_consent(42, "image", "replicate"))
            self.assertFalse(await ai_policy.has_paid_media_consent(42, "voice", "replicate"))

    async def test_stale_conditional_free_attestation_can_always_be_revoked(self):
        with patch("core.ai_policy.models.free_tier_attestation", return_value=False), \
             patch("core.ai_policy.db.execute", new=AsyncMock()) as execute:
            await ai_policy.set_free_tier_attestation(42, "retired-provider", False)
            execute.assert_awaited_once()
            self.assertIn("DELETE FROM meta", execute.await_args.args[0])

    async def test_unverified_provider_cannot_receive_new_free_attestation(self):
        with patch("core.ai_policy.models.free_tier_attestation", return_value=False), \
             patch("core.ai_policy.db.execute", new=AsyncMock()) as execute:
            with self.assertRaises(ValueError):
                await ai_policy.set_free_tier_attestation(42, "unverified-provider", True)
            execute.assert_not_awaited()

    async def test_media_consent_rejects_invalid_service(self):
        with self.assertRaises(ValueError):
            await ai_policy.set_paid_media_consent(42, "video", "provider")


if __name__ == "__main__":
    unittest.main()
