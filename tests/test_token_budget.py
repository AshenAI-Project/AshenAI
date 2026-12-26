"""Tests for conservative token estimates and output-budget enforcement."""
import unittest
from unittest.mock import AsyncMock, patch

from core import limits


class TokenBudgetTests(unittest.IsolatedAsyncioTestCase):
    def test_text_estimator_rounds_up_conservatively(self):
        self.assertEqual(limits.estimate_text_tokens("abcd"), 2)
        self.assertEqual(limits.estimate_text_tokens(""), 0)

    def test_unicode_estimator_does_not_divide_cjk_text_as_ascii(self):
        self.assertEqual(limits.estimate_text_tokens("你好"), 4)

    def test_message_estimator_counts_nested_text_only(self):
        self.assertEqual(
            limits.estimate_message_tokens([{"role": "user", "content": "abcdef"}]),
            2,
        )

    def test_estimated_usage_contains_input_and_output(self):
        self.assertEqual(
            limits.estimate_usage([{"content": "abcdef"}], "ghij"),
            {"input_tokens": 2, "output_tokens": 2},
        )

    def test_partial_provider_usage_is_filled_without_overwriting_reported_fields(self):
        self.assertEqual(
            limits.complete_usage({"input_tokens": 12}, [{"content": "abcdef"}], "ghij"),
            {"input_tokens": 12, "output_tokens": 2},
        )

    async def test_output_cap_is_bounded_by_configured_and_monthly_remaining(self):
        with (
            patch("core.limits.today", new=AsyncMock(return_value=(0, 100))),
            patch("core.limits.db.fetchone", new=AsyncMock(side_effect=[
                {"monthly_token_budget": 1000}, {"value": "512"},
            ])),
            patch("core.limits.month_tokens", new=AsyncMock(return_value=400)),
        ):
            cap = await limits.output_token_cap(42, [{"content": "x" * 300}])
        self.assertEqual(cap, 500)

    async def test_output_cap_stops_when_prompt_cannot_fit_remaining_budget(self):
        with (
            patch("core.limits.today", new=AsyncMock(return_value=(0, 990))),
            patch("core.limits.config.DAILY_TOKEN_CAP", 1000),
            patch("core.limits.db.fetchone", new=AsyncMock(side_effect=[
                {"monthly_token_budget": None}, {"value": "2048"},
            ])),
        ):
            cap = await limits.output_token_cap(42, [{"content": "x" * 60}])
        self.assertEqual(cap, 0)

    async def test_compare_budget_accounts_for_two_requests(self):
        with (
            patch("core.limits.today", new=AsyncMock(return_value=(0, 0))),
            patch("core.limits.db.fetchone", new=AsyncMock(side_effect=[
                {"monthly_token_budget": None}, {"value": "2048"},
            ])),
            patch("core.limits.config.DAILY_TOKEN_CAP", 100),
        ):
            cap = await limits.output_token_cap(42, [{"content": "x" * 90}], request_count=2)
        self.assertEqual(cap, 20)


if __name__ == "__main__":
    unittest.main()
