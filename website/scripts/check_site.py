#!/usr/bin/env python3
"""Dependency-free validation for local HTML/CSS assets in the static site."""
from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
import re
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SKIP_SCHEMES = {"http", "https", "mailto", "tel", "data", "javascript"}
errors: list[str] = []
checked = 0


class RefParser(HTMLParser):
    def __init__(self, source: Path) -> None:
        super().__init__(convert_charrefs=True)
        self.source = source

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        global checked
        values = dict(attrs)
        for attr in ("href", "src", "poster"):
            value = values.get(attr)
            if not value:
                continue
            parsed = urlsplit(value.strip())
            if parsed.scheme.lower() in SKIP_SCHEMES or value.startswith("#"):
                continue
            if parsed.netloc:
                continue
            target = unquote(parsed.path)
            if not target:
                continue
            candidate = (self.source.parent / target).resolve() if not target.startswith("/") else (ROOT / target.lstrip("/")).resolve()
            try:
                candidate.relative_to(ROOT.resolve())
            except ValueError:
                errors.append(f"{self.source.relative_to(ROOT)}: reference escapes site root: {value}")
                continue
            if candidate.is_dir():
                candidate = candidate / "index.html"
            checked += 1
            if not candidate.is_file():
                errors.append(f"{self.source.relative_to(ROOT)}: missing {attr} target: {value}")


def main() -> int:
    global checked
    html_files = sorted(ROOT.rglob("*.html"))
    if not html_files:
        print("ERROR: no HTML pages found")
        return 1

    for html_file in html_files:
        parser = RefParser(html_file)
        try:
            parser.feed(html_file.read_text(encoding="utf-8"))
            parser.close()
        except Exception as exc:  # noqa: BLE001 - report validation failures
            errors.append(f"{html_file.relative_to(ROOT)}: parse/read error: {exc}")

    for css_file in sorted(ROOT.rglob("*.css")):
        content = css_file.read_text(encoding="utf-8")
        for match in re.finditer(r"url\((?:['\"])?([^'\")]+)", content):
            value = match.group(1).strip()
            parsed = urlsplit(value)
            if parsed.scheme.lower() in SKIP_SCHEMES or value.startswith("#") or parsed.netloc:
                continue
            candidate = (css_file.parent / unquote(parsed.path)).resolve()
            try:
                candidate.relative_to(ROOT.resolve())
            except ValueError:
                errors.append(f"{css_file.relative_to(ROOT)}: CSS URL escapes site root: {value}")
                continue
            checked += 1
            if not candidate.is_file():
                errors.append(f"{css_file.relative_to(ROOT)}: missing CSS asset: {value}")

    sitemap = ROOT / "sitemap.xml"
    if sitemap.is_file():
        try:
            tree = ET.parse(sitemap)
            namespace = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
            locations = [node.text.strip() for node in tree.getroot().findall(f".//{namespace}loc") if node.text]
            if not locations:
                errors.append("sitemap.xml: no <loc> entries found")
            if len(locations) != len(set(locations)):
                errors.append("sitemap.xml: duplicate URL entries found")
            for location in locations:
                parsed = urlsplit(location)
                if parsed.scheme != "https" or parsed.netloc != "ashenai.freesrv.com":
                    errors.append(f"sitemap.xml: unexpected canonical host or scheme: {location}")
                    continue
                target = unquote(parsed.path).lstrip("/") or "index.html"
                candidate = (ROOT / target).resolve()
                try:
                    candidate.relative_to(ROOT.resolve())
                except ValueError:
                    errors.append(f"sitemap.xml: URL escapes website root: {location}")
                    continue
                if candidate.is_dir():
                    candidate = candidate / "index.html"
                if not candidate.is_file():
                    errors.append(f"sitemap.xml: URL has no local page: {location}")
        except (ET.ParseError, OSError) as exc:
            errors.append(f"sitemap.xml: parse/read error: {exc}")

    robots = ROOT / "robots.txt"
    if robots.is_file():
        robots_text = robots.read_text(encoding="utf-8")
        if "https://ashenai.freesrv.com/sitemap.xml" not in robots_text:
            errors.append("robots.txt: sitemap directive is missing")
        # Dashboard HTML must be crawlable so search engines can read its
        # noindex directives. Keep API/auth/health endpoints disallowed.
        if "Disallow: /dashboard/" in robots_text:
            errors.append("robots.txt: dashboard must be crawlable so noindex directives can be read")
        for private_path in ("/api/", "/auth/", "/healthz", "/readyz"):
            if f"Disallow: {private_path}" not in robots_text:
                errors.append(f"robots.txt: private endpoint exclusion is missing for {private_path}")

        for dashboard_page in sorted((ROOT / "dashboard").glob("*.html")):
            page_text = dashboard_page.read_text(encoding="utf-8").lower()
            if 'name="robots"' not in page_text or "noindex" not in page_text:
                errors.append(f"{dashboard_page.relative_to(ROOT)}: noindex directive is missing")

    if errors:
        print(f"FAILED: {len(errors)} broken reference(s) across {len(html_files)} HTML files")
        for error in errors:
            print(f" - {error}")
        return 1

    print(f"OK: checked {len(html_files)} HTML pages and {checked} local references")
    print("NOTE: external links, JavaScript runtime behavior, and dashboard API integration are not tested.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
