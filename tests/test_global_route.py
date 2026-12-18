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
        await global_route.set_limit("tokens", 100)

    async def asyncTearDown(self):
        db.close()
        self.config_patch.stop()
        self.temp.cleanup()

    async def test_request_reservations_stop_at_cap(self):
        results = await asyncio.gather(
            *(global_route.reserve_request(user_id) for user_id in (1, 2, 3, 4))
        )
        self.assertEqual(sum(1 for allowed, _ in results if allowed), 2)
        snapshot = await global_route.usage_snapshot()
        self.assertEqual(snapshot["requests"], 2)
        self.assertEqual(snapshot["request_limit"], 2)

    async def test_token_cap_counts_only_global_route_usage(self):
        now = global_route.utc_day_start() + 100
        await db.execute(
            "INSERT INTO usage(user_id,provider,model,input_tokens,output_tokens,status,request_source,created_at) "
            "VALUES(1,'openrouter','openrouter/free',20,30,'success','personal_openrouter',?)",
            (now,),
        )
        await db.execute(
            "INSERT INTO usage(user_id,provider,model,input_tokens,output_tokens,status,request_source,created_at) "
            "VALUES(2,'openrouter','openrouter/free',30,20,'success','global_free',?)",
            (now,),
        )
        snapshot = await global_route.usage_snapshot()
        self.assertEqual(snapshot["tokens"], 50)
        allowed, reason = await global_route.reserve_request(3, now=now)
        self.assertTrue(allowed)
        self.assertIsNone(reason)

    async def test_token_cap_blocks_global_request_but_not_personal_usage(self):
        now = global_route.utc_day_start() + 100
        await db.execute(
            "INSERT INTO usage(user_id,provider,model,input_tokens,output_tokens,status,request_source,created_at) "
            "VALUES(7,'openrouter','openrouter/free',70,40,'success','global_free',?)",
            (now,),
        )
        allowed, reason = await global_route.reserve_request(8, now=now)
        self.assertFalse(allowed)
        self.assertIn("token budget", reason)
        snapshot = await global_route.usage_snapshot(now)
        self.assertEqual(snapshot["requests"], 0)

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
            patch.object(global_route, "reserve_request", new=AsyncMock(return_value=(False, "cap reached"))),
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
