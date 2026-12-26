"""Tests for conservative token estimates and output-budget enforcement."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from core import config, db, limits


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



class PersonalBudgetReservationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp.name) / "ashen-budget-test.db")
        db.close()
        # Each IsolatedAsyncioTestCase owns a fresh event loop; do not reuse
        # the module-level asyncio lock after a previous test loop has closed.
        db._lock = asyncio.Lock()
        self.config_patch = patch.object(config, "DB_PATH", self.db_path)
        self.config_patch.start()
        await db.init()
        self.daily_requests_patch = patch.object(config, "DAILY_REQUEST_CAP", 2)
        self.daily_tokens_patch = patch.object(config, "DAILY_TOKEN_CAP", 10000)
        self.daily_requests_patch.start()
        self.daily_tokens_patch.start()

    async def asyncTearDown(self):
        db.close()
        self.daily_requests_patch.stop()
        self.daily_tokens_patch.stop()
        self.config_patch.stop()
        self.temp.cleanup()

    async def test_concurrent_reservations_cannot_oversubscribe_request_cap(self):
        results = await asyncio.gather(*(
            limits.reserve_personal_budget(uid, [{"role": "user", "content": "hello"}])
            for uid in (42, 42, 42, 42)
        ))
        self.assertEqual(sum(1 for cap, reservation in results if cap > 0 and reservation), 2)
        row = await db.fetchone(
            "SELECT COUNT(*) AS n FROM personal_budget_reservations WHERE user_id=42"
        )
        self.assertEqual(row["n"], 2)

    async def test_settlement_inserts_usage_and_releases_reservation_atomically(self):
        cap, reservation = await limits.reserve_personal_budget(
            42, [{"role": "user", "content": "hello"}]
        )
        self.assertGreater(cap, 0)
        await db.settle_personal_budget(reservation, [{
            "user_id": 42, "provider": "openrouter", "model": "test",
            "input_tokens": 10, "output_tokens": 20, "status": "success",
            "request_source": "personal_openrouter",
        }])
        usage = await db.fetchone(
            "SELECT COUNT(*) AS n, SUM(input_tokens+output_tokens) AS t FROM usage WHERE user_id=42"
        )
        pending = await db.fetchone(
            "SELECT COUNT(*) AS n FROM personal_budget_reservations WHERE reservation_id=?",
            (reservation,),
        )
        self.assertEqual(usage["n"], 1)
        self.assertEqual(usage["t"], 30)
        self.assertEqual(pending["n"], 0)
        # Settlement is idempotent: the same reservation cannot double-insert.
        self.assertFalse(await db.settle_personal_budget(reservation, []))
        usage_after = await db.fetchone("SELECT COUNT(*) AS n FROM usage WHERE user_id=42")
        self.assertEqual(usage_after["n"], 1)

    async def test_missing_provider_usage_charges_the_reserved_ceiling(self):
        self.daily_tokens_patch.stop()
        self.daily_tokens_patch = patch.object(config, "DAILY_TOKEN_CAP", 500)
        self.daily_tokens_patch.start()
        cap, reservation = await limits.reserve_personal_budget(
            42, [{"role": "user", "content": "hello"}]
        )
        self.assertGreater(cap, 0)
        row = await db.fetchone(
            "SELECT reserved_tokens FROM personal_budget_reservations WHERE reservation_id=?",
            (reservation,),
        )
        await db.settle_personal_budget(reservation, [{
            "user_id": 42, "provider": "test", "model": "test",
            "input_tokens": None, "output_tokens": None, "status": "failed",
        }])
        usage = await db.fetchone(
            "SELECT COALESCE(SUM(input_tokens+output_tokens),0) AS t FROM usage WHERE user_id=42"
        )
        self.assertEqual(usage["t"], row["reserved_tokens"])
        blocked, next_reservation = await limits.reserve_personal_budget(
            42, [{"role": "user", "content": "hello"}]
        )
        self.assertEqual(blocked, 0)
        self.assertIsNone(next_reservation)


if __name__ == "__main__":
    unittest.main()
