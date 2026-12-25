"""Regression tests for safe, read-only template previews and structure planning."""
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiohttp.test_utils import make_mocked_request

from bot import server_api


class FakeGuild:
    def __init__(self):
        self.id = 987654321
        self.name = "Test Guild"
        self.roles = [SimpleNamespace(name="@everyone"), SimpleNamespace(name="Existing")]
        self.channels = [SimpleNamespace(name="general")]
        self.categories = []
        self.me = SimpleNamespace(
            guild_permissions=SimpleNamespace(manage_roles=True, manage_channels=True)
        )
        self.create_role = AsyncMock()
        self.create_category = AsyncMock()
        self.create_text_channel = AsyncMock()
        self.create_voice_channel = AsyncMock()

    def get_channel(self, channel_id):
        return None


def make_template():
    return {
        "metadata": {"name": "Test", "description": "", "category": "community", "tags": []},
        "server": {
            "roles": [
                {"name": "Member", "color": "#5865f2", "permissions": ["view_channel"]},
                {"name": "Unsafe Admin", "color": "#ff0000", "permissions": ["administrator"]},
                {"name": "Existing", "color": None, "permissions": []},
            ],
            "channels": [
                {"name": "START HERE", "type": "category", "category": "", "topic": ""},
                {"name": "welcome", "type": "text", "category": "START HERE", "topic": "Welcome"},
                {"name": "general", "type": "text", "category": "", "topic": ""},
                {"name": "Hangout", "type": "voice", "category": "START HERE", "topic": ""},
            ],
        },
        "ai": {
            "personality": "friendly",
            "systemPrompt": "Be helpful.",
            "lore": "",
            "channelPersonas": {},
            "features": {},
            "provider": "",
            "model": "",
        },
    }


class TemplateStructurePlanTests(unittest.TestCase):
    def test_plan_only_contains_missing_safe_resources(self):
        guild = FakeGuild()
        plan = server_api._build_structure_plan(guild, make_template())
        self.assertEqual([item["name"] for item in plan["rolesToCreate"]], ["Member"])
        self.assertEqual(plan["categoriesToCreate"], ["START HERE"])
        self.assertEqual([item["name"] for item in plan["channelsToCreate"]], ["welcome", "Hangout"])
        self.assertTrue(any("Unsafe Admin" in warning for warning in plan["warnings"]))

    def test_plan_is_idempotent_for_existing_resources(self):
        guild = FakeGuild()
        guild.roles.append(SimpleNamespace(name="Member"))
        guild.categories.append(SimpleNamespace(name="START HERE"))
        guild.channels.extend([
            SimpleNamespace(name="welcome"),
            SimpleNamespace(name="Hangout"),
        ])
        plan = server_api._build_structure_plan(guild, make_template())
        self.assertEqual(plan["rolesToCreate"], [])
        self.assertEqual(plan["categoriesToCreate"], [])
        self.assertEqual(plan["channelsToCreate"], [])


class TemplatePreviewSafetyTests(unittest.IsolatedAsyncioTestCase):
    async def test_preview_never_creates_discord_resources_or_writes_database(self):
        guild = FakeGuild()
        session = {"discord_user_id": "123"}
        template = make_template()
        request = make_mocked_request("POST", "/api/v1/servers/987654321/templates/test/preview-ai")

        with patch.object(server_api, "_write_guild", new=AsyncMock(return_value=(session, guild))), \
             patch.object(server_api, "_template_for_user", new=AsyncMock(return_value=("test", template))), \
             patch.object(server_api.db, "execute", new=AsyncMock()) as db_execute:
            response = await server_api.preview_template_ai(request)

        self.assertEqual(response.status, 200)
        payload = json.loads(response.text)
        self.assertEqual(payload["willApply"]["rolesToCreate"], ["Member"])
        self.assertEqual(payload["willApply"]["categoriesToCreate"], ["START HERE"])
        self.assertEqual(payload["willApply"]["channelsToCreate"], ["welcome", "Hangout"])
        self.assertTrue(payload["requiresConfirmation"])
        guild.create_role.assert_not_awaited()
        guild.create_category.assert_not_awaited()
        guild.create_text_channel.assert_not_awaited()
        guild.create_voice_channel.assert_not_awaited()
        db_execute.assert_not_awaited()


    def test_partial_installation_manual_cleanup_shows_created_resource_ids(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "website" / "dashboard" / "template-studio.html").read_text(encoding="utf-8")
        self.assertIn("manualCleanupRequired", html)
        self.assertIn("Created resource IDs:", html)
        self.assertIn("created.roleIds", html)
        self.assertIn("created.categoryIds", html)
        self.assertIn("created.channelIds", html)


if __name__ == "__main__":
    unittest.main()


    def test_template_installation_safety_contract_is_documented(self):
        root = Path(__file__).resolve().parents[1]
        guide = (root / "docs" / "TEMPLATE_INSTALLATION_SAFETY.md").read_text(encoding="utf-8")
        for phrase in (
            "Manage Server", "CSRF", "read-only preview", "explicit confirmation",
            "rollback snapshot", "manual cleanup", "personal provider credential",
        ):
            self.assertIn(phrase.lower(), guide.lower())
