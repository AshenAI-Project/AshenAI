"""Paid automatic provider failover must be separately opted into."""
import unittest
from unittest.mock import AsyncMock, patch

from core import gateway


class PaidAutoFailoverGatewayTests(unittest.IsolatedAsyncioTestCase):
    async def _run_chain(self, enabled):
        async def fake_stream(_session, provider, _model, _keys, _messages, **_kwargs):
            if provider == "primary":
                raise gateway.GatewayError("primary unavailable", 503)
            yield ("delta", "fallback response")

        routes = [
            {"provider": "primary", "model": "primary-paid", "key": "k1",
             "billing_mode": "paid", "consent_user_id": 42},
            {"provider": "fallback", "model": "fallback-paid", "key": "k2",
             "billing_mode": "paid", "consent_user_id": 42},
        ]
        with (
            patch("core.gateway.stream_chat", side_effect=fake_stream),
            patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)),
            patch("core.ai_policy.has_paid_auto_failover", new=AsyncMock(return_value=enabled)),
            patch("core.models.billing_label", return_value="PAID"),
        ):
            return [event async for event in gateway.stream_chat_chain(object(), routes, [])]

    async def test_paid_fallback_is_blocked_by_default(self):
        with self.assertRaises(gateway.GatewayError):
            await self._run_chain(False)

    async def test_paid_fallback_runs_after_explicit_opt_in_and_exact_model_consent(self):
        events = await self._run_chain(True)
        self.assertEqual(events, [("delta", "fallback response")])


if __name__ == "__main__":
    unittest.main()
