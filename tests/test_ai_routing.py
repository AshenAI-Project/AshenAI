"""Tests for the shared consent-aware provider candidate resolver."""
import unittest
from unittest.mock import AsyncMock, patch

from core import routing


class AuthorizedModelCandidateTests(unittest.IsolatedAsyncioTestCase):
    async def test_candidates_share_order_and_exact_consent_across_surfaces(self):
        allowed = {
            ("openai", "gpt-4o"),
            ("openai", "gpt-4.1"),
            ("groq", "qwen-free"),
            ("anthropic", "claude-sonnet"),
        }

        async def is_allowed(_user_id, provider, model):
            return (provider, model) in allowed

        catalogs = {
            "openai": ["gpt-4o", "gpt-4o-mini", "gpt-4.1", "gpt-4.1-mini"],
            "groq": ["qwen-free", "llama-paid"],
            "anthropic": ["claude-sonnet"],
        }
        with patch(
            "core.routing.ai_policy.model_allowed_for_user",
            new=AsyncMock(side_effect=is_allowed),
        ), patch(
            "core.routing.models.catalog",
            side_effect=lambda provider: catalogs.get(provider, []),
        ):
            result = await routing.authorized_model_candidates(
                42, "openai", "gpt-4o",
                {"openai", "groq", "anthropic"},
                ["groq", "unknown", "groq"],
                per_provider_limit=2,
            )

        self.assertEqual(result, [
            ("openai", "gpt-4o"),
            ("openai", "gpt-4.1"),
            ("groq", "qwen-free"),
            ("anthropic", "claude-sonnet"),
        ])

    async def test_unconfigured_primary_is_rejected(self):
        with patch(
            "core.routing.ai_policy.model_allowed_for_user",
            new=AsyncMock(),
        ) as allowed:
            result = await routing.authorized_model_candidates(
                42, "openai", "gpt-4o", {"groq"}, []
            )
        self.assertEqual(result, [])
        allowed.assert_not_awaited()

    async def test_unconsented_primary_stops_fallback_construction(self):
        with patch(
            "core.routing.ai_policy.model_allowed_for_user",
            new=AsyncMock(return_value=False),
        ) as allowed:
            result = await routing.authorized_model_candidates(
                42, "openai", "gpt-4o", {"openai", "groq"}, ["groq"]
            )
        self.assertEqual(result, [])
        allowed.assert_awaited_once_with(42, "openai", "gpt-4o")


if __name__ == "__main__":
    unittest.main()
