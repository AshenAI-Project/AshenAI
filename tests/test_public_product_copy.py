"""Regression checks for public product copy matching current runtime policy."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class PublicProductCopyTests(unittest.TestCase):
    def read(self, relative: str) -> str:
        return (ROOT / relative).read_text(encoding="utf-8").lower()

    def test_homepage_does_not_advertise_a_live_starter_allowance(self):
        home = self.read("website/index.html")
        self.assertNotIn("small daily starter allowance", home)
        self.assertNotIn("a small number of messages each day", home)
        self.assertIn("free mode is the default", home)
        self.assertIn("paid mode", home)
        self.assertIn("starter backend is currently disabled", home)

    def test_privacy_and_terms_distinguish_global_fallback_from_starter(self):
        privacy = self.read("website/privacy.html")
        terms = self.read("website/terms.html")
        self.assertIn("discord-only", privacy)
        self.assertIn("dashboard inference never uses it", privacy)
        self.assertIn("disabled by default", privacy)
        self.assertIn("eligible discord requests", terms)
        self.assertIn("disabled by default", terms)

    def test_public_command_reference_documents_aimode_and_disabled_starter(self):
        commands = self.read("website/commands.html")
        self.assertIn("/aimode", commands)
        self.assertIn("disabled by default", commands)
        self.assertIn("free mode", commands)
        self.assertIn("paid mode", commands)

    def test_provider_guides_explain_current_billing_policy(self):
        guides = self.read("website/guides/index.html")
        self.assertIn("free mode is the default", guides)
        self.assertIn("paid mode", guides)
        self.assertIn("starter backend is disabled by default", guides)


if __name__ == "__main__":
    unittest.main()
