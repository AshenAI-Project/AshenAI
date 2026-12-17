"""Fetch and stage the static AshenAI website into the same Wispbyte server.

Only public website assets are extracted. Cloudflare Pages Functions are
intentionally excluded because the aiohttp app now serves API/auth routes.
"""
from __future__ import annotations

import logging
import os
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from urllib.error import URLError
from urllib.request import Request, urlopen

log = logging.getLogger("ashen.site")
WEBSITE_COMMIT = "76283af710372c2d7ec212ffd003cf1ec8ef84c8"
SITE_MARKER = WEBSITE_COMMIT + ":ashenai-wispbyte-consistency-polish-v5"
WEBSITE_ARCHIVE = f"https://codeload.github.com/resheeruu/ashenai-website/zip/{WEBSITE_COMMIT}"
MAX_ARCHIVE_BYTES = 200 * 1024 * 1024
MAX_SITE_BYTES = 250 * 1024 * 1024
MAX_FILE_BYTES = 30 * 1024 * 1024
ROOT_EXTENSIONS = {".html", ".css", ".js", ".svg", ".xml", ".txt"}
PUBLIC_DIRECTORIES = {"brand", "images", "dashboard", "guides", "revision"}


def _allowed(relative: PurePosixPath) -> bool:
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        return False
    if len(relative.parts) == 1:
        return relative.suffix.lower() in ROOT_EXTENSIONS or relative.name in {"robots.txt", "sitemap.xml"}
    return relative.parts[0] in PUBLIC_DIRECTORIES


def _extract(archive_path: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    total = 0
    with zipfile.ZipFile(archive_path) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            source = PurePosixPath(info.filename)
            if len(source.parts) < 2:
                continue
            relative = PurePosixPath(*source.parts[1:])
            if not _allowed(relative):
                continue
            mode = info.external_attr >> 16
            if mode & 0o170000 == 0o120000:
                continue
            if info.file_size <= 0 or info.file_size > MAX_FILE_BYTES:
                continue
            total += info.file_size
            if total > MAX_SITE_BYTES:
                raise RuntimeError("AshenAI website archive exceeds the extraction size limit.")
            target = destination.joinpath(*relative.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source_file, target.open("wb") as target_file:
                copied = 0
                while True:
                    chunk = source_file.read(1024 * 1024)
                    if not chunk:
                        break
                    copied += len(chunk)
                    if copied > MAX_FILE_BYTES:
                        raise RuntimeError("A website asset exceeded the extraction size limit.")
                    target_file.write(chunk)
            if copied != info.file_size:
                raise RuntimeError("Website asset size did not match its archive metadata.")
    if not (destination / "index.html").is_file():
        raise RuntimeError("The downloaded AshenAI website did not contain index.html.")


def _overlay_managed_dashboard_assets(destination: Path) -> None:
    """Overlay AshenAI-owned dashboard key management assets on the pinned site bundle."""
    source = Path(__file__).resolve().parent.parent / "website" / "dashboard"
    target = destination / "dashboard"
    for name in ("providers.html", "providers.js"):
        candidate = source / name
        if candidate.is_file():
            target.mkdir(parents=True, exist_ok=True)
            shutil.copy2(candidate, target / name)


def _download_archive(destination: Path) -> None:
    request = Request(WEBSITE_ARCHIVE, headers={"User-Agent": "AshenAI/1.0"})
    with urlopen(request, timeout=60) as response, destination.open("wb") as output:
        length = response.headers.get("Content-Length")
        if length and int(length) > MAX_ARCHIVE_BYTES:
            raise RuntimeError("AshenAI website archive exceeds the download size limit.")
        total = 0
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_ARCHIVE_BYTES:
                raise RuntimeError("AshenAI website archive exceeds the download size limit.")
            output.write(chunk)


def _fallback_from_repository(site_dir: Path) -> bool:
    source = Path(__file__).resolve().parent.parent / "website"
    index_file = source / "index.html"
    if not index_file.is_file():
        index_file = source / "ashenai-website.html"
    if not index_file.is_file():
        return False
    site_dir.mkdir(parents=True, exist_ok=True)
    for item in source.iterdir():
        if item.name in {"functions", "ashenai-website.html", "ashenai-assets.zip", "AshenAI_Website.zip", "ashenai-website.zip"}:
            continue
        target = site_dir / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True)
        elif item.is_file() and (item.suffix.lower() in ROOT_EXTENSIONS):
            shutil.copy2(item, target)
    shutil.copy2(index_file, site_dir / "index.html")
    return True


def ensure_site() -> str:
    """Return a ready static-site directory, updating it atomically when needed."""
    # /data is mounted read-only on Wispbyte. Keep generated website assets
    # beside the application instead; the persistent SQLite database remains
    # independently configured under DB_PATH (commonly /data/...).
    default_site_dir = Path(__file__).resolve().parent.parent / ".ashenai" / "site"
    site_dir = Path(os.getenv("ASHENAI_SITE_DIR") or default_site_dir)
    marker = site_dir.parent / ".ashenai-website-commit"
    if (site_dir / "index.html").is_file():
        try:
            if marker.read_text("ascii").strip() == SITE_MARKER:
                return str(site_dir)
        except OSError:
            pass

    site_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ashenai-site-", dir=site_dir.parent) as temp:
        temp_path = Path(temp)
        archive_path = temp_path / "website.zip"
        extracted = temp_path / "site"
        try:
            _download_archive(archive_path)
            _extract(archive_path, extracted)
            _overlay_managed_dashboard_assets(extracted)
        except (URLError, TimeoutError, OSError, ValueError, zipfile.BadZipFile, RuntimeError) as exc:
            log.warning("Could not refresh the website bundle: %s", type(exc).__name__)
            if (site_dir / "index.html").is_file():
                # Keep the last known-good site, but do not mark it as the new
                # commit: the next startup must retry the failed refresh.
                _overlay_managed_dashboard_assets(site_dir)
                return str(site_dir)
            fallback = temp_path / "fallback"
            if _fallback_from_repository(fallback):
                if site_dir.exists():
                    shutil.rmtree(site_dir)
                shutil.copytree(fallback, site_dir)
                marker.write_text("repository-fallback\n", encoding="ascii")
                log.warning("Serving the bundled repository website fallback")
                return str(site_dir)
            raise RuntimeError("No website bundle is available; single-host startup cannot continue.") from exc

        backup = site_dir.with_name(site_dir.name + ".previous")
        if backup.exists():
            shutil.rmtree(backup)
        if site_dir.exists():
            os.replace(site_dir, backup)
        try:
            os.replace(extracted, site_dir)
        except Exception:
            if backup.exists() and not site_dir.exists():
                os.replace(backup, site_dir)
            raise
        if backup.exists():
            shutil.rmtree(backup)
        marker.write_text(SITE_MARKER + "\n", encoding="ascii")
    log.info("Prepared AshenAI website bundle at %s (commit %s with local provider-key UI)", site_dir, WEBSITE_COMMIT[:12])
    return str(site_dir)
