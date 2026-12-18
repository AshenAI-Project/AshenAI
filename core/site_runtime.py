"""Stage the bundled public AshenAI website for the same-host aiohttp server.

The website source lives in this repository under website/. No remote archive,
second repository, static host, or API relay is required at runtime.
"""
from __future__ import annotations

import hashlib
import logging
import os
import shutil
import tempfile
from pathlib import Path, PurePosixPath

log = logging.getLogger("ashen.site")
ROOT_EXTENSIONS = {".html", ".css", ".js", ".svg", ".xml", ".txt"}
PUBLIC_EXTENSIONS = ROOT_EXTENSIONS | {".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".woff", ".woff2"}
PUBLIC_DIRECTORIES = {"brand", "images", "dashboard", "guides"}
ROOT_REFERENCE_FILES = {"ashenai-website.html", "landing-v2-source.html", "README.txt"}
WEBSITE_SOURCE_DIR = Path(__file__).resolve().parent.parent / "website"


def _allowed(relative: PurePosixPath) -> bool:
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        return False
    if len(relative.parts) == 1:
        return relative.suffix.lower() in ROOT_EXTENSIONS or relative.name in {"robots.txt", "sitemap.xml"}
    return relative.parts[0] in PUBLIC_DIRECTORIES and relative.suffix.lower() in PUBLIC_EXTENSIONS


def _public_files(source: Path):
    for item in sorted(source.iterdir()):
        if item.is_symlink():
            continue
        if item.is_dir() and item.name in PUBLIC_DIRECTORIES:
            for path in sorted(item.rglob("*")):
                if path.is_file() and not path.is_symlink():
                    relative = PurePosixPath(path.relative_to(source).as_posix())
                    if _allowed(relative):
                        yield path, relative
        elif item.is_file() and item.name not in ROOT_REFERENCE_FILES:
            relative = PurePosixPath(item.name)
            if _allowed(relative):
                yield item, relative


def _site_fingerprint(source: Path) -> str:
    digest = hashlib.sha256()
    for path, relative in _public_files(source):
        digest.update(relative.as_posix().encode("utf-8"))
        digest.update(b"\0")
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        digest.update(b"\0")
    return "bundled-v1:" + digest.hexdigest()


def _copy_bundled_site(site_dir: Path) -> bool:
    source = WEBSITE_SOURCE_DIR
    if not (source / "index.html").is_file():
        return False
    site_dir.mkdir(parents=True, exist_ok=True)
    for path, relative in _public_files(source):
        target = site_dir.joinpath(*relative.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    return (site_dir / "index.html").is_file()


def ensure_site() -> str:
    """Return a staged public site, refreshing atomically when bundled assets change."""
    # Wispbyte's /data mount is reserved for persistent application data and may
    # be read-only. Keep generated static files beside the application.
    default_site_dir = Path(__file__).resolve().parent.parent / ".ashenai" / "site"
    site_dir = Path(os.getenv("ASHENAI_SITE_DIR") or default_site_dir)
    marker = site_dir.parent / ".ashenai-website-commit"
    source = WEBSITE_SOURCE_DIR
    if not (source / "index.html").is_file():
        if (site_dir / "index.html").is_file():
            log.error("Bundled website source is missing; preserving last known-good site")
            return str(site_dir)
        raise RuntimeError("Bundled AshenAI website is missing website/index.html.")

    fingerprint = _site_fingerprint(source)
    if (site_dir / "index.html").is_file():
        try:
            if marker.read_text("ascii").strip() == fingerprint:
                return str(site_dir)
        except OSError:
            pass

    site_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ashenai-site-", dir=site_dir.parent) as temp:
        staged = Path(temp) / "site"
        try:
            if not _copy_bundled_site(staged):
                raise RuntimeError("Bundled website could not be staged.")
        except (OSError, ValueError, RuntimeError) as exc:
            log.warning("Could not stage bundled website: %s", type(exc).__name__)
            if (site_dir / "index.html").is_file():
                return str(site_dir)
            raise RuntimeError("No bundled website or last-known-good site is available.") from exc

        backup = site_dir.with_name(site_dir.name + ".previous")
        if backup.exists():
            shutil.rmtree(backup)
        if site_dir.exists():
            os.replace(site_dir, backup)
        try:
            os.replace(staged, site_dir)
        except Exception:
            if backup.exists() and not site_dir.exists():
                os.replace(backup, site_dir)
            raise
        if backup.exists():
            shutil.rmtree(backup)
        marker.write_text(fingerprint + "\n", encoding="ascii")

    log.info("Prepared bundled AshenAI website at %s", site_dir)
    return str(site_dir)
