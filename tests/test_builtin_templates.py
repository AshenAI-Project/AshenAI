"""Validate curated starter templates before they are seeded into the marketplace."""
import unittest

from core.builtin_templates import BUILTIN_TEMPLATES
from core.templates import encode_template


class BuiltinTemplateTests(unittest.TestCase):
    def test_all_builtin_templates_match_native_schema(self):
        self.assertGreaterEqual(len(BUILTIN_TEMPLATES), 5)
        ids = [entry["id"] for entry in BUILTIN_TEMPLATES]
        self.assertEqual(len(ids), len(set(ids)))
        for entry in BUILTIN_TEMPLATES:
            with self.subTest(template=entry["id"]):
                normalized = encode_template(entry["template"])
                self.assertIn('"schemaVersion":1', normalized)
                self.assertIn('"metadata"', normalized)

    def test_builtin_templates_contain_no_provider_credentials(self):
        forbidden = ("api_key", "apikey", "token", "secret", "authorization")
        for entry in BUILTIN_TEMPLATES:
            encoded = encode_template(entry["template"]).lower()
            for key in forbidden:
                self.assertNotIn(key, encoded)


if __name__ == "__main__":
    unittest.main()
