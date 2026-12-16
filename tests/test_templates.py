"""Unit tests for declarative AshenAI template validation."""
import unittest

from core.templates import TemplateValidationError, validate_template, encode_template, discord_template_to_native
from bot.template_api import _discord_template_code, _discordtemplates_page_id, _extract_discord_template_code
from aiohttp import web


class TemplateSchemaTests(unittest.TestCase):
    def test_normalizes_minimal_template(self):
        value = validate_template({"metadata": {"name": "Study Hub"}})
        self.assertEqual(value["schemaVersion"], 1)
        self.assertEqual(value["metadata"]["name"], "Study Hub")
        self.assertEqual(value["server"], {"roles": [], "channels": []})

    def test_rejects_unknown_executable_fields(self):
        with self.assertRaises(TemplateValidationError):
            validate_template({"metadata": {"name": "Bad"}, "script": "import os"})

    def test_rejects_unsupported_schema_version(self):
        with self.assertRaises(TemplateValidationError):
            validate_template({"schemaVersion": 99, "metadata": {"name": "Bad"}})

    def test_rejects_unsafe_feature_values(self):
        with self.assertRaises(TemplateValidationError):
            validate_template({"metadata": {"name": "Bad"}, "ai": {"features": {"moderation": "yes"}}})

    def test_rejects_invalid_role_color(self):
        with self.assertRaises(TemplateValidationError):
            validate_template({"metadata": {"name": "Bad"}, "server": {"roles": [{"name": "Admin", "color": "red"}]}})

    def test_provider_credentials_are_not_a_supported_field(self):
        with self.assertRaises(TemplateValidationError):
            validate_template({"metadata": {"name": "Bad"}, "ai": {"apiKey": "secret"}})


    def test_converts_public_discord_template_without_importing_secrets(self):
        remote = {
            "code": "abc123",
            "name": "Imported Hub",
            "description": "A community",
            "source_guild_id": "123",
            "serialized_source_guild": {
                "name": "Imported Hub",
                "roles": [
                    {"id": "123", "name": "Imported Hub", "permissions": "0", "color": 0},
                    {"id": "124", "name": "Member", "permissions": str((1 << 10) | (1 << 11) | (1 << 3)), "color": 5793266},
                ],
                "channels": [
                    {"id": 10, "type": 4, "name": "INFORMATION"},
                    {"id": 11, "type": 0, "name": "welcome", "parent_id": 10, "topic": "Welcome"},
                    {"id": 12, "type": 2, "name": "Lounge", "parent_id": 10},
                    {"id": 13, "type": 13, "name": "Stage"},
                ],
            },
        }
        native, warnings = discord_template_to_native(remote)
        self.assertEqual(native["metadata"]["name"], "Imported Hub")
        self.assertEqual([role["name"] for role in native["server"]["roles"]], ["Member"])
        self.assertEqual(native["server"]["roles"][0]["permissions"], ["view_channel", "send_messages"])
        self.assertEqual(native["server"]["channels"][0]["type"], "category")
        self.assertEqual(native["server"]["channels"][1]["category"], "INFORMATION")
        self.assertEqual(native["server"]["channels"][2]["type"], "voice")
        self.assertTrue(any("unsupported Discord channel type 13" in warning for warning in warnings))
        self.assertEqual(native["ai"]["provider"], "")
        self.assertNotIn("apiKey", native["ai"])


    def test_accepts_direct_discord_template_links_and_codes(self):
        self.assertEqual(_discord_template_code("https://discord.new/AbC_123"), "AbC_123")
        self.assertEqual(_discord_template_code("https://discord.com/template/AbC123"), "AbC123")
        self.assertEqual(_discord_template_code("https://xenon.bot/templates/AbC123"), "AbC123")
        self.assertEqual(_discord_template_code("AbC123"), "AbC123")
        self.assertEqual(_discordtemplates_page_id("https://discordtemplates.me/templates/916762898859175947"), "916762898859175947")
        self.assertEqual(_extract_discord_template_code('<a href="https://discord.new/CfR9Ja4vjDjd">Use Template</a>'), "CfR9Ja4vjDjd")
        self.assertEqual(_extract_discord_template_code('<a href="https://discord.new/CfR9Ja4vjDjd">Use Template</a>'), "CfR9Ja4vjDjd")

    def test_rejects_external_gallery_pages_and_non_https_urls(self):
        for value in ("https://xenon.bot/templates/", "http://discord.new/example", "https://discord.new.evil/example"):
            with self.subTest(value=value):
                with self.assertRaises(web.HTTPBadRequest):
                    _discord_template_code(value)

    def test_encodes_only_validated_json(self):
        encoded = encode_template({"metadata": {"name": "Validated"}})
        self.assertIn('"schemaVersion":1', encoded)


if __name__ == "__main__":
    unittest.main()
