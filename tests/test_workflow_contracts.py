import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ProviderIntelligenceWorkflowContractTests(unittest.TestCase):
    def test_pr_creation_failure_provides_manual_compare_fallback(self):
        workflow = (ROOT / ".github" / "workflows" / "provider-intelligence.yml").read_text(encoding="utf-8")
        self.assertIn("if gh pr create", workflow)
        self.assertIn("GitHub Actions cannot create pull requests", workflow)
        self.assertIn("Provider-intelligence snapshot branch:", workflow)
        self.assertIn("compare/main...", workflow)
        self.assertIn("client_payload[ref]=$branch", workflow)

    def test_snapshot_workflow_never_auto_enrolls_models(self):
        workflow = (ROOT / ".github" / "workflows" / "provider-intelligence.yml").read_text(encoding="utf-8")
        self.assertIn('data["policy"]["automatic_free_enrollment"] is False', workflow)
        self.assertIn("not model[\"routable\"]", workflow)
        self.assertIn('provider["verification"]["free_enrollment"] == "manual_allowlist_required"', workflow)


if __name__ == "__main__":
    unittest.main()
