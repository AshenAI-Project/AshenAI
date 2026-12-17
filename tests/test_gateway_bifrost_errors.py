"""Regression tests for Bifrost governance errors versus upstream provider auth errors."""

import asyncio
import json
import unittest
from unittest.mock import patch

from core import gateway
from core.gateway import _bifrost_error_type, _explain, _is_bifrost_error


class FakeResponse:
    def __init__(self, body: str, status: int = 403):
        self.body = body
        self.status = status

    async def text(self):
        return self.body

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return False


class FakeSession:
    def __init__(self, response: FakeResponse):
        self.response = response

    def post(self, *args, **kwargs):
        return self.response


def model_blocked_body(provider: str = "openrouter") -> str:
    """Build a long Bifrost governance response like the production 403."""
    return json.dumps(
        {
            "type": "model_blocked",
            "is_bifrost_error": False,
            "status_code": 403,
            "error": {
                "message": (
                    "Model 'openrouter/free' is not allowed for virtual key "
                    "'ashenai-runtime'"
                )
            },
            "extra_fields": {
                "routing_info": {},
                "provider": provider,
                "original_model_requested": "openrouter/free",
                "resolved_model_used": "openrouter/free",
                "diagnostic_context": "x" * 500,
            },
        }
    )


class BifrostErrorClassificationTests(unittest.TestCase):
    def test_nested_provider_blocked_is_bifrost_error(self):
        body = '{"error":{"type":"provider_blocked","message":"provider not allowed"}}'
        self.assertEqual(_bifrost_error_type(body), "provider_blocked")
        self.assertTrue(_is_bifrost_error(body))
        self.assertIn("virtual key", _explain(403, "openrouter", body).lower())
        self.assertIn("may be valid", _explain(403, "openrouter", body).lower())

    def test_top_level_invalid_virtual_key_is_bifrost_error(self):
        body = '{"type":"invalid_virtual_key","message":"invalid key"}'
        self.assertEqual(_bifrost_error_type(body), "invalid_virtual_key")
        self.assertTrue(_is_bifrost_error(body))
        self.assertIn("runtime virtual key", _explain(401, "openrouter", body).lower())

    def test_actual_model_blocked_response_survives_300_character_log_truncation(self):
        body = model_blocked_body()
        self.assertGreater(len(body), 300)
        # This is why classifying the log preview instead of the full body failed.
        with self.assertRaises(json.JSONDecodeError):
            json.loads(body[:300])

        self.assertEqual(_bifrost_error_type(body), "model_blocked")
        self.assertTrue(_is_bifrost_error(body))
        message = _explain(403, "openrouter", body)
        self.assertIn("Bifrost gateway denied access", message)
        self.assertIn("Your provider key may be valid", message)
        self.assertNotIn("OpenRouter rejected", message)

    def test_openai_compatible_stream_classifies_full_body_before_truncating_logs(self):
        body = model_blocked_body()
        session = FakeSession(FakeResponse(body))

        async def run():
            with (
                patch.object(gateway.config, "OPENROUTER_FREE_ONLY", False),
                patch.object(gateway.config, "BIFROST_URL", ""),
                patch.object(
                    gateway.models, "free_candidates", return_value=["openrouter/free"]
                ),
            ):
                with self.assertRaises(gateway.GatewayError) as caught:
                    async for _ in gateway.stream_chat(
                        session, "openrouter", "openrouter/free", "provider-secret", []
                    ):
                        pass
                return caught.exception.user_message

        message = asyncio.run(run())
        self.assertIn("Bifrost gateway denied access", message)
        self.assertNotIn("OpenRouter rejected", message)

    def test_anthropic_stream_classifies_full_bifrost_body_before_truncating_logs(self):
        body = model_blocked_body("anthropic")
        session = FakeSession(FakeResponse(body))

        async def run():
            with patch.object(gateway.config, "BIFROST_URL", ""):
                with self.assertRaises(gateway.GatewayError) as caught:
                    async for _ in gateway.stream_chat(
                        session, "anthropic", "claude-sonnet-4-6", "provider-secret",
                        [{"role": "user", "content": "hello"}],
                    ):
                        pass
                return caught.exception.user_message

        message = asyncio.run(run())
        self.assertIn("Bifrost gateway denied access", message)
        self.assertNotIn("rejected the credential", message)

    def test_real_openrouter_403_keeps_oauth_guidance(self):
        body = '{"error":{"message":"invalid token","code":401}}'
        self.assertFalse(_is_bifrost_error(body))
        self.assertIn("OpenRouter rejected", _explain(403, "openrouter", body))

    def test_unknown_json_is_not_misclassified(self):
        body = '{"type":"some_other_error"}'
        self.assertFalse(_is_bifrost_error(body))
        self.assertIsNone(_bifrost_error_type(body))


if __name__ == "__main__":
    unittest.main()
