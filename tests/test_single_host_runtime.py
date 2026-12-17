import os
import tempfile
import unittest
import zipfile
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from unittest.mock import patch

from bot import openrouter_oauth
from core import config, site_runtime


class SingleHostRuntimeTests(unittest.TestCase):
    def test_site_allowlist_accepts_public_assets_only(self):
        self.assertTrue(site_runtime._allowed(PurePosixPath("index.html")))
        self.assertTrue(site_runtime._allowed(PurePosixPath("dashboard/providers.js")))
        self.assertTrue(site_runtime._allowed(PurePosixPath("brand/logo.svg")))
        self.assertFalse(site_runtime._allowed(PurePosixPath("functions/api/[[path]].js")))
        self.assertFalse(site_runtime._allowed(PurePosixPath("../secrets.txt")))
        self.assertFalse(site_runtime._allowed(PurePosixPath("/etc/passwd")))

    def test_site_extraction_excludes_pages_functions_and_traversal(self):
        with tempfile.TemporaryDirectory() as temp:
            archive_path = Path(temp) / "site.zip"
            output = Path(temp) / "site"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("website-main/index.html", "<h1>AshenAI</h1>")
                archive.writestr("website-main/dashboard/providers.js", "window.location.origin")
                archive.writestr("website-main/brand/logo.svg", "<svg/>")
                archive.writestr("website-main/functions/api/index.js", "secret proxy implementation")
                archive.writestr("website-main/../../escape.txt", "must not escape")
                archive.writestr("website-main/README.md", "not a public asset")
            site_runtime._extract(archive_path, output)
            self.assertTrue((output / "index.html").is_file())
            self.assertTrue((output / "dashboard/providers.js").is_file())
            self.assertTrue((output / "brand/logo.svg").is_file())
            self.assertFalse((output / "functions").exists())
            self.assertFalse((output / "README.md").exists())
            self.assertFalse((Path(temp) / "escape.txt").exists())


    def test_repository_fallback_uses_current_site_and_includes_dashboard_runtime(self):
        source = Path(site_runtime.__file__).resolve().parent.parent / "website"
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / "site"
            self.assertTrue(site_runtime._fallback_from_repository(destination))
            self.assertEqual(
                (destination / "index.html").read_text(encoding="utf-8"),
                (source / "index.html").read_text(encoding="utf-8"),
            )
            for relative in (
                "site-shell.js",
                "site-shell.css",
                "dashboard/api.js",
                "dashboard/config.js",
                "dashboard/shared-shell.js",
            ):
                self.assertTrue((destination / relative).is_file(), relative)

    def test_failed_site_refresh_does_not_mark_stale_bundle_current(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            site = root / "site"
            site.mkdir()
            (site / "index.html").write_text("<h1>last known good</h1>", encoding="utf-8")
            marker = root / ".ashenai-website-commit"
            marker.write_text("previous-commit:marker\n", encoding="ascii")
            with patch.dict(os.environ, {"ASHENAI_SITE_DIR": str(site)}):
                with patch.object(site_runtime, "_download_archive", side_effect=OSError("offline")):
                    result = site_runtime.ensure_site()
            self.assertEqual(Path(result), site)
            self.assertEqual(marker.read_text(encoding="ascii"), "previous-commit:marker\n")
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
