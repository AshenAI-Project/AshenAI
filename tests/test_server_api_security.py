"""CSRF regression tests for guild-management write endpoints."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp import web
import discord

from bot import server_api


class ServerApiWriteGuardTests(unittest.IsolatedAsyncioTestCase):
    async def test_guild_write_rejects_missing_csrf_header(self):
        session = {"csrf_token": "expected-token"}
        request = SimpleNamespace(
            match_info={"guild_id": "456"},
            headers={},
        )
        with patch.object(
            server_api.dashboard_auth,
            "authorize_manageable_guild",
            new=AsyncMock(return_value=(session, object())),
        ):
            with self.assertRaises(web.HTTPForbidden):
                await server_api._write_guild(request)

    async def test_guild_write_rejects_incorrect_csrf_header(self):
        session = {"csrf_token": "expected-token"}
        request = SimpleNamespace(
            match_info={"guild_id": "456"},
            headers={"X-CSRF-Token": "attacker-token"},
        )
        with patch.object(
            server_api.dashboard_auth,
            "authorize_manageable_guild",
            new=AsyncMock(return_value=(session, object())),
        ):
            with self.assertRaises(web.HTTPForbidden):
                await server_api._write_guild(request)

    async def test_guild_write_accepts_matching_csrf_header_after_authorization(self):
        guild = object()
        session = {"csrf_token": "expected-token"}
        request = SimpleNamespace(
            match_info={"guild_id": "456"},
            headers={"X-CSRF-Token": "expected-token"},
        )
        with patch.object(
            server_api.dashboard_auth,
            "authorize_manageable_guild",
            new=AsyncMock(return_value=(session, guild)),
        ) as authorize:
            result = await server_api._write_guild(request)
        self.assertEqual(result, (session, guild))
        authorize.assert_awaited_once_with(request, "456")


    async def test_structure_install_requires_bot_role_and_channel_permissions(self):
        guild = SimpleNamespace(
            me=SimpleNamespace(guild_permissions=discord.Permissions.none())
        )
        template = {"server": {"roles": [{"name": "Member"}], "channels": [{"name": "general"}]}}
        with self.assertRaises(web.HTTPForbidden):
            server_api._ensure_structure_permissions(guild, template)

    async def test_structure_install_without_roles_or_channels_needs_no_bot_permissions(self):
        guild = SimpleNamespace(me=None)
        server_api._ensure_structure_permissions(
            guild, {"server": {"roles": [], "channels": []}}
        )

    async def test_structure_plan_skips_roles_with_privileged_permissions(self):
        guild = MagicMock()
        guild.roles = []
        guild.channels = []
        guild.categories = []
        guild.get_channel.return_value = None
        template = {
            "server": {
                "roles": [
                    {"name": "Member", "permissions": ["view_channel", "send_messages"]},
                    {"name": "Unsafe Admin", "permissions": ["administrator"]},
                ],
                "channels": [
                    {"name": "community", "type": "category"},
                    {"name": "general", "type": "text", "category": "community"},
                ],
            },
            "ai": {"channelPersonas": {}, "features": [], "provider": "", "model": ""},
        }
        plan = server_api._build_structure_plan(guild, template)
        self.assertEqual([item["name"] for item in plan["rolesToCreate"]], ["Member"])
        self.assertEqual(plan["categoriesToCreate"], ["community"])
        self.assertEqual([item["name"] for item in plan["channelsToCreate"]], ["general"])
        self.assertTrue(any("unsafe permissions" in warning for warning in plan["warnings"]))


if __name__ == "__main__":
    unittest.main()
