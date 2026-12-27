"""Unit tests for the shared live command registry."""
import unittest
from types import SimpleNamespace

from bot.command_registry import build_command_registry


class CommandRegistryTests(unittest.TestCase):
    def test_application_groups_are_flattened_and_categorized(self):
        child = SimpleNamespace(
            name="create", qualified_name="settings profile create",
            description="Create a saved profile", commands=[],
            guild_only=True, default_permissions=None, checks=[],
        )
        group = SimpleNamespace(
            name="settings", qualified_name="settings", commands=[child],
        )
        tree = SimpleNamespace(get_commands=lambda: [group])
        bot = SimpleNamespace(tree=tree, walk_commands=lambda: [])
        payload = build_command_registry(bot)
        self.assertEqual(payload["counts"]["application"], 1)
        self.assertEqual(payload["commands"][0]["name"], "settings profile create")
        self.assertEqual(payload["commands"][0]["category"], "settings")
        self.assertTrue(payload["commands"][0]["guild_only"])

    def test_prefix_commands_are_discovered_without_hidden_commands(self):
        visible = SimpleNamespace(
            name="hug", qualified_name="ash hug", description="Send a hug",
            hidden=False, enabled=True, commands=[], guild_only=False,
            checks=[], aliases=["embrace"],
        )
        hidden = SimpleNamespace(
            name="secret", qualified_name="ash secret", description="Hidden",
            hidden=True, enabled=True, commands=[], guild_only=False,
            checks=[], aliases=[],
        )
        bot = SimpleNamespace(tree=None, walk_commands=lambda: [visible, hidden])
        payload = build_command_registry(bot)
        self.assertEqual(payload["counts"]["prefix"], 1)
        self.assertEqual(payload["commands"][0]["name"], "ash hug")
        self.assertEqual(payload["commands"][0]["category"], "actions")
        self.assertEqual(payload["commands"][0]["aliases"], ["embrace"])

    def test_nested_character_moderation_actions_are_owner_only(self):
        leaf = SimpleNamespace(
            name="approve", qualified_name="character moderation approve",
            description="Approve a shared character", commands=[],
            guild_only=False, default_permissions=None, checks=[],
        )
        moderation = SimpleNamespace(
            name="moderation", qualified_name="character moderation", commands=[leaf],
        )
        character = SimpleNamespace(
            name="character", qualified_name="character", commands=[moderation],
        )
        bot = SimpleNamespace(tree=SimpleNamespace(get_commands=lambda: [character]), walk_commands=lambda: [])
        payload = build_command_registry(bot)
        action = next(item for item in payload["commands"] if item["name"] == "character moderation approve")
        self.assertTrue(action["owner_only"])
        self.assertEqual(action["category"], "games")

    def test_empty_bot_returns_a_valid_empty_catalog(self):
        payload = build_command_registry(SimpleNamespace())
        self.assertEqual(payload["schema_version"], 1)
        self.assertEqual(payload["counts"]["total"], 0)
        self.assertEqual(payload["categories"], [])


if __name__ == "__main__":
    unittest.main()
