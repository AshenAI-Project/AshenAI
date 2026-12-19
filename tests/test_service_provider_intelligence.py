"""Service-specific provider discovery must never cross-enable capabilities."""
import unittest

from core.providers.intelligence import service_catalog, _safe_https


class ServiceProviderIntelligenceTests(unittest.TestCase):
    def test_chat_discovery_is_separate_from_media_catalogs(self):
        snapshot = {
            "refresh_status": "available",
            "generated_at": "2026-12-19T00:00:00Z",
            "providers": {
                "groq": {
                    "name": "Groq", "adapter_id": "groq", "adapter_status": "native",
                    "model_count": 1, "billing_classification": "unverified",
                    "models": [{"id": "llama-3.3", "modality": "Text", "routable": False}],
                },
                "unknown": {
                    "name": "Unknown", "adapter_id": None, "adapter_status": "not_implemented",
                    "model_count": 1, "models": [{"id": "unknown-model"}],
                },
            },
        }
        result = service_catalog(snapshot)
        self.assertEqual({item["id"] for item in result["chat"]["providers"]}, {"groq", "unknown"})
        self.assertEqual(result["chat"]["providerCount"], 2)
        self.assertEqual(result["chat"]["providers"][0]["connectionStatus"], "connectable")
        self.assertEqual(result["chat"]["providers"][1]["connectionStatus"], "discovery_only")
        self.assertNotIn("groq", {item["id"] for item in result["image"]["providers"]})
        self.assertNotIn("groq", {item["id"] for item in result["voice"]["providers"]})

    def test_image_catalog_only_connects_native_image_adapters(self):
        result = service_catalog({})
        image = {item["id"]: item for item in result["image"]["providers"]}
        self.assertTrue({"cloudflare", "zhipu", "aihorde", "fal"}.issubset(image))
        self.assertEqual(image["cloudflare"]["connectionStatus"], "connectable")
        self.assertEqual(image["fal"]["connectionStatus"], "connectable")
        self.assertEqual(image["fal"]["adapterStatus"], "native")
        self.assertEqual(image["fal"]["models"][0]["id"], "fal-ai/flux/schnell")
        self.assertEqual(image["fal"]["billingClassification"], "usage_based")
        self.assertEqual(image["fal"]["freeEligibility"], "not_free_allowlisted")
        self.assertEqual(image["runware"]["connectionStatus"], "discovery_only")

    def test_voice_catalog_preserves_fixed_great_sage_voice(self):
        result = service_catalog({})
        voice = {item["id"]: item for item in result["voice"]["providers"]}
        self.assertEqual(voice["deepgram"]["connectionStatus"], "connectable")
        self.assertEqual([item["id"] for item in voice["deepgram"]["models"]], ["flux-cliff-en"])
        self.assertTrue(all(item["greatSageVoiceLocked"] for item in voice.values()))
        self.assertEqual(voice["elevenlabs"]["connectionStatus"], "discovery_only")
        self.assertEqual(voice["elevenlabs"]["models"], [])
        self.assertTrue(result["policy"]["greatSageVoiceLocked"])

    def test_untrusted_catalog_urls_reject_non_https_and_credentials(self):
        self.assertIsNone(_safe_https("http://example.test"))
        self.assertIsNone(_safe_https("https://user:pass@example.test/docs"))
        self.assertIsNone(_safe_https("javascript:alert(1)"))
        self.assertEqual(_safe_https("https://example.test/docs"), "https://example.test/docs")

    def test_malformed_snapshot_metadata_is_sanitized(self):
        result = service_catalog({
            "generated_at": {"unexpected": "object"},
            "providers": {
                "groq": {
                    "name": "Groq",
                    "adapter_id": "x" * 200,
                    "adapter_status": "native",
                    "models": [],
                }
            },
        })
        self.assertIsNone(result["chat"]["generatedAt"])
        self.assertEqual(len(result["chat"]["providers"][0]["adapterId"]), 80)

    def test_candidate_documentation_urls_are_https(self):
        result = service_catalog({})
        for service in ("image", "voice"):
            for item in result[service]["providers"]:
                url = item.get("documentationUrl")
                if url:
                    self.assertTrue(url.startswith("https://"))
        for item in result["chat"]["providers"]:
            url = item.get("website")
            if url:
                self.assertTrue(url.startswith("https://"))


if __name__ == "__main__":
    unittest.main()
