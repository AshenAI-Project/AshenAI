"""Tests for the operator-owned Discord shared free-route budget."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from core import config, db, gateway, global_route


class GlobalRouteBudgetTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp.name) / "ashen-test.db")
        db.close()
        self.config_patch = patch.object(config, "DB_PATH", self.db_path)
        self.config_patch.start()
        await db.init()
        await global_route.set_limit("requests", 2)
        await global_route.set_limit("tokens", 5000)

    async def asyncTearDown(self):
        db.close()
        self.config_patch.stop()
        self.temp.cleanup()

    async def test_request_reservations_stop_at_cap_under_concurrency(self):
        results = await asyncio.gather(
            *(global_route.reserve_request(user_id, []) for user_id in (1, 2, 3, 4))
        )
        self.assertEqual(sum(1 for allowed, _, _, _ in results if allowed), 2)
        snapshot = await global_route.usage_snapshot()
        self.assertEqual(snapshot["requests"], 2)
        self.assertEqual(snapshot["request_limit"], 2)
        self.assertEqual(snapshot["tokens"], 4098)

    async def test_token_reservation_is_atomic_and_personal_usage_is_excluded(self):
        await global_route.set_limit("tokens", 100)
        now = global_route.utc_day_start() + 100
        await db.execute(
            "INSERT INTO usage(user_id,provider,model,input_tokens,output_tokens,status,request_source,created_at) "
            "VALUES(1,'openrouter','openrouter/free',45,45,'success','personal_openrouter',?)",
            (now,),
        )
        allowed, reason, reservation_id, max_output = await global_route.reserve_request(
            2, [{"role": "user", "content": "hello"}], now=now
        )
        self.assertTrue(allowed)
        self.assertIsNone(reason)
        self.assertEqual(max_output, 91)
        snapshot = await global_route.usage_snapshot(now)
        self.assertEqual(snapshot["tokens"], 100)
        self.assertEqual(snapshot["reported_tokens"], 0)
        self.assertEqual(snapshot["reserved_tokens"], 100)

        await global_route.complete_request(reservation_id, (10, 20))
        settled = await global_route.usage_snapshot(now)
        self.assertEqual(settled["tokens"], 30)
        self.assertEqual(settled["reported_tokens"], 30)
        self.assertEqual(settled["reserved_tokens"], 0)

    async def test_token_budget_blocks_new_request_when_fully_reserved(self):
        await global_route.set_limit("tokens", 100)
        now = global_route.utc_day_start() + 100
        first = await global_route.reserve_request(7, [], now=now)
        self.assertTrue(first[0])
        second = await global_route.reserve_request(8, [], now=now)
        self.assertFalse(second[0])
        self.assertIn("token budget", second[1])
        snapshot = await global_route.usage_snapshot(now)
        self.assertEqual(snapshot["requests"], 1)
        self.assertEqual(snapshot["tokens"], 100)

    async def test_failure_before_output_settles_input_only(self):
        await global_route.set_limit("tokens", 100)
        now = global_route.utc_day_start() + 100
        allowed, _, reservation_id, _ = await global_route.reserve_request(
            5, [{"role": "user", "content": "hello"}], now=now
        )
        self.assertTrue(allowed)
        await global_route.complete_request(
            reservation_id, None, emitted=False, completed=False
        )
        snapshot = await global_route.usage_snapshot(now)
        self.assertEqual(snapshot["tokens"], 9)
        self.assertEqual(snapshot["reported_tokens"], 0)
        self.assertEqual(snapshot["estimated_tokens"], 9)

    async def test_limits_persist_and_reject_invalid_values(self):
        self.assertEqual(await global_route.set_limit("requests", 25), 25)
        self.assertEqual((await global_route.get_limits())["requests"], 25)
        with self.assertRaises(ValueError):
            await global_route.set_limit("tokens", 0)


class GlobalRouteGatewayGuardTests(unittest.IsolatedAsyncioTestCase):
    async def test_global_route_is_reserved_before_provider_request(self):
        calls = []

        async def fake_stream(*args, **kwargs):
            calls.append((args, kwargs))
            yield ("delta", "should not be sent")

        with (
            patch.object(global_route, "reserve_request", new=AsyncMock(return_value=(False, "cap reached", None, 0))),
            patch.object(gateway, "stream_chat", new=fake_stream),
        ):
            with self.assertRaises(gateway.GatewayError) as caught:
                _ = [event async for event in gateway.stream_chat_chain(
                    None,
                    [{
                        "provider": "openrouter", "model": "openrouter/free",
                        "keys": ["operator-key"], "billing_mode": "free",
                        "request_source": "global_free", "user_id": 42,
                    }],
                    [{"role": "user", "content": "hello"}],
                    {},
                )]
        self.assertEqual(caught.exception.status, 429)
        self.assertEqual(calls, [])

    async def test_global_route_passes_reserved_output_ceiling_and_settles_usage(self):
        async def fake_stream(*args, **kwargs):
            self.assertEqual(kwargs["max_tokens"], 42)
            yield ("delta", "answer")
            yield ("usage", (8, 12))

        complete = AsyncMock()
        with (
            patch.object(global_route, "reserve_request", new=AsyncMock(return_value=(True, None, "reservation-1", 42))),
            patch.object(global_route, "complete_request", new=complete),
            patch.object(gateway, "stream_chat", new=fake_stream),
        ):
            events = [event async for event in gateway.stream_chat_chain(
                None,
                [{
                    "provider": "openrouter", "model": "openrouter/free",
                    "keys": ["operator-key"], "billing_mode": "free",
                    "request_source": "global_free", "user_id": 42,
                }],
                [{"role": "user", "content": "hello"}],
                {},
            )]
        self.assertEqual(events[0], ("delta", "answer"))
        complete.assert_awaited_once_with(
            "reservation-1", (8, 12), emitted=True, completed=True
        )

    async def test_global_route_concurrency_gate_bounds_upstream_calls(self):
        active = 0
        peak = 0
        sequence = 0

        async def reserve(user_id, messages):
            nonlocal sequence
            sequence += 1
            return True, None, f"reservation-{sequence}", 32

        async def fake_stream(*_args, **_kwargs):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            try:
                await asyncio.sleep(0.01)
                yield ("delta", "ok")
                yield ("usage", (2, 3))
            finally:
                active -= 1

        complete = AsyncMock()
        with (
            patch.object(gateway, "_GLOBAL_ROUTE_SEMAPHORE", asyncio.Semaphore(2)),
            patch.object(global_route, "reserve_request", new=AsyncMock(side_effect=reserve)),
            patch.object(global_route, "complete_request", new=complete),
            patch.object(gateway, "stream_chat", new=fake_stream),
        ):
            async def invoke(user_id):
                route = {
                    "provider": "openrouter", "model": "openrouter/free",
                    "keys": ["operator-key"], "billing_mode": "free",
                    "request_source": "global_free", "user_id": user_id,
                }
                return [
                    event async for event in gateway.stream_chat_chain(
                        None, [route], [{"role": "user", "content": "hello"}], {}
                    )
                ]

            results = await asyncio.gather(*(invoke(uid) for uid in range(8)))

        self.assertEqual(len(results), 8)
        self.assertEqual(peak, 2)
        self.assertEqual(complete.await_count, 8)

    async def test_personal_byok_route_does_not_reserve_global_budget(self):
        async def fake_stream(*args, **kwargs):
            yield ("delta", "personal")
            yield ("usage", (2, 3))

        reserve = AsyncMock()
        with (
            patch.object(global_route, "reserve_request", new=reserve),
            patch.object(gateway, "stream_chat", new=fake_stream),
        ):
            events = [event async for event in gateway.stream_chat_chain(
                None,
                [{
                    "provider": "openrouter", "model": "openrouter/free",
                    "keys": ["personal-key"], "billing_mode": "free",
                    "request_source": "personal_openrouter", "user_id": 42,
                }],
                [{"role": "user", "content": "hello"}],
                {},
            )]
        reserve.assert_not_awaited()
        self.assertEqual(events[0], ("delta", "personal"))


if __name__ == "__main__":
    unittest.main()
