"""Executable protocol and security tests for AshenAI's OpenRouter OAuth API.

These tests exercise the current single-host Python implementation rather than
placeholder assertions about an earlier Worker implementation.
"""
import asyncio
import hashlib
import json
import os
import unittest
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse
from unittest.mock import AsyncMock, patch

from bot import openrouter_oauth
from aiohttp import web


class FakeResponse:
    status = 200

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def json(self, content_type=None):
        return {"key": "sk-or-test-credential", "user_id": "42"}


class FakeHttpSession:
    def __init__(self, **_kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    def post(self, *_args, **_kwargs):
        return FakeResponse()


class OpenRouterOAuthProtocolTests(unittest.TestCase):
    def test_bot_authorization_requires_configured_bearer_secret(self):
        request = SimpleNamespace(headers={"Authorization": "Bearer correct-secret"})
        with patch.object(openrouter_oauth.config, "GATEWAY_AUTH_SECRET", ""):
            self.assertFalse(openrouter_oauth._authorized(request))
        with patch.object(openrouter_oauth.config, "GATEWAY_AUTH_SECRET", "correct-secret"):
            self.assertTrue(openrouter_oauth._authorized(request))
            self.assertFalse(openrouter_oauth._authorized(
                SimpleNamespace(headers={"Authorization": "Bearer wrong-secret"})
            ))
            self.assertFalse(openrouter_oauth._authorized(
                SimpleNamespace(headers={"Authorization": "correct-secret"})
            ))

    def test_user_id_parser_rejects_invalid_and_out_of_range_ids(self):
        for raw in (None, "", "0", "-1", "1.5", "abc", "9" * 21):
            with self.subTest(raw=raw):
                self.assertIsNone(openrouter_oauth._user_id(raw))
        self.assertEqual(openrouter_oauth._user_id("42"), 42)
        self.assertEqual(
            openrouter_oauth._user_id("9223372036854775807"),
            9223372036854775807,
        )
        self.assertIsNone(openrouter_oauth._user_id("9223372036854775808"))

    def test_callback_url_requires_https(self):
        with patch.dict(os.environ, {
            "OPENROUTER_OAUTH_REDIRECT_URI": "http://insecure.example/callback",
            "PUBLIC_BASE_URL": "https://public.example",
        }, clear=False):
            with self.assertRaises(web.HTTPServiceUnavailable):
                openrouter_oauth._callback_url()
        with patch.dict(os.environ, {
            "OPENROUTER_OAUTH_REDIRECT_URI": "https://api.example/oauth/callback",
        }, clear=False):
            self.assertEqual(
                openrouter_oauth._callback_url(),
                "https://api.example/oauth/callback",
            )

    def test_callback_error_page_escapes_untrusted_message_and_disables_caching(self):
        response = openrouter_oauth._page("error", "<script>alert(1)</script>")
        self.assertIn("&lt;script&gt;", response.text)
        self.assertNotIn("<script>alert(1)</script>", response.text)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertIn("default-src 'none'", response.headers["Content-Security-Policy"])


class OpenRouterOAuthEndpointTests(unittest.IsolatedAsyncioTestCase):
    async def test_start_binds_state_to_user_and_uses_s256_pkce(self):
        request = SimpleNamespace(
            headers={"Authorization": "Bearer internal"},
            query={"userId": "42"},
        )
        with (
            patch.object(openrouter_oauth, "_authorized", return_value=True),
            patch.object(openrouter_oauth, "_callback_url", return_value="https://api.example/oauth/callback"),
            patch.object(openrouter_oauth.secrets, "token_urlsafe", side_effect=["random-state", "unused"]),
            patch.object(openrouter_oauth.secrets, "token_bytes", return_value=b"v" * 32),
            patch.object(openrouter_oauth.db, "execute", new=AsyncMock(return_value=1)) as execute,
            patch.object(openrouter_oauth.time, "time", return_value=1000),
        ):
            response = await openrouter_oauth.start(request)

        payload = json.loads(response.text)
        self.assertEqual(payload["state"], "random-state")
        self.assertEqual(payload["expiresIn"], 300)
        sql, params = execute.await_args_list[1].args
        self.assertIn("INSERT INTO openrouter_oauth_sessions", sql)
        self.assertEqual(params[0], hashlib.sha256(b"random-state").hexdigest())
        self.assertEqual(params[1], 42)
        self.assertEqual(params[3:], (1300,))
        query = parse_qs(urlparse(payload["authUrl"]).query)
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(query["state"], ["random-state"])
        self.assertEqual(query["callback_url"], ["https://api.example/oauth/callback"])

    async def test_start_rejects_invalid_user_and_unauthorized_caller(self):
        with patch.object(openrouter_oauth, "_authorized", return_value=False):
            with self.assertRaises(web.HTTPUnauthorized):
                await openrouter_oauth.start(SimpleNamespace(headers={}, query={"userId": "42"}))
        with patch.object(openrouter_oauth, "_authorized", return_value=True):
            with self.assertRaises(web.HTTPBadRequest):
                await openrouter_oauth.start(SimpleNamespace(headers={}, query={"userId": "0"}))

    async def test_callback_consumes_state_and_saves_only_encrypted_key(self):
        request = SimpleNamespace(query={"code": "auth-code", "state": "random-state"})
        state_row = {
            "user_id": 42,
            "verifier": "pkce-verifier",
            "expires_at": 2000,
            "used": 0,
            "completed_at": None,
        }
        with (
            patch.object(openrouter_oauth.db, "fetchone", new=AsyncMock(side_effect=[
                state_row, None, None,
            ])),
            patch.object(openrouter_oauth.credentials, "list_keys", new=AsyncMock(return_value=[])),
            patch.object(openrouter_oauth.db, "execute", new=AsyncMock(return_value=1)) as execute,
            patch.object(openrouter_oauth.aiohttp, "ClientSession", FakeHttpSession),
            patch.object(openrouter_oauth.aiohttp, "ClientTimeout", return_value=object()),
            patch.object(openrouter_oauth.time, "time", return_value=1000),
            patch.object(openrouter_oauth.vault, "encrypt", return_value=(b"ciphertext", b"nonce")) as encrypt,
        ):
            response = await openrouter_oauth.callback(request)

        self.assertEqual(response.content_type, "text/html")
        self.assertIn("Connected to AshenAI", response.text)
        encrypt.assert_called_once_with("sk-or-test-credential", 42, "openrouter")
        statements = [call.args for call in execute.await_args_list]
        self.assertEqual(len(statements), 5)
        credential_insert = next(call for call in statements if "INSERT INTO user_keys" in call[0])
        oauth_marker = next(call for call in statements if "INSERT INTO meta" in call[0])
        self.assertEqual(oauth_marker[1], ("openrouter_oauth:42", "1000"))
        self.assertEqual(credential_insert[1][0], 42)
        self.assertEqual(credential_insert[1][1], b"ciphertext")
        self.assertNotIn("sk-or-test-credential", str(credential_insert[1]))

    async def test_callback_preserves_legacy_byok_instead_of_overwriting_it(self):
        request = SimpleNamespace(query={"code": "auth-code", "state": "random-state"})
        state_row = {
            "user_id": 42,
            "verifier": "pkce-verifier",
            "expires_at": 2000,
            "used": 0,
            "completed_at": None,
        }
        with (
            patch.object(openrouter_oauth.db, "fetchone", new=AsyncMock(side_effect=[
                state_row, {"1": 1}, None,
            ])),
            patch.object(openrouter_oauth.db, "execute", new=AsyncMock(return_value=1)) as execute,
            patch.object(openrouter_oauth.aiohttp, "ClientSession") as client,
            patch.object(openrouter_oauth.time, "time", return_value=1000),
        ):
            response = await openrouter_oauth.callback(request)
        self.assertIn("existing key was left unchanged", response.text)
        client.assert_not_called()
        self.assertEqual(execute.await_count, 1)  # state is consumed, but no credential is changed

    async def test_callback_rejects_when_managed_key_limit_is_full(self):
        request = SimpleNamespace(query={"code": "auth-code", "state": "random-state"})
        state_row = {
            "user_id": 42,
            "verifier": "pkce-verifier",
            "expires_at": 2000,
            "used": 0,
            "completed_at": None,
        }
        with (
            patch.object(openrouter_oauth.db, "fetchone", new=AsyncMock(side_effect=[
                state_row, None, None,
            ])),
            patch.object(openrouter_oauth.credentials, "list_keys", new=AsyncMock(return_value=[
                {"id": "one"}, {"id": "two"}, {"id": "three"}, {"id": "four"}, {"id": "five"},
            ])),
            patch.object(openrouter_oauth.db, "execute", new=AsyncMock(return_value=1)) as execute,
            patch.object(openrouter_oauth.aiohttp, "ClientSession") as client,
            patch.object(openrouter_oauth.time, "time", return_value=1000),
        ):
            response = await openrouter_oauth.callback(request)
        self.assertIn("5 saved OpenRouter keys", response.text)
        client.assert_not_called()
        self.assertEqual(execute.await_count, 1)

    async def test_callback_rejects_replayed_state_before_network_exchange(self):
        request = SimpleNamespace(query={"code": "auth-code", "state": "random-state"})
        used_row = {
            "user_id": 42,
            "verifier": "pkce-verifier",
            "expires_at": 2000,
            "used": 1,
            "completed_at": 900,
        }
        with (
            patch.object(openrouter_oauth.db, "fetchone", new=AsyncMock(return_value=used_row)),
            patch.object(openrouter_oauth.db, "execute", new=AsyncMock()) as execute,
            patch.object(openrouter_oauth.aiohttp, "ClientSession") as client,
            patch.object(openrouter_oauth.time, "time", return_value=1000),
        ):
            response = await openrouter_oauth.callback(request)
        self.assertIn("already been used", response.text)
        execute.assert_not_awaited()
        client.assert_not_called()

    async def test_key_endpoint_returns_only_the_requested_users_credential(self):
        request = SimpleNamespace(
            headers={"Authorization": "Bearer internal"},
            query={"userId": "42"},
            method="GET",
        )
        with (
            patch.object(openrouter_oauth, "_authorized", return_value=True),
            patch.object(openrouter_oauth.credentials, "list_keys", new=AsyncMock(return_value=[
                {"key": "sk-or-personal", "id": "credential-1"},
            ])) as list_keys,
        ):
            response = await openrouter_oauth.key(request)

        self.assertEqual(json.loads(response.text), {
            "accessToken": "sk-or-personal", "provider": "openrouter", "userId": 42,
        })
        list_keys.assert_awaited_once_with(42, "openrouter")

    async def test_key_endpoint_deletes_credentials_and_clears_active_selection(self):
        request = SimpleNamespace(
            headers={"Authorization": "Bearer internal"},
            query={"userId": "42"},
            method="DELETE",
        )
        with (
            patch.object(openrouter_oauth, "_authorized", return_value=True),
            patch.object(openrouter_oauth.credentials, "remove_provider", new=AsyncMock(return_value=1)) as remove,
            patch.object(openrouter_oauth.db, "execute", new=AsyncMock(return_value=1)) as execute,
        ):
            response = await openrouter_oauth.key(request)

        self.assertEqual(json.loads(response.text), {"deleted": True})
        remove.assert_awaited_once_with(42, "openrouter")
        self.assertEqual(execute.await_count, 2)
        self.assertIn("UPDATE users", execute.await_args_list[0].args[0])
        self.assertIn("DELETE FROM openrouter_oauth_sessions", execute.await_args_list[1].args[0])

    async def test_key_endpoint_rejects_unsupported_methods(self):
        request = SimpleNamespace(
            headers={"Authorization": "Bearer internal"},
            query={"userId": "42"},
            method="POST",
        )
        with patch.object(openrouter_oauth, "_authorized", return_value=True):
            with self.assertRaises(web.HTTPMethodNotAllowed):
                await openrouter_oauth.key(request)

    async def test_key_endpoint_requires_internal_bearer_auth(self):
        request = SimpleNamespace(
            headers={"Authorization": "Bearer wrong"},
            query={"userId": "42"},
            method="GET",
        )
        with patch.object(openrouter_oauth, "_authorized", return_value=False):
            with self.assertRaises(web.HTTPUnauthorized):
                await openrouter_oauth.key(request)


if __name__ == "__main__":
    unittest.main()
