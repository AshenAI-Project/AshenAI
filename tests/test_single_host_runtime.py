import tempfile
import unittest
import zipfile
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from unittest.mock import patch

from bot import openrouter_oauth
from core import bifrost_runtime, config, site_runtime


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

    def test_bifrost_architecture_mapping(self):
        with patch.object(bifrost_runtime.platform, "machine", return_value="x86_64"):
            self.assertEqual(bifrost_runtime._arch(), "amd64")
        with patch.object(bifrost_runtime.platform, "machine", return_value="aarch64"):
            self.assertEqual(bifrost_runtime._arch(), "arm64")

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
