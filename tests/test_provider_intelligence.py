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
        self.assertEqual(result["refresh_status"], "not_yet_generated")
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
        self.assertTrue(models.is_free_model("groq", "openai/gpt-oss-120b"))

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
