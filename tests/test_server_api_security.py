"""CSRF regression tests for guild-management write endpoints."""
import json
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


    async def test_template_preview_is_read_only_and_returns_confirmation_plan(self):
        guild = SimpleNamespace(id=456, name="Test Guild")
        session = {"discord_user_id": "123"}
        template = {
            "server": {"roles": [], "channels": []},
            "ai": {
                "personality": "friendly",
                "systemPrompt": "Be helpful",
                "lore": "",
                "channelPersonas": {},
                "features": [],
                "provider": "",
                "model": "",
            },
        }
        request = SimpleNamespace(match_info={"guild_id": "456", "template_id": "template-1"})
        with (
            patch.object(server_api, "_write_guild", new=AsyncMock(return_value=(session, guild))),
            patch.object(server_api, "_template_for_user", new=AsyncMock(return_value=("template-1", template))),
            patch.object(server_api, "_ensure_structure_permissions") as permissions,
            patch.object(server_api, "_build_structure_plan", return_value={
                "rolesToCreate": [], "categoriesToCreate": [],
                "channelsToCreate": [], "matchingPersonas": 0, "warnings": [],
            }),
            patch.object(server_api.db, "execute", new=AsyncMock()) as execute,
        ):
            response = await server_api.preview_template_ai(request)
        payload = json.loads(response.text)
        self.assertEqual(response.status, 200)
        self.assertTrue(payload["requiresConfirmation"])
        self.assertEqual(payload["server"]["id"], "456")
        permissions.assert_called_once_with(guild, template)
        execute.assert_not_awaited()

    async def test_template_apply_rejects_missing_explicit_confirmation_before_writes(self):
        guild = SimpleNamespace(id=456)
        session = {"discord_user_id": "123"}
        request = SimpleNamespace(
            match_info={"guild_id": "456", "template_id": "template-1"},
            json=AsyncMock(return_value={"confirm": False}),
        )
        with (
            patch.object(server_api, "_write_guild", new=AsyncMock(return_value=(session, guild))),
            patch.object(server_api, "_template_for_user", new=AsyncMock()) as load_template,
            patch.object(server_api.db, "execute", new=AsyncMock()) as execute,
        ):
            with self.assertRaises(web.HTTPBadRequest):
                await server_api.apply_template_ai(request)
        load_template.assert_not_awaited()
        execute.assert_not_awaited()

    async def test_template_rollback_is_scoped_to_the_authorized_guild(self):
        guild = SimpleNamespace(id=456)
        session = {"discord_user_id": "123"}
        request = SimpleNamespace(
            match_info={"guild_id": "456", "installation_id": "install-1"}
        )
        with (
            patch.object(server_api, "_write_guild", new=AsyncMock(return_value=(session, guild))),
            patch.object(server_api.db, "fetchone", new=AsyncMock(return_value=None)) as fetchone,
            patch.object(server_api.db, "execute", new=AsyncMock()) as execute,
        ):
            with self.assertRaises(web.HTTPNotFound):
                await server_api.rollback_template_ai(request)
        query, params = fetchone.await_args.args
        self.assertIn("WHERE installation_id=? AND guild_id=?", query)
        self.assertEqual(params, ("install-1", 456))
        execute.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
