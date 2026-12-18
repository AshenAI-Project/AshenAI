"""Regression tests for CSRF protection on dashboard write helpers."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiohttp import web

from bot import dashboard_auth, provider_api, server_api, template_api


class DashboardWriteCsrfTests(unittest.IsolatedAsyncioTestCase):
    def request(self, token=None):
        headers = {"X-CSRF-Token": token} if token is not None else {}
        return SimpleNamespace(
            headers=headers,
            match_info={"guild_id": "123"},
        )

    async def test_provider_write_requires_matching_csrf_token(self):
        session = {"csrf_token": "expected", "discord_user_id": 42}
        with patch.object(provider_api, "current_session", new=AsyncMock(return_value=session)):
            with self.assertRaises(web.HTTPForbidden):
                await provider_api._write_session(self.request())
            with self.assertRaises(web.HTTPForbidden):
                await provider_api._write_session(self.request("wrong"))
            self.assertIs(await provider_api._write_session(self.request("expected")), session)

    async def test_template_write_requires_matching_csrf_token(self):
        session = {"csrf_token": "expected", "discord_user_id": 42}
        with patch.object(template_api, "current_session", new=AsyncMock(return_value=session)):
            with self.assertRaises(web.HTTPForbidden):
                await template_api._write_session(self.request())
            with self.assertRaises(web.HTTPForbidden):
                await template_api._write_session(self.request("wrong"))
            self.assertIs(await template_api._write_session(self.request("expected")), session)

    async def test_guild_write_requires_csrf_after_manageable_guild_authorization(self):
        session = {"csrf_token": "expected", "discord_user_id": 42}
        guild = SimpleNamespace(id=123)
        with patch.object(
            dashboard_auth,
            "authorize_manageable_guild",
            new=AsyncMock(return_value=(session, guild)),
        ) as authorize:
            with self.assertRaises(web.HTTPForbidden):
                await server_api._write_guild(self.request())
            with self.assertRaises(web.HTTPForbidden):
                await server_api._write_guild(self.request("wrong"))
            result = await server_api._write_guild(self.request("expected"))
        self.assertIs(result[0], session)
        self.assertIs(result[1], guild)
        self.assertEqual(authorize.await_count, 3)


if __name__ == "__main__":
    unittest.main()
