"""Paid automatic provider failover must be separately opted into."""
import unittest
from unittest.mock import AsyncMock, patch

from core import gateway


class PaidAutoFailoverGatewayTests(unittest.IsolatedAsyncioTestCase):
    async def _run_chain(self, enabled, *, billing_label="PAID", consent=True, attested=False):
        async def fake_stream(_session, provider, _model, _keys, _messages, **_kwargs):
            if provider == "primary":
                raise gateway.GatewayError("primary unavailable", 503)
            yield ("delta", "fallback response")

        routes = [
            {"provider": "primary", "model": "primary-model", "key": "k1",
             "billing_mode": "paid", "consent_user_id": 42},
            {"provider": "fallback", "model": "fallback-model", "key": "k2",
             "billing_mode": "paid", "consent_user_id": 42,
             "free_tier_attested": attested},
        ]
        with (
            patch("core.gateway.stream_chat", side_effect=fake_stream),
            patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=consent)),
            patch("core.ai_policy.has_paid_auto_failover", new=AsyncMock(return_value=enabled)),
            patch("core.ai_policy.has_free_tier_attestation", new=AsyncMock(return_value=attested)),
            patch("core.models.billing_label", return_value=billing_label),
        ):
            return [event async for event in gateway.stream_chat_chain(object(), routes, [])]

    async def test_paid_fallback_is_blocked_by_default(self):
        with self.assertRaises(gateway.GatewayError):
            await self._run_chain(False)

    async def test_paid_fallback_runs_after_explicit_opt_in_and_exact_model_consent(self):
        events = await self._run_chain(True)
        self.assertEqual(events, [("delta", "fallback response")])

    async def test_exact_model_consent_is_still_required_when_auto_failover_is_enabled(self):
        with self.assertRaises(gateway.GatewayError):
            await self._run_chain(True, consent=False)

    async def test_conditional_free_fallback_requires_opt_in_without_free_attestation(self):
        with self.assertRaises(gateway.GatewayError):
            await self._run_chain(False, billing_label="CONDITIONAL FREE", attested=False)
        events = await self._run_chain(True, billing_label="CONDITIONAL FREE", attested=False)
        self.assertEqual(events, [("delta", "fallback response")])

    async def test_attested_conditional_free_fallback_does_not_need_paid_opt_in(self):
        events = await self._run_chain(False, billing_label="CONDITIONAL FREE", attested=True)
        self.assertEqual(events, [("delta", "fallback response")])

    async def test_verified_free_fallback_does_not_need_paid_opt_in(self):
        events = await self._run_chain(False, billing_label="FREE")
        self.assertEqual(events, [("delta", "fallback response")])


if __name__ == "__main__":
    unittest.main()
