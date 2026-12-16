"""Unit tests for declarative AshenAI template validation."""
import unittest

from core.templates import TemplateValidationError, validate_template, encode_template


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

    def test_encodes_only_validated_json(self):
        encoded = encode_template({"metadata": {"name": "Validated"}})
        self.assertIn('"schemaVersion":1', encoded)


if __name__ == "__main__":
    unittest.main()
