"""Tests for the shared consent-aware provider candidate resolver."""
import unittest
from unittest.mock import AsyncMock, patch

from core import models, routing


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
            "core.ai_policy.model_allowed_for_user",
            new=AsyncMock(side_effect=is_allowed),
        ), patch(
            "core.models.catalog",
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

    async def test_missing_primary_is_rejected(self):
        with patch(
            "core.ai_policy.model_allowed_for_user",
            new=AsyncMock(),
        ) as allowed:
            result = await routing.authorized_model_candidates(
                42, "", "gpt-4o", {"groq"}, []
            )
        self.assertEqual(result, [])
        allowed.assert_not_awaited()

    def test_discovery_capabilities_are_conservative_and_parse_context(self):
        snapshot = {
            "providers": {
                "groq": {
                    "adapter_id": "groq",
                    "models": [
                        {"id": "qwen/qwen3.8-27b", "modality": "Text + Image", "context": "131K"},
                        {"id": "openai/gpt-oss-120b", "modality": "Text", "context": "131K"},
                    ],
                }
            }
        }
        with patch("core.provider_intelligence.snapshot", return_value=snapshot):
            vision = models.model_capabilities("groq", "qwen/qwen3.8-27b")
            text_only = models.model_capabilities("groq", "openai/gpt-oss-120b")
        self.assertTrue(vision["vision_input"])
        self.assertEqual(vision["context_window_tokens"], 131 * 1024)
        self.assertFalse(text_only["vision_input"])
        self.assertIsNone(vision["tool_calling"])
        self.assertTrue(models.model_supports_capabilities(
            "groq", "qwen/qwen3.8-27b", {"vision_input"}
        ))
        self.assertFalse(models.model_supports_capabilities(
            "groq", "openai/gpt-oss-120b", {"vision_input"}
        ))
        self.assertIsNone(models._context_tokens("9" * 1000 + "G"))

    def test_task_hint_detection_and_stable_model_ranking(self):
        self.assertEqual(models.infer_task_hint("Please debug this Python function"), "coding")
        self.assertEqual(models.infer_task_hint("Prove the claim and reason step by step"), "reasoning")
        self.assertEqual(models.infer_task_hint("x" * 20000), "long_context")
        self.assertEqual(
            models.rank_models_for_task(
                "mistral",
                ["mistral-large-latest", "codestral-latest", "mistral-small-latest"],
                "coding",
            ),
            ["codestral-latest", "mistral-large-latest", "mistral-small-latest"],
        )

    async def test_task_hint_ranks_same_provider_fallbacks(self):
        with patch(
            "core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)
        ), patch(
            "core.models.catalog",
            return_value=["mistral-large-latest", "codestral-latest", "mistral-small-latest"],
        ):
            result = await routing.authorized_model_candidates(
                42, "mistral", "mistral-large-latest", {"mistral"},
                task_hint="coding",
            )
        self.assertEqual(result, [
            ("mistral", "mistral-large-latest"),
            ("mistral", "codestral-latest"),
            ("mistral", "mistral-small-latest"),
        ])

    async def test_long_context_fallbacks_require_documented_context_window(self):
        sizes = {
            "primary-model": None,
            "long-model": 64 * 1024,
            "short-model": 16 * 1024,
            "unknown-model": None,
        }
        with patch(
            "core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)
        ), patch(
            "core.models.catalog",
            return_value=["primary-model", "long-model", "short-model", "unknown-model"],
        ), patch(
            "core.models.model_capabilities",
            side_effect=lambda provider, model: {"context_window_tokens": sizes[model]},
        ):
            result = await routing.authorized_model_candidates(
                42, "openai", "primary-model", {"openai"},
                task_hint="long_context",
            )
        self.assertEqual(result, [
            ("openai", "primary-model"),
            ("openai", "long-model"),
        ])

    async def test_required_capability_filters_only_known_compatible_fallbacks(self):
        with patch(
            "core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)
        ), patch(
            "core.models.catalog",
            return_value=["primary-model", "vision-model", "text-model"],
        ), patch(
            "core.models.model_supports_capabilities",
            side_effect=lambda provider, model, required: model == "vision-model",
        ):
            result = await routing.authorized_model_candidates(
                42, "openai", "primary-model", {"openai"},
                required_capabilities={"vision_input"},
            )
        self.assertEqual(result, [
            ("openai", "primary-model"),
            ("openai", "vision-model"),
        ])

    async def test_unconsented_primary_stops_fallback_construction(self):
        with patch(
            "core.ai_policy.model_allowed_for_user",
            new=AsyncMock(return_value=False),
        ) as allowed:
            result = await routing.authorized_model_candidates(
                42, "openai", "gpt-4o", {"openai", "groq"}, ["groq"]
            )
        self.assertEqual(result, [])
        allowed.assert_awaited_once_with(42, "openai", "gpt-4o")


if __name__ == "__main__":
    unittest.main()
