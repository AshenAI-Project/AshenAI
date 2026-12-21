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


    async def _run_template_apply_with_failed_resource_cleanup(self, *, retry_snapshot_fails=False):
        guild = SimpleNamespace(id=456, categories=[], create_role=AsyncMock())
        resource = SimpleNamespace(id=777, delete=AsyncMock(side_effect=RuntimeError("Discord delete unavailable")))
        guild.create_role.return_value = resource
        session = {"discord_user_id": "123"}
        template = {
            "ai": {
                "personality": "friendly",
                "systemPrompt": "Be helpful",
                "lore": "",
                "channelPersonas": {},
                "features": [],
                "provider": "",
                "model": "",
            },
            "server": {"roles": [{"name": "Member", "permissions": [], "color": "#5865F2"}], "channels": []},
        }
        request = SimpleNamespace(
            match_info={"guild_id": "456", "template_id": "template-1"},
            json=AsyncMock(return_value={"confirm": True}),
        )
        execute_results = [1, 1, 1, 1, RuntimeError("snapshot write failed")]
        execute_results.append(
            RuntimeError("snapshot retry failed") if retry_snapshot_fails else 1
        )
        with (
            patch.object(server_api, "_write_guild", new=AsyncMock(return_value=(session, guild))),
            patch.object(server_api, "_template_for_user", new=AsyncMock(return_value=("template-1", template))),
            patch.object(server_api, "_ensure_structure_permissions"),
            patch.object(server_api, "_build_structure_plan", return_value={
                "rolesToCreate": [{"name": "Member", "permissions": [], "color": "#5865F2"}],
                "categoriesToCreate": [], "channelsToCreate": [], "matchingPersonas": 0, "warnings": [],
            }),
            patch.object(server_api.db, "fetchone", new=AsyncMock(side_effect=[None, None])),
            patch.object(server_api.db, "fetchall", new=AsyncMock(return_value=[])),
            patch.object(server_api.db, "execute", new=AsyncMock(side_effect=execute_results)),
        ):
            response = await server_api.apply_template_ai(request)
        return response, resource

    async def test_template_apply_retains_untracked_resource_id_for_retryable_rollback(self):
        response, resource = await self._run_template_apply_with_failed_resource_cleanup()
        payload = json.loads(response.text)
        self.assertEqual(response.status, 502)
        self.assertEqual(payload["created"]["roleIds"], ["777"])
        self.assertTrue(payload["rollbackAvailable"])
        self.assertFalse(payload["manualCleanupRequired"])
        resource.delete.assert_awaited_once()

    async def test_template_apply_does_not_claim_rollback_when_snapshot_cannot_be_saved(self):
        response, resource = await self._run_template_apply_with_failed_resource_cleanup(
            retry_snapshot_fails=True
        )
        payload = json.loads(response.text)
        self.assertEqual(response.status, 502)
        self.assertEqual(payload["created"]["roleIds"], ["777"])
        self.assertFalse(payload["rollbackAvailable"])
        self.assertTrue(payload["manualCleanupRequired"])
        resource.delete.assert_awaited_once()


    async def test_template_rollback_deletes_only_recorded_resources_and_restores_snapshot(self):
        channel = SimpleNamespace(delete=AsyncMock())
        category = SimpleNamespace(delete=AsyncMock())
        role = SimpleNamespace(delete=AsyncMock())
        guild = SimpleNamespace(
            id=456,
            get_channel=MagicMock(side_effect=[channel, category]),
            get_role=MagicMock(return_value=role),
        )
        session = {"discord_user_id": "123"}
        snapshot = {
            "createdChannelIds": ["101"],
            "createdCategoryIds": ["102"],
            "createdRoleIds": ["103"],
            "settings": {
                "allowed_channel_id": 111,
                "keyguard": 1,
                "auto_thread": 0,
                "default_personality": "friendly",
                "system_prompt": "original system prompt",
                "ai_provider": "openai",
                "ai_model": "gpt-test",
                "ai_owner_id": 123,
                "allow_personal_fallback": 1,
                "allow_global_free": 0,
            },
            "lore": None,
            "personas": {"201": "original channel persona"},
            "personaChannelIds": ["201"],
            "status": "partial",
        }
        row = {"snapshot_json": json.dumps(snapshot), "rolled_back_at": None}
        request = SimpleNamespace(
            match_info={"guild_id": "456", "installation_id": "install-1"}
        )
        with (
            patch.object(server_api, "_write_guild", new=AsyncMock(return_value=(session, guild))),
            patch.object(server_api.db, "fetchone", new=AsyncMock(return_value=row)),
            patch.object(server_api.db, "execute", new=AsyncMock(return_value=1)) as execute,
        ):
            response = await server_api.rollback_template_ai(request)
        payload = json.loads(response.text)
        self.assertEqual(payload, {"ok": True, "rolledBack": True})
        channel.delete.assert_awaited_once()
        category.delete.assert_awaited_once()
        role.delete.assert_awaited_once()
        self.assertEqual(guild.get_channel.call_args_list[0].args, (101,))
        self.assertEqual(guild.get_channel.call_args_list[1].args, (102,))
        self.assertEqual(guild.get_role.call_args.args, (103,))
        self.assertEqual(execute.await_count, 5)
        final_query, final_params = execute.await_args_list[-1].args
        self.assertIn("rolled_back_at=?", final_query)
        saved_snapshot = json.loads(final_params[0])
        self.assertEqual(saved_snapshot["status"], "rolled_back")
        self.assertEqual(saved_snapshot["createdChannelIds"], ["101"])


if __name__ == "__main__":
    unittest.main()
