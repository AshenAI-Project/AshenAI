"""Tests for staging the bundled public website on the single production host."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import site_runtime


class SiteRuntimeTests(unittest.TestCase):
    def make_source(self, root: Path):
        (root / "index.html").write_text("<h1>AshenAI</h1>", encoding="utf-8")
        (root / "robots.txt").write_text("User-agent: *\n", encoding="utf-8")
        (root / "sitemap.xml").write_text("<urlset />", encoding="utf-8")
        (root / "dashboard").mkdir()
        (root / "dashboard" / "index.html").write_text("dashboard-v1", encoding="utf-8")
        (root / "dashboard" / "internal.md").write_text("not a public asset", encoding="utf-8")
        (root / "brand").mkdir()
        (root / "brand" / "icon.svg").write_text("<svg />", encoding="utf-8")
        (root / "private.py").write_text("SECRET = True", encoding="utf-8")
        (root / "bundle.zip").write_bytes(b"not-public")
        (root / "ashenai-website.html").write_text("legacy source", encoding="utf-8")
        (root / "landing-v2-source.html").write_text("reference source", encoding="utf-8")
        (root / "README.txt").write_text("website source documentation", encoding="utf-8")
        (root / "revision").mkdir()
        (root / "revision" / "README.txt").write_text("sample data only", encoding="utf-8")
        (root / "revision" / "index-byok-only.html").write_text("prototype page", encoding="utf-8")

    def test_public_file_filter_excludes_non_site_root_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_source(root)
            files = {relative.as_posix() for _path, relative in site_runtime._public_files(root)}
        self.assertEqual(
            files,
            {"index.html", "robots.txt", "sitemap.xml", "dashboard/index.html", "brand/icon.svg"},
        )

    def test_ensure_site_stages_and_refreshes_local_bundle(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "source"
            site = Path(temp) / "staged" / "site"
            root.mkdir()
            self.make_source(root)
            with (
                patch.object(site_runtime, "WEBSITE_SOURCE_DIR", root),
                patch.dict(os.environ, {"ASHENAI_SITE_DIR": str(site)}),
            ):
                returned = site_runtime.ensure_site()
                self.assertEqual(Path(returned), site)
                self.assertEqual((site / "dashboard/index.html").read_text(), "dashboard-v1")
                self.assertTrue((site / "robots.txt").is_file())
                self.assertFalse((site / "private.py").exists())
                self.assertFalse((site / "bundle.zip").exists())
                self.assertFalse((site / "dashboard/internal.md").exists())
                self.assertFalse((site / "ashenai-website.html").exists())
                self.assertFalse((site / "landing-v2-source.html").exists())
                self.assertFalse((site / "README.txt").exists())
                self.assertFalse((site / "revision").exists())

                marker = site.parent / ".ashenai-website-commit"
                first_fingerprint = marker.read_text("ascii")
                (root / "dashboard/index.html").write_text("dashboard-v2", encoding="utf-8")
                site_runtime.ensure_site()

                self.assertEqual((site / "dashboard/index.html").read_text(), "dashboard-v2")
                self.assertNotEqual(marker.read_text("ascii"), first_fingerprint)

    def test_missing_bundle_preserves_last_known_good_staged_site(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "source"
            site = Path(temp) / "staged" / "site"
            root.mkdir()
            self.make_source(root)
            with (
                patch.object(site_runtime, "WEBSITE_SOURCE_DIR", root),
                patch.dict(os.environ, {"ASHENAI_SITE_DIR": str(site)}),
            ):
                site_runtime.ensure_site()
                (root / "index.html").unlink()
                self.assertEqual(site_runtime.ensure_site(), str(site))
                self.assertTrue((site / "index.html").is_file())

    def test_fingerprint_changes_when_public_content_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_source(root)
            before = site_runtime._site_fingerprint(root)
            (root / "private.py").write_text("SECRET = False", encoding="utf-8")
            self.assertEqual(site_runtime._site_fingerprint(root), before)
            (root / "index.html").write_text("<h1>Updated</h1>", encoding="utf-8")
            self.assertNotEqual(site_runtime._site_fingerprint(root), before)


    def test_failed_refresh_preserves_last_known_good_staged_site(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "source"
            site = Path(temp) / "staged" / "site"
            root.mkdir()
            self.make_source(root)
            with (
                patch.object(site_runtime, "WEBSITE_SOURCE_DIR", root),
                patch.dict(os.environ, {"ASHENAI_SITE_DIR": str(site)}),
            ):
                site_runtime.ensure_site()
                (site / "index.html").write_text("last-known-good", encoding="utf-8")
                (root / "index.html").write_text("new-version", encoding="utf-8")
                with patch.object(
                    site_runtime,
                    "_copy_bundled_site",
                    side_effect=RuntimeError("simulated staging failure"),
                ):
                    returned = site_runtime.ensure_site()
            self.assertEqual(Path(returned), site)
            self.assertEqual((site / "index.html").read_text(encoding="utf-8"), "last-known-good")

    def test_public_file_filter_skips_symlinked_assets(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.make_source(root)
            outside = root / "outside.js"
            outside.write_text("private", encoding="utf-8")
            link = root / "dashboard" / "linked.js"
            try:
                link.symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("Symlinks are not supported on this runner.")
            files = {relative.as_posix() for _path, relative in site_runtime._public_files(root)}
            self.assertNotIn("dashboard/linked.js", files)


if __name__ == "__main__":
    unittest.main()
