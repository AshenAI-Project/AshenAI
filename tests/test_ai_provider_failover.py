"""Tests for the per-user free-provider gateway chain."""
import unittest
from unittest.mock import AsyncMock, patch

import aiohttp

from core import gateway, models
from bot import chat


class ProviderCatalogTests(unittest.TestCase):
    def test_conditional_free_catalog_requires_user_attestation(self):
        self.assertTrue(models.free_models("openrouter"))
        self.assertTrue(models.free_models("groq"))
        self.assertTrue(models.free_models("sambanova"))
        self.assertTrue(models.free_tier_attestation("groq"))
        self.assertTrue(models.free_tier_attestation("sambanova"))
        self.assertFalse(models.free_models("gemini"))

    def test_paid_models_are_not_marked_as_free_for_free_tier_providers(self):
        self.assertFalse(models.is_free_model("groq", "llama-3.3-70b-versatile"))
        self.assertTrue(models.is_free_model("groq", "openai/gpt-oss-120b"))
        self.assertFalse(models.is_free_model("gemini", "gemini-3.5-flash-lite"))
        self.assertTrue(models.is_free_model("sambanova", "gpt-oss-120b"))
        self.assertFalse(models.is_free_model("cloudflare", "@cf/zai-org/glm-4.7-flash"))
        self.assertFalse(models.is_free_model("cloudflare", "@cf/meta/llama-3.2-1b-instruct"))
        self.assertIsNone(models.default_free_model("cloudflare"))

    def test_model_billing_labels_are_conservative(self):
        self.assertEqual(models.billing_label("openrouter", "openrouter/free"), "FREE")
        self.assertEqual(models.billing_label("groq", "openai/gpt-oss-120b"), "CONDITIONAL FREE")
        self.assertEqual(models.billing_label("openai", "gpt-4o"), "UNVERIFIED")
        self.assertEqual(models.billing_label("", ""), "UNVERIFIED")

    def test_cloudflare_target_requires_account_id_and_token(self):
        url, model, headers = gateway._openai_target(
            "cloudflare", "@cf/zai-org/glm-4.7-flash", "a" * 32 + "|secret-token"
        )
        self.assertEqual(
            url,
            "https://api.cloudflare.com/client/v4/accounts/" + "a" * 32 + "/ai/v1/chat/completions",
        )
        self.assertEqual(model, "@cf/zai-org/glm-4.7-flash")
        self.assertEqual(headers["Authorization"], "Bearer secret-token")

    def test_cloudflare_rejects_malformed_credential(self):
        with self.assertRaises(gateway.GatewayError):
            gateway._openai_target("cloudflare", "@cf/openai/gpt-oss-20b", "missing-separator")

    def test_cloudflare_credential_parts_are_redacted(self):
        result = gateway._redact(
            "account123 secret-token",
            "account123|secret-token",
        )
        self.assertNotIn("account123", result)
        self.assertNotIn("secret-token", result)


class RouteFallbackNoticeTests(unittest.TestCase):
    def test_successful_fallback_explains_previous_route_failure(self):
        state = {
            "provider": "gemini",
            "model": "gemini-free-model",
            "last_failure": {
                "provider": "groq",
                "model": "groq-free-model",
                "status": 429,
            },
        }
        with patch("bot.chat.provider_branding.provider_label", return_value="Groq"):
            notice = chat._route_fallback_notice(state)
        self.assertIn("Automatic fallback", notice)
        self.assertIn("Groq / groq-free-model", notice)
        self.assertIn("rate limit or quota", notice)
        self.assertIn("/setup", notice)

    def test_no_notice_when_selected_route_did_not_change(self):
        state = {
            "provider": "groq",
            "model": "same-model",
            "last_failure": {
                "provider": "groq",
                "model": "same-model",
                "status": 429,
            },
        }
        self.assertEqual(chat._route_fallback_notice(state), "")

    def test_no_notice_without_a_structured_failure(self):
        self.assertEqual(chat._route_fallback_notice({}), "")


class ProviderChainTests(unittest.IsolatedAsyncioTestCase):
    async def test_paid_mode_quota_failure_switches_to_next_configured_provider(self):
        async def fake_stream(session, provider, model, keys, messages, billing_mode="free"):
            if provider == "groq":
                raise gateway.GatewayError("quota exhausted", 429)
            yield ("delta", "hello")
            yield ("usage", (3, 1))

        route_state = {}
        routes = [
            {"provider": "groq", "model": "openai/gpt-oss-120b", "keys": ["groq-key"], "billing_mode": "paid"},
            {"provider": "gemini", "model": "gemini-3.5-flash-lite", "keys": ["gemini-key"], "billing_mode": "paid"},
        ]
        with patch("core.gateway.stream_chat", side_effect=fake_stream):
            events = [
                event async for event in gateway.stream_chat_chain(
                    None, routes, [{"role": "user", "content": "hi"}], route_state
                )
            ]
        self.assertEqual(events[0], ("delta", "hello"))
        self.assertEqual(route_state, {
            "provider": "gemini",
            "model": "gemini-3.5-flash-lite",
            "request_source": "personal_byok",
            "last_failure": {
                "provider": "groq",
                "model": "openai/gpt-oss-120b",
                "status": 429,
                "kind": "rate_limited",
            },
        })

    async def test_free_chain_skips_account_tier_dependent_providers(self):
        calls = []

        async def fake_stream(session, provider, model, keys, messages, billing_mode="free"):
            calls.append((provider, model, billing_mode))
            yield ("delta", "safe OpenRouter free response")

        routes = [
            {"provider": "groq", "model": "openai/gpt-oss-120b", "keys": ["groq-key"]},
            {"provider": "gemini", "model": "gemini-3.5-flash-lite", "keys": ["gemini-key"]},
            {"provider": "sambanova", "model": "gpt-oss-120b", "keys": ["sambanova-key"]},
            {"provider": "openrouter", "model": "openrouter/free", "keys": ["openrouter-key"]},
        ]
        with patch("core.gateway.stream_chat", side_effect=fake_stream):
            events = [
                event async for event in gateway.stream_chat_chain(
                    None, routes, [{"role": "user", "content": "hi"}], {}
                )
            ]
        self.assertEqual(calls, [("openrouter", "openrouter/free", "free")])
        self.assertEqual(events[0], ("delta", "safe OpenRouter free response"))

    async def test_does_not_switch_after_output_has_started(self):
        async def fake_stream(session, provider, model, keys, messages, billing_mode="free"):
            yield ("delta", "partial")
            raise gateway.GatewayError("stream interrupted", 429)

        routes = [
            {"provider": "groq", "model": "openai/gpt-oss-120b", "keys": ["groq-key"], "billing_mode": "paid"},
            {"provider": "gemini", "model": "gemini-3.5-flash-lite", "keys": ["gemini-key"], "billing_mode": "paid"},
        ]
        with patch("core.gateway.stream_chat", side_effect=fake_stream) as mocked:
            with self.assertRaises(gateway.GatewayError):
                _ = [
                    event async for event in gateway.stream_chat_chain(
                        None, routes, [{"role": "user", "content": "hi"}], {}
                    )
                ]
        self.assertEqual(mocked.call_count, 1)


    async def test_does_not_retry_second_key_after_network_error_following_partial_delta(self):
        calls = []

        async def fake_impl(session, provider, model, api_key, messages, billing_mode="free"):
            calls.append(api_key)
            if api_key == "first-key":
                yield ("delta", "partial")
                raise aiohttp.ClientError("connection reset")
            yield ("delta", "duplicate response")

        with patch("core.gateway._check_circuit"), patch("core.gateway._record_health"), \
             patch("core.gateway._stream_chat_impl", new=fake_impl):
            events = []
            with self.assertRaises(gateway.GatewayError) as caught:
                async for event in gateway.stream_chat(
                    None, "groq", "openai/gpt-oss-120b",
                    ["first-key", "second-key"],
                    [{"role": "user", "content": "hello"}],
                    billing_mode="paid",
                ):
                    events.append(event)

        self.assertEqual(events, [("delta", "partial")])
        self.assertEqual(calls, ["first-key"])
        self.assertIn("did not switch credentials", caught.exception.user_message)


    async def test_explicit_missing_model_fails_over_to_next_authorized_route(self):
        calls = []

        async def fake_stream(session, provider, model, keys, messages, billing_mode="free"):
            calls.append((provider, model))
            if provider == "openai":
                raise gateway.GatewayError("model not found: retired-model", 404)
            yield ("delta", "alternate model response")

        routes = [
            {"provider": "openai", "model": "retired-model", "keys": ["openai-key"], "billing_mode": "paid"},
            {"provider": "groq", "model": "authorized-model", "keys": ["groq-key"], "billing_mode": "paid"},
        ]
        with patch("core.gateway.stream_chat", side_effect=fake_stream):
            events = [
                event async for event in gateway.stream_chat_chain(
                    None, routes, [{"role": "user", "content": "hi"}], {}
                )
            ]
        self.assertEqual(calls, [("openai", "retired-model"), ("groq", "authorized-model")])
        self.assertEqual(events, [("delta", "alternate model response")])



class ConfiguredModelFallbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_same_provider_fallback_includes_only_consent_authorized_models(self):
        with (
            patch.object(chat.db, "fetchone", new=AsyncMock(return_value=None)),
            patch.object(chat.db, "fetchall", new=AsyncMock(return_value=[{"provider": "openai"}])),
            patch.object(chat, "has_oauth_marker", new=AsyncMock(return_value=False)),
            patch.object(chat, "load_keys", new=AsyncMock(return_value=["openai-key"])),
            patch("core.models.catalog", return_value=["primary-model", "authorized-alt", "paid-unapproved"]),
            patch("core.models.free_tier_attestation", return_value=None),
            patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(
                side_effect=lambda user_id, provider, model: model in {"primary-model", "authorized-alt"}
            )),
        ):
            routes = await chat.configured_provider_fallbacks(42, "openai", "primary-model")
        self.assertEqual(len(routes), 1)
        self.assertEqual(routes[0]["provider"], "openai")
        self.assertEqual(routes[0]["model"], "authorized-alt")
        self.assertEqual(routes[0]["keys"], ["openai-key"])
        self.assertEqual(routes[0]["billing_mode"], "paid")



if __name__ == "__main__":
    unittest.main()
