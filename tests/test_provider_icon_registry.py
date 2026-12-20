"""Regression tests for the shared LobeHub Mono icon registry."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "website" / "dashboard" / "provider-icons.js"


class ProviderIconRegistryTests(unittest.TestCase):
    def test_registry_uses_pinned_lobehub_static_svg_assets(self):
        source = REGISTRY.read_text(encoding="utf-8")
        self.assertIn('const PACKAGE_VERSION = "1.107.0";', source)
        self.assertIn('"https://unpkg.com/@lobehub/icons-static-svg@" + PACKAGE_VERSION + "/icons/"', source)
        self.assertIn("https://lobehub.com/icons?type=mono", source)
        self.assertIn("image.src = src;", source)
        self.assertNotIn("simpleicons.org", source)

    def test_all_dashboard_ai_providers_have_verified_lobehub_slugs(self):
        source = REGISTRY.read_text(encoding="utf-8")
        expected = {
            "openai": "openai", "anthropic": "anthropic", "gemini": "aistudio",
            "groq": "groq", "deepseek": "deepseek", "mistral": "mistral",
            "openrouter": "openrouter", "together": "together", "cerebras": "cerebras",
            "cohere": "cohere", "cloudflare": "workersai", "xai": "xai",
            "fireworks": "fireworks", "deepinfra": "deepinfra", "sambanova": "sambanova",
            "nvidia": "nvidia", "huggingface": "huggingface",
        }
        for provider, slug in expected.items():
            self.assertIn(f'{provider}:"{slug}"', source)

    def test_bifrost_uses_its_verified_official_brand_asset_override(self):
        source = REGISTRY.read_text(encoding="utf-8")
        self.assertIn("const PROVIDER_ICON_OVERRIDES = Object.freeze({", source)
        self.assertIn("bifrost:", source)
        self.assertIn("if (override) return override;", source)

    def test_voice_provider_without_catalog_asset_uses_text_fallback(self):
        source = REGISTRY.read_text(encoding="utf-8")
        self.assertIn("Deepgram is intentionally absent", source)
        self.assertIn("No LobeHub Mono icon yet", source)
        self.assertIn('elevenlabs:"elevenlabs"', source)

    def test_provider_selection_pages_load_the_shared_registry(self):
        for name in ("providers.html", "server-settings.html", "template-studio.html"):
            source = (ROOT / "website" / "dashboard" / name).read_text(encoding="utf-8")
            self.assertIn("provider-icons.js", source, name)
            self.assertIn("data-provider-icons=", source, name)

    def test_asset_registry_documents_future_provider_additions(self):
        source = (ROOT / "docs" / "provider-model-logo-assets.md").read_text(encoding="utf-8")
        self.assertIn("Adding a provider or model", source)
        self.assertIn("Never guess a filename", source)
        self.assertIn("type=mono", source)


if __name__ == "__main__":
    unittest.main()
