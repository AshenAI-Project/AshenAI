"""Tests for safe upstream provider/model discovery imports."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import provider_intelligence, models
from scripts import refresh_provider_intelligence as refresh


class ProviderIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.open_status = {
            "catalog_updated_at": "2026-12-17",
            "generated_at": "2026-12-17",
            "providers": [
                {"provider": "Groq", "status": "Operational", "free_models_count": 9,
                 "max_context": 131072, "verified_protocols": ["OpenAI Chat Completions"]},
                {"provider": "New API", "status": "Operational", "free_models_count": 2,
                 "base_url": "https://api.example.test/v1", "verified_protocols": ["OpenAI"]},
            ],
        }
        self.catalog = {
            "lastUpdated": "2026-11-15",
            "providers": [
                {"name": "Groq", "category": "inference_provider",
                 "url": "https://groq.com", "baseUrl": "https://api.groq.com/openai/v1",
                 "description": "Free tier", "models": [
                     {"id": "llama-3.3-70b-versatile", "name": "Llama 3.3",
                      "context": "128K", "maxOutput": "8K", "modality": "Text", "rateLimit": "30 RPM"},
                     {"id": "llama-3.3-70b-versatile", "name": "duplicate"},
                 ]},
            ],
        }
        self.evidence = {"sources": [
            {"provider": "Groq", "model": "llama-3.3-70b-versatile",
             "fact": "rateLimit", "value": "30 RPM", "url": "https://console.groq.com/docs/rate-limits"}
        ]}

    def test_merges_sources_without_granting_free_eligibility(self):
        result = refresh.build_snapshot(self.open_status, self.catalog, self.evidence, "now")
        groq = result["providers"]["groq"]
        self.assertEqual(groq["model_count"], 1)
        self.assertEqual(groq["adapter_id"], "groq")
        self.assertEqual(groq["adapter_status"], "native")
        self.assertEqual(groq["health_observation"]["status"], "Operational")
        self.assertEqual(groq["models"][0]["billing_classification"], "unverified")
        self.assertFalse(groq["models"][0]["routable"])
        self.assertFalse(result["policy"]["automatic_free_enrollment"])

    def test_freellm_directory_merges_models_as_unverified_discovery_only(self):
        freellm_providers = [
            {"id": "groq", "name": "Groq", "credit_card_required": "no",
             "free_type": "permanent", "last_verified": "2026-09-29",
             "base_url": "https://api.groq.com/openai/v1"},
            {"id": "new_vendor", "name": "New Vendor", "credit_card_required": "unknown",
             "free_type": "trial", "last_verified": "2026-09-29",
             "base_url": "http://api.example.test/v1"},
        ]
        freellm_models = [
            {"provider_id": "groq", "model_id": "new-groq-model",
             "context_window": 131072, "modalities": ["text"], "rpm": 10,
             "rpd": 100, "tpm": 8000, "deprecated": False},
            {"provider_id": "new_vendor", "model_id": "vendor-model",
             "context_window": 32000, "modalities": ["text"], "deprecated": False},
        ]
        result = refresh.build_snapshot(
            self.open_status, self.catalog, self.evidence, "now",
            freellm_data=freellm_providers, freellm_models=freellm_models,
        )
        groq = result["providers"]["groq"]
        self.assertIn("freellm_apis", groq["sources"])
        self.assertIn("new-groq-model", {model["id"] for model in groq["models"]})
        new_vendor = result["providers"]["new-vendor"]
        self.assertEqual(new_vendor["adapter_status"], "not_implemented")
        self.assertEqual(new_vendor["billing_classification"], "unverified")
        self.assertFalse(new_vendor["models"][0]["routable"])
        self.assertEqual(new_vendor["models"][0]["billing_classification"], "unverified")
        self.assertIsNone(new_vendor["base_url"])
        self.assertEqual(result["sources"]["freellm_apis"]["license"], "MIT")
        self.assertEqual(
            result["sources"]["freellmapi_reference"]["policy"],
            "reference_only_no_catalog_ingestion",
        )

    def test_external_provider_id_merges_into_canonical_display_name(self):
        catalog = {
            **self.catalog,
            "providers": [
                *self.catalog["providers"],
                {
                    "name": "Mistral AI", "category": "inference_provider",
                    "url": "https://mistral.ai", "baseUrl": "https://api.mistral.ai/v1",
                    "models": [{"id": "mistral-small-latest"}],
                },
            ],
        }
        result = refresh.build_snapshot(
            self.open_status, catalog, self.evidence, "now",
            freellm_data=[{"id": "mistral", "name": "Mistral AI"}],
            freellm_models=[{
                "provider_id": "mistral", "model_id": "mistral-large-latest",
                "context_window": 128000, "modalities": ["text"],
            }],
        )
        self.assertIn("mistral-ai", result["providers"])
        self.assertNotIn("mistral", result["providers"])
        provider = result["providers"]["mistral-ai"]
        self.assertEqual(provider["adapter_id"], "mistral")
        self.assertEqual(provider["model_count"], 2)
        self.assertIn("freellm_apis", provider["sources"])

    def test_external_provider_urls_must_be_https_without_embedded_credentials(self):
        self.assertIsNone(refresh.safe_https_url("http://api.example.test/v1"))
        self.assertIsNone(refresh.safe_https_url("https://user:pass@example.test/v1"))
        self.assertEqual(
            refresh.safe_https_url("https://api.example.test/v1"),
            "https://api.example.test/v1",
        )

    def test_freellm_directory_rejects_malformed_roots(self):
        with self.assertRaises(ValueError):
            refresh.build_snapshot(
                self.open_status, self.catalog, self.evidence, "now",
                freellm_data={}, freellm_models=[],
            )

    def test_health_only_provider_is_discoverable_but_not_implemented(self):
        result = refresh.build_snapshot(self.open_status, self.catalog, self.evidence)
        provider = result["providers"]["new-api"]
        self.assertEqual(provider["adapter_status"], "not_implemented")
        self.assertEqual(provider["model_count"], 0)
        self.assertEqual(provider["billing_classification"], "unverified")

    def test_change_report_tracks_new_removed_and_changed_models(self):
        previous = {
            "generated_at": "yesterday",
            "providers": {
                "groq": {
                    "name": "Groq", "category": "inference_provider",
                    "website": "https://groq.com", "base_url": "https://api.groq.com/openai/v1",
                    "description": "Old description", "adapter_id": "groq", "adapter_status": "native",
                    "models": [{"id": "old-model"}, {"id": "removed-model"}],
                },
                "retired": {"name": "Retired", "models": [{"id": "retired-model"}]},
            },
        }
        result = refresh.build_snapshot(self.open_status, self.catalog, self.evidence, "today", previous)
        changes = result["changes"]
        self.assertEqual(changes["previous_generated_at"], "yesterday")
        self.assertIn("new-api", changes["added_providers"])
        self.assertIn("retired", changes["removed_providers"])
        self.assertIn({"provider": "groq", "id": "llama-3.3-70b-versatile"}, changes["added_models"])
        self.assertIn({"provider": "groq", "id": "removed-model"}, changes["removed_models"])
        self.assertIn({"provider": "retired", "id": "retired-model"}, changes["removed_models"])
        self.assertIn("groq", changes["changed_providers"])
        self.assertEqual(changes["summary"]["added_providers"], 1)

    def test_first_snapshot_marks_no_comparison_baseline(self):
        result = refresh.build_snapshot(self.open_status, self.catalog, self.evidence, "today")
        self.assertFalse(result["changes"]["baseline_available"])
        self.assertIsNone(result["changes"]["previous_generated_at"])

    def test_rejects_malformed_upstream_payloads(self):
        with self.assertRaises(ValueError):
            refresh.build_snapshot({}, self.catalog, self.evidence)
        with self.assertRaises(ValueError):
            refresh.build_snapshot(self.open_status, {}, self.evidence)

    def test_reader_returns_safe_fallback_when_snapshot_missing(self):
        provider_intelligence.snapshot.cache_clear()
        with patch.object(provider_intelligence, "SNAPSHOT_PATH", Path("/path/that/does/not/exist")):
            result = provider_intelligence.snapshot()
        provider_intelligence.snapshot.cache_clear()
        self.assertEqual(result["refresh_status"], "unavailable")
        self.assertFalse(result["policy"]["automatic_free_enrollment"])

    def test_discovered_models_extend_native_catalog_but_never_free_allowlist(self):
        payload = {
            "schema_version": 1,
            "providers": {
                "groq": {"adapter_id": "groq", "models": [
                    {"id": "new-discovered-model"},
                    {"id": "openai/gpt-oss-120b"},
                ]}
            },
        }
        with patch.object(provider_intelligence, "snapshot", return_value=payload):
            catalog = models.catalog("groq")
        self.assertIn("new-discovered-model", catalog)
        self.assertIn("openai/gpt-oss-120b", catalog)
        self.assertFalse(models.is_free_model("groq", "new-discovered-model"))
        self.assertFalse(models.is_free_model("groq", "openai/gpt-oss-120b"))

    def test_running_process_reloads_when_snapshot_file_changes(self):
        first = {
            "schema_version": 1, "generated_at": "first",
            "providers": {"groq": {"name": "Groq", "models": []}},
        }
        second = {
            "schema_version": 1, "generated_at": "second-refresh",
            "providers": {"groq": {"name": "Groq", "models": []},
                          "new-provider": {"name": "New Provider", "models": []}},
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "provider-intelligence.json"
            with patch.object(provider_intelligence, "SNAPSHOT_PATH", path):
                provider_intelligence.snapshot.cache_clear()
                path.write_text(json.dumps(first), encoding="utf-8")
                self.assertEqual(provider_intelligence.snapshot()["generated_at"], "first")
                path.write_text(json.dumps(second), encoding="utf-8")
                refreshed = provider_intelligence.snapshot()
                self.assertEqual(refreshed["generated_at"], "second-refresh")
                self.assertIn("new-provider", refreshed["providers"])
                provider_intelligence.snapshot.cache_clear()

    def test_rejects_invalid_provider_container(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "provider-intelligence.json"
            path.write_text(json.dumps({"schema_version": 1, "providers": []}), encoding="utf-8")
            with patch.object(provider_intelligence, "SNAPSHOT_PATH", path):
                provider_intelligence.snapshot.cache_clear()
                result = provider_intelligence.snapshot()
                self.assertEqual(result["refresh_status"], "invalid_snapshot")
                self.assertEqual(result["providers"], {})
                provider_intelligence.snapshot.cache_clear()


if __name__ == "__main__":
    unittest.main()
