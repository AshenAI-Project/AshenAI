"""Tests for evidence-gated provider verification."""
import unittest

from core.provider_verification import apply_verification, verify_provider


class ProviderVerificationTests(unittest.TestCase):
    def test_unreviewed_discovery_never_becomes_free(self):
        result = verify_provider({"adapter_id": "groq"}, None, {"groq"})
        self.assertTrue(result["adapter_available"])
        self.assertFalse(result["billing_verified"])
        self.assertFalse(result["free_eligible_candidate"])
        self.assertEqual(result["billing_classification"], "unverified")

    def test_permanent_free_requires_official_evidence_and_no_paid_path(self):
        review = {
            "reviewed": True,
            "reviewed_at": "2026-12-18",
            "official_docs_url": "https://provider.example/docs/billing",
            "billing_evidence": "https://provider.example/pricing",
            "billing_classification": "permanent_free",
            "payment_method_required": False,
            "paid_overage_possible": False,
        }
        result = verify_provider({"adapter_id": "groq"}, review, {"groq"})
        self.assertTrue(result["billing_verified"])
        self.assertTrue(result["free_eligible_candidate"])
        self.assertEqual(result["free_enrollment"], "manual_allowlist_required")

    def test_card_required_or_paid_overage_blocks_free_candidate(self):
        for field, value in (("payment_method_required", True), ("paid_overage_possible", True)):
            review = {
                "reviewed": True, "reviewed_at": "2026-12-18",
                "official_docs_url": "https://provider.example/docs",
                "billing_evidence": "https://provider.example/pricing",
                "billing_classification": "permanent_free",
                "payment_method_required": False, "paid_overage_possible": False,
            }
            review[field] = value
            self.assertFalse(verify_provider({"adapter_id": "groq"}, review, {"groq"})["free_eligible_candidate"])

    def test_conditional_free_tier_is_verified_but_never_permanently_free(self):
        for provider, docs in (
            ("groq", "https://console.groq.com/docs/billing-faqs"),
            ("sambanova", "https://docs.sambanova.ai/docs/en/models/rate-limits"),
        ):
            review = {
                "reviewed": True,
                "reviewed_at": "2026-12-26",
                "official_docs_url": docs,
                "billing_evidence": docs,
                "billing_classification": "conditional_free",
                "payment_method_required": False,
                "paid_overage_possible": True,
            }
            result = verify_provider({"adapter_id": provider}, review, {provider})
            self.assertTrue(result["billing_verified"])
            self.assertEqual(result["billing_classification"], "conditional_free")
            self.assertFalse(result["free_eligible_candidate"])
            self.assertEqual(result["free_enrollment"], "manual_allowlist_required")

    def test_invalid_or_non_https_evidence_is_not_trusted(self):
        review = {
            "reviewed": True, "reviewed_at": "2026-12-18",
            "official_docs_url": "http://provider.example/docs",
            "billing_evidence": "https://provider.example/pricing",
            "billing_classification": "permanent_free",
            "payment_method_required": False, "paid_overage_possible": False,
        }
        result = verify_provider({"adapter_id": "groq"}, review, {"groq"})
        self.assertFalse(result["billing_verified"])
        self.assertEqual(result["billing_classification"], "unverified")

    def test_unknown_adapter_is_not_integrated_even_with_billing_evidence(self):
        review = {
            "reviewed": True, "reviewed_at": "2026-12-18",
            "official_docs_url": "https://provider.example/docs",
            "billing_evidence": "https://provider.example/pricing",
            "billing_classification": "permanent_free",
            "payment_method_required": False, "paid_overage_possible": False,
        }
        result = verify_provider({"adapter_id": "unknown"}, review, {"groq"})
        self.assertEqual(result["integration_status"], "not_integrated")

    def test_apply_verification_preserves_no_auto_enrollment(self):
        snapshot = {"providers": {"groq": {"adapter_id": "groq", "models": [{"id": "x"}]}}}
        result = apply_verification(snapshot, {"providers": {}}, {"groq"})
        self.assertFalse(result["providers"]["groq"]["models"][0]["routable"])
        self.assertFalse(result["verification_summary"]["automatic_free_enrollment"])
        self.assertEqual(result["providers"]["groq"]["verification"]["billing_classification"], "unverified")


if __name__ == "__main__":
    unittest.main()
