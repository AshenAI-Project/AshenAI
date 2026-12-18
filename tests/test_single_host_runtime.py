import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from bot import openrouter_oauth
from core import config, site_runtime


class SingleHostRuntimeTests(unittest.TestCase):

    def test_docker_image_keeps_required_single_host_website_source(self):
        root = Path(__file__).resolve().parents[1]
        dockerignore = (root / ".dockerignore").read_text(encoding="utf-8")
        dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")
        dockerignore_lines = set(dockerignore.splitlines())
        self.assertNotIn("website/", dockerignore_lines)
        self.assertNotIn("website/*", dockerignore_lines)
        self.assertIn("website/revision/", dockerignore)
        self.assertIn("!website/ashenai-assets.zip", dockerignore)
        self.assertIn("RUN test -f website/index.html", dockerfile)
        self.assertIn("test -f website/dashboard/index.html", dockerfile)

    def test_site_allowlist_accepts_public_assets_only(self):
        from pathlib import PurePosixPath

        self.assertTrue(site_runtime._allowed(PurePosixPath("index.html")))
        self.assertTrue(site_runtime._allowed(PurePosixPath("dashboard/providers.js")))
        self.assertTrue(site_runtime._allowed(PurePosixPath("brand/logo.svg")))
        self.assertFalse(site_runtime._allowed(PurePosixPath("functions/api/[[path]].js")))
        self.assertFalse(site_runtime._allowed(PurePosixPath("../secrets.txt")))
        self.assertFalse(site_runtime._allowed(PurePosixPath("/etc/passwd")))

    def test_bundled_site_stages_public_assets_and_excludes_deployment_files(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "website"
            (source / "dashboard").mkdir(parents=True)
            (source / "functions").mkdir()
            (source / "brand").mkdir()
            (source / "index.html").write_text("<h1>AshenAI</h1>", encoding="utf-8")
            (source / "dashboard" / "providers.js").write_text("window.location.origin", encoding="utf-8")
            (source / "brand" / "logo.svg").write_text("<svg/>", encoding="utf-8")
            (source / "functions" / "api.js").write_text("must not ship", encoding="utf-8")
            (source / "README.md").write_text("documentation, not public runtime", encoding="utf-8")
            with patch.object(site_runtime, "WEBSITE_SOURCE_DIR", source):
                destination = Path(temp) / "staged"
                self.assertTrue(site_runtime._copy_bundled_site(destination))
                self.assertEqual((destination / "index.html").read_text(encoding="utf-8"), "<h1>AshenAI</h1>")
                self.assertTrue((destination / "dashboard" / "providers.js").is_file())
                self.assertTrue((destination / "brand" / "logo.svg").is_file())
                self.assertFalse((destination / "functions").exists())
                self.assertFalse((destination / "README.md").exists())

    def test_ensure_site_uses_bundled_source_and_refreshes_when_assets_change(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "website"
            (source / "dashboard").mkdir(parents=True)
            (source / "index.html").write_text("<h1>v1</h1>", encoding="utf-8")
            (source / "dashboard" / "index.html").write_text("<h1>dashboard</h1>", encoding="utf-8")
            site = root / "runtime-site"
            with patch.object(site_runtime, "WEBSITE_SOURCE_DIR", source):
                with patch.dict(os.environ, {"ASHENAI_SITE_DIR": str(site)}):
                    first = Path(site_runtime.ensure_site())
                    self.assertEqual((first / "index.html").read_text(encoding="utf-8"), "<h1>v1</h1>")
                    first_marker = (root / ".ashenai-website-commit").read_text(encoding="ascii")
                    (source / "index.html").write_text("<h1>v2</h1>", encoding="utf-8")
                    second = Path(site_runtime.ensure_site())
                    second_marker = (root / ".ashenai-website-commit").read_text(encoding="ascii")
            self.assertEqual((second / "index.html").read_text(encoding="utf-8"), "<h1>v2</h1>")
            self.assertNotEqual(first_marker, second_marker)

    def test_missing_bundle_preserves_last_known_good_site_and_marker(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            site = root / "site"
            site.mkdir()
            (site / "index.html").write_text("<h1>last known good</h1>", encoding="utf-8")
            marker = root / ".ashenai-website-commit"
            marker.write_text("previous-fingerprint\n", encoding="ascii")
            missing_source = root / "missing-website"
            with patch.object(site_runtime, "WEBSITE_SOURCE_DIR", missing_source):
                with patch.dict(os.environ, {"ASHENAI_SITE_DIR": str(site)}):
                    result = site_runtime.ensure_site()
            self.assertEqual(Path(result), site)
            self.assertEqual(marker.read_text(encoding="ascii"), "previous-fingerprint\n")
            self.assertEqual((site / "index.html").read_text(encoding="utf-8"), "<h1>last known good</h1>")

    def test_openrouter_user_id_validation(self):
        self.assertEqual(openrouter_oauth._user_id("123456789"), 123456789)
        self.assertIsNone(openrouter_oauth._user_id(None))
        self.assertIsNone(openrouter_oauth._user_id("abc"))
        self.assertIsNone(openrouter_oauth._user_id("0"))
        self.assertIsNone(openrouter_oauth._user_id("9" * 30))

    def test_openrouter_gateway_auth_uses_constant_time_secret_check(self):
        request = SimpleNamespace(headers={"Authorization": "Bearer local-secret"})
        with patch.object(config, "GATEWAY_AUTH_SECRET", "local-secret"):
            self.assertTrue(openrouter_oauth._authorized(request))
        request.headers["Authorization"] = "Bearer wrong-secret"
        with patch.object(config, "GATEWAY_AUTH_SECRET", "local-secret"):
            self.assertFalse(openrouter_oauth._authorized(request))


if __name__ == "__main__":
    unittest.main()
