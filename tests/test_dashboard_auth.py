"""Focused security tests for the Discord dashboard authentication helpers."""
import base64
import hashlib
import os
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from types import SimpleNamespace

from aiohttp import web

from bot import dashboard_auth


class DashboardAuthHelperTests(unittest.TestCase):
    def test_manage_guild_permission_filter(self):
        self.assertTrue(dashboard_auth._can_manage_guild(1 << 5))
        self.assertTrue(dashboard_auth._can_manage_guild(1 << 3))
        self.assertFalse(dashboard_auth._can_manage_guild(1 << 10))
        self.assertFalse(dashboard_auth._can_manage_guild("invalid"))

    def test_session_token_is_stored_as_sha256_digest(self):
        raw = "random-session-token"
        digest = dashboard_auth._digest(raw)
        self.assertEqual(digest, hashlib.sha256(raw.encode()).hexdigest())
        self.assertNotEqual(digest, raw)
        self.assertEqual(len(digest), 64)

    def test_cookie_defaults_are_secure_and_host_scoped(self):
        cookie = dashboard_auth._cookie_kwargs(600)
        self.assertTrue(cookie["httponly"])
        self.assertTrue(cookie["secure"])
        self.assertEqual(cookie["samesite"], "None")
        self.assertEqual(cookie["path"], "/")
        self.assertEqual(cookie["max_age"], 600)

    def test_pkce_challenge_encoding_is_url_safe_without_padding(self):
        encoded = dashboard_auth._b64url(hashlib.sha256(b"verifier").digest())
        self.assertNotIn("=", encoded)
        self.assertEqual(
            base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)),
            hashlib.sha256(b"verifier").digest(),
        )

    def test_oauth_requires_https_public_api_and_callback(self):
        with patch.object(dashboard_auth.config, "DISCORD_CLIENT_ID", "app-id"), patch.object(
            dashboard_auth.config, "DISCORD_CLIENT_SECRET", "client-secret"
        ), patch.dict(os.environ, {
            "DASHBOARD_API_BASE_URL": "http://api.example.test",
            "DISCORD_OAUTH_REDIRECT_URI": "http://api.example.test/auth/discord/callback",
        }, clear=False):
            with self.assertRaises(web.HTTPServiceUnavailable):
                dashboard_auth._require_config()

    def test_local_oauth_gateway_prefers_explicit_same_host_url(self):
        with (
            patch.object(dashboard_auth.config, "OPENROUTER_OAUTH_GATEWAY_URL", "", create=True),
            patch.dict(os.environ, {
                "OPENROUTER_OAUTH_GATEWAY_URL": "http://127.0.0.1:9100",
                "API_PORT": "9002",
                "PORT": "8080",
            }, clear=False),
        ):
            self.assertEqual(
                dashboard_auth._openrouter_oauth_gateway_url(),
                "http://127.0.0.1:9100",
            )

    def test_local_oauth_gateway_prefers_api_port_over_platform_port(self):
        with (
            patch.object(dashboard_auth.config, "OPENROUTER_OAUTH_GATEWAY_URL", "", create=True),
            patch.dict(os.environ, {
                "OPENROUTER_OAUTH_GATEWAY_URL": "",
                "API_PORT": "9100",
                "PORT": "8080",
            }, clear=False),
        ):
            self.assertEqual(
                dashboard_auth._openrouter_oauth_gateway_url(),
                "http://127.0.0.1:9100",
            )

    def test_local_oauth_gateway_rejects_non_loopback_url(self):
        with (
            patch.object(dashboard_auth.config, "OPENROUTER_OAUTH_GATEWAY_URL", "", create=True),
            patch.dict(os.environ, {
                "OPENROUTER_OAUTH_GATEWAY_URL": "https://attacker.example/oauth",
            }, clear=False),
        ):
            with self.assertRaises(web.HTTPServiceUnavailable):
                dashboard_auth._openrouter_oauth_gateway_url()

    def test_oauth_accepts_configured_https_urls(self):
        with patch.object(dashboard_auth.config, "DISCORD_CLIENT_ID", "app-id"), patch.object(
            dashboard_auth.config, "DISCORD_CLIENT_SECRET", "client-secret"
        ), patch.dict(os.environ, {
            "DASHBOARD_API_BASE_URL": "https://api.example.test",
            "DISCORD_OAUTH_REDIRECT_URI": "https://api.example.test/auth/discord/callback",
        }, clear=False):
            dashboard_auth._require_config()



class DashboardGuildAuthorizationTests(unittest.IsolatedAsyncioTestCase):
    class FakeResponse:
        def __init__(self, payload, status=200):
            self.payload = payload
            self.status = status

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def json(self):
            return self.payload

    class FakeClient:
        def __init__(self, response):
            self.response = response
            self.request = None

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        def get(self, url, headers):
            self.request = (url, headers)
            return self.response

    async def _authorize(self, permissions, *, installed=True):
        guild = MagicMock(name="guild")
        bot = MagicMock(name="bot")
        bot.get_guild.return_value = guild if installed else None
        request = SimpleNamespace(app={"bot": bot})
        session = {"token_hash": "session-hash", "discord_user_id": "123"}
        client = self.FakeClient(self.FakeResponse([
            {"id": "456", "permissions": str(permissions)}
        ]))
        with (
            patch.object(dashboard_auth, "current_session", new=AsyncMock(return_value=session)),
            patch.object(dashboard_auth, "oauth_access_token", new=AsyncMock(return_value="fresh-discord-token")),
            patch.object(dashboard_auth.aiohttp, "ClientSession", return_value=client),
        ):
            result = await dashboard_auth.authorize_manageable_guild(request, "456")
        return result, session, guild, client

    async def test_guild_authorization_requires_current_manage_server_permission(self):
        request = SimpleNamespace(app={"bot": MagicMock()})
        client = self.FakeClient(self.FakeResponse([
            {"id": "456", "permissions": "0"}
        ]))
        with (
            patch.object(dashboard_auth, "current_session", new=AsyncMock(return_value={"token_hash": "h"})),
            patch.object(dashboard_auth, "oauth_access_token", new=AsyncMock(return_value="token")),
            patch.object(dashboard_auth.aiohttp, "ClientSession", return_value=client),
        ):
            with self.assertRaises(web.HTTPForbidden):
                await dashboard_auth.authorize_manageable_guild(request, "456")

    async def test_guild_authorization_rejects_servers_without_the_bot(self):
        request = SimpleNamespace(app={"bot": MagicMock(get_guild=MagicMock(return_value=None))})
        client = self.FakeClient(self.FakeResponse([
            {"id": "456", "permissions": str(1 << 5)}
        ]))
        with (
            patch.object(dashboard_auth, "current_session", new=AsyncMock(return_value={"token_hash": "h"})),
            patch.object(dashboard_auth, "oauth_access_token", new=AsyncMock(return_value="token")),
            patch.object(dashboard_auth.aiohttp, "ClientSession", return_value=client),
        ):
            with self.assertRaises(web.HTTPNotFound):
                await dashboard_auth.authorize_manageable_guild(request, "456")

    async def test_guild_authorization_uses_fresh_discord_permission_response(self):
        (session, guild), expected_session, expected_guild, client = await self._authorize(1 << 5)
        self.assertIs(session, expected_session)
        self.assertIs(guild, expected_guild)
        self.assertEqual(client.request[0], "https://discord.com/api/users/@me/guilds")
        self.assertEqual(client.request[1]["Authorization"], "Bearer fresh-discord-token")

    async def test_guild_authorization_rejects_malformed_server_ids_before_network(self):
        request = SimpleNamespace(app={"bot": MagicMock()})
        with (
            patch.object(dashboard_auth, "current_session", new=AsyncMock(return_value={"token_hash": "h"})),
            patch.object(dashboard_auth, "oauth_access_token", new=AsyncMock()) as token,
        ):
            with self.assertRaises(web.HTTPBadRequest):
                await dashboard_auth.authorize_manageable_guild(request, "not-a-guild")
        token.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
