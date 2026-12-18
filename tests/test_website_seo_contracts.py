import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class WebsiteSeoContractsTests(unittest.TestCase):
    def test_every_dashboard_page_is_explicitly_noindex(self):
        pages = sorted((ROOT / "website" / "dashboard").glob("*.html"))
        self.assertGreaterEqual(len(pages), 10)
        for page in pages:
            with self.subTest(page=page.name):
                html = page.read_text(encoding="utf-8").lower()
                self.assertRegex(
                    html,
                    r'<meta\s+name=["\']robots["\']\s+content=["\'][^"\']*noindex[^"\']*["\']',
                )

    def test_robots_allows_dashboard_noindex_to_be_seen_but_blocks_private_endpoints(self):
        robots = (ROOT / "website" / "robots.txt").read_text(encoding="utf-8")
        self.assertNotIn("Disallow: /dashboard/", robots)
        for path in ("/api/", "/auth/", "/healthz", "/readyz"):
            self.assertIn("Disallow: " + path, robots)

    def test_sitemap_contains_only_public_pages(self):
        tree = ET.parse(ROOT / "website" / "sitemap.xml")
        locations = [node.text or "" for node in tree.findall(".//{*}loc")]
        self.assertGreaterEqual(len(locations), 8)
        for location in locations:
            with self.subTest(location=location):
                self.assertNotIn("/dashboard/", location)
                self.assertNotIn("/api/", location)
                self.assertNotIn("/auth/", location)

    def test_homepage_description_and_web_schema_are_accurate(self):
        html = (ROOT / "website" / "index.html").read_text(encoding="utf-8")
        self.assertIn("A Discord AI companion for your own provider keys", html)
        self.assertIn('"@type":"WebSite"', html)
        self.assertIn("explicit Free and Paid model modes", html)
        self.assertIn('rel="canonical"', html)

    def test_provider_guide_metadata_does_not_promise_free_keys(self):
        guide_dir = ROOT / "website" / "guides"
        pages = sorted(guide_dir.glob("*.html"))
        self.assertGreaterEqual(len(pages), 5)
        for page in pages:
            with self.subTest(page=page.name):
                html = page.read_text(encoding="utf-8").lower()
                self.assertNotIn("how to get a free", html)
                self.assertNotIn("free api key guides", html)


if __name__ == "__main__":
    unittest.main()
