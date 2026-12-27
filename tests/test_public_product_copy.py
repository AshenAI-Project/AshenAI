"""Regression checks for public product copy matching current runtime policy."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class PublicProductCopyTests(unittest.TestCase):
    def read(self, relative: str) -> str:
        return (ROOT / relative).read_text(encoding="utf-8").lower()

    def test_readme_dashboard_provider_bullets_remain_separate_and_complete(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("manage backup keys, inspect model catalogs", readme)
        self.assertIn("\n- **Usage Insights** —", readme)
        self.assertNotIn("manage back- **Usage Insights**", readme)
        self.assertIn("No external gateway service or sidecar is required.", readme)

    def test_homepage_does_not_advertise_a_live_starter_allowance(self):
        home = self.read("website/index.html")
        self.assertNotIn("small daily starter allowance", home)
        self.assertNotIn("a small number of messages each day", home)
        self.assertIn("conditional free", home)
        self.assertIn("exact model", home)
        self.assertNotIn("/aimode", home)
        self.assertIn("starter backend is currently disabled", home)
        self.assertIn("provider-reported and estimated token totals", home)
        self.assertNotIn("tokens your provider reports", home)
        self.assertIn("remove your local ashenai data", home)
        self.assertNotIn("delete everything with one command", home)
        self.assertIn("these are not billing records", home)

    def test_privacy_and_terms_distinguish_global_fallback_from_starter(self):
        privacy = (ROOT / "website/privacy.html").read_text(encoding="utf-8").lower()
        terms = self.read("website/terms.html")
        self.assertIn("discord-only", privacy)
        self.assertIn("dashboard inference never uses it", privacy)
        self.assertIn("disabled by default", privacy)
        self.assertIn("eligible discord requests", terms)
        self.assertIn("disabled by default", terms)

    def test_public_command_reference_omits_retired_aimode_and_documents_setup(self):
        commands = self.read("website/commands.html")
        self.assertNotIn("/aimode", commands)
        self.assertIn("/settings", commands)
        self.assertNotIn("/setup", commands)
        self.assertIn("disabled by default", commands)

    def test_provider_guides_explain_current_billing_policy(self):
        guides = self.read("website/guides/index.html")
        self.assertIn("consent for that exact provider/model", guides)
        self.assertIn("starter backend is disabled by default", guides)

    def test_gemini_guide_uses_per_model_consent_not_retired_global_mode(self):
        guide = " ".join(self.read("website/guides/gemini.html").split())
        self.assertNotIn("/aimode", guide)
        self.assertIn("there is no global free/paid mode command.", guide)
        self.assertIn("explicitly approve", guide)
        self.assertIn("billing label", guide)

    def test_mistral_guide_does_not_advertise_free_api_usage(self):
        guide = " ".join(self.read("website/guides/mistral.html").split())
        self.assertIn("does not include api inference", guide)
        self.assertIn("does not include mistral in its free-model allow-list", guide)
        self.assertNotIn("/aimode", guide)
        self.assertIn("approve the exact paid or unverified model", guide)
        self.assertIn("no api usage", guide)
        self.assertIn("prepaid credits", guide)
        self.assertNotIn("free-tier requests per minute and per day", guide)


class DashboardProviderIconRegistryTests(unittest.TestCase):
    def test_new_provider_marks_are_verified_and_unknown_marks_fall_back(self):
        source = (ROOT / "website/dashboard/provider-icons.js").read_text(encoding="utf-8")
        self.assertIn('chutes:"chutes"', source)
        self.assertIn('zai:"zai"', source)
        self.assertNotIn('siliconflow:"', source)
        self.assertNotIn('llm7:"', source)
        self.assertIn('return slug ? BASE_URL + slug + ".svg" : null;', source)
        self.assertIn('No LobeHub Mono icon yet', source)


    def test_deepgram_uses_its_official_assets_not_a_guessed_mono_slug(self):
        source = (ROOT / "website/dashboard/provider-icons.js").read_text(encoding="utf-8")
        self.assertNotIn('deepgram:"', source)
        docs = (ROOT / "docs/provider-model-logo-assets.md").read_text(encoding="utf-8")
        self.assertIn("Deepgram is the current voice provider", docs)
        self.assertIn("https://deepgram.com/apple-icon.png", docs)

    def test_privacy_notice_covers_dashboard_sessions_and_marketplace_erasure(self):
        privacy = (ROOT / "website/privacy.html").read_text(encoding="utf-8").lower()
        self.assertIn("dashboard session metadata", privacy)
        self.assertIn("template marketplace and studio records", privacy)
        self.assertIn("community reviews, favorites, reports", privacy)
        self.assertIn("removed templates are taken out of public", privacy)
        self.assertIn("rollback snapshots are scrubbed", privacy)
        self.assertIn("does not revoke provider-side", privacy)
        self.assertIn("locally stored credentials", privacy)
        self.assertIn("/settings", privacy)
        self.assertNotIn("/mediareset", privacy)

    def test_dashboard_privacy_controls_use_current_settings_hub(self):
        dashboard_privacy = (ROOT / "website/dashboard/privacy.html").read_text(encoding="utf-8").lower()
        self.assertIn("/settings", dashboard_privacy)
        self.assertNotIn("/mediareset", dashboard_privacy)

    def test_status_page_does_not_imply_media_is_live_monitored(self):
        status = (ROOT / "website/status.html").read_text(encoding="utf-8").lower()
        self.assertIn("image generation and great sage voice delivery are not probed", status)

    def test_provider_discovery_signed_out_state_is_not_an_outage_message(self):
        source = (ROOT / "website/dashboard/providers.js").read_text(encoding="utf-8").lower()
        self.assertIn("sign in with discord to see your personalized selectable models", source)
        self.assertNotIn("provider/model discovery is temporarily unavailable: "+'"login required"', source)

    def test_openrouter_oauth_requires_explicit_user_click(self):
        source = (ROOT / "website/dashboard/providers.js").read_text(encoding="utf-8")
        self.assertNotIn(
            'if(shouldConnectOpenRouter&&provider.value==="openrouter"&&oauthState!=="connected")',
            source,
        )
        self.assertIn(
            "Review and click Authorize with OpenRouter to continue.",
            source,
        )
        self.assertIn('oauthButton.addEventListener("click",startOpenRouterOAuth)', source)



if __name__ == "__main__":
    unittest.main()
