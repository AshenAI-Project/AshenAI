"""Download and pin the official standalone Bifrost binary for Wispbyte's Python image.

Wispbyte exposes supported language runtime images rather than arbitrary custom
Dockerfiles. Bifrost is therefore installed as its official single executable
into the persistent /data volume, with SHA-256 verification before execution.
"""
from __future__ import annotations

import hashlib
import logging
import os
import platform
import re
import shutil
import subprocess
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

log = logging.getLogger("ashen.bifrost")
MAX_BINARY_BYTES = 250 * 1024 * 1024
DOWNLOAD_TIMEOUT = 90


def _arch() -> str:
    machine = platform.machine().lower()
    if machine in {"x86_64", "amd64"}:
        return "amd64"
    if machine in {"aarch64", "arm64"}:
        return "arm64"
    raise RuntimeError(f"Unsupported Bifrost host architecture: {machine}")


def _read_checksum(url: str) -> str:
    request = Request(url, headers={"User-Agent": "AshenAI/1.0"})
    with urlopen(request, timeout=20) as response:
        raw = response.read(2048).decode("utf-8", "replace")
    match = re.search(r"\b([0-9a-fA-F]{64})\b", raw)
    if not match:
        raise RuntimeError("Bifrost checksum sidecar did not contain a SHA-256 digest.")
    return match.group(1).lower()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _ensure_binary(binary: Path) -> None:
    version = os.getenv("BIFROST_VERSION", "v2.9.1").strip()
    if not re.fullmatch(r"v\d+\.\d+\.\d+(?:[-.][A-Za-z0-9]+)*", version):
        raise RuntimeError("BIFROST_VERSION must be a pinned semantic version such as v2.9.1.")
    arch = _arch()
    url = f"https://downloads.getmaxim.ai/bifrost/{version}/linux/{arch}/bifrost-http"
    checksum_url = url + ".sha256"
    checksum_file = binary.with_name(binary.name + ".sha256")
    binary.parent.mkdir(parents=True, exist_ok=True)

    expected = None
    try:
        expected = _read_checksum(checksum_url)
        checksum_file.write_text(expected + "\n", encoding="ascii")
    except (HTTPError, URLError, TimeoutError, OSError, UnicodeError, RuntimeError) as exc:
        # A previously verified binary remains usable during a temporary
        # upstream outage; never accept an unverified new download.
        try:
            cached = checksum_file.read_text("ascii").strip().lower()
            if re.fullmatch(r"[0-9a-f]{64}", cached) and binary.is_file() and _sha256(binary) == cached:
                log.warning("Bifrost checksum service unavailable; using the previously verified binary")
                return
        except OSError:
            pass
        raise RuntimeError("Could not obtain a trusted Bifrost SHA-256 checksum.") from exc

    if binary.is_file() and _sha256(binary) == expected:
        try:
            binary.chmod(0o755)
        except OSError:
            pass
        return

    temporary = binary.with_name(binary.name + ".download")
    digest = hashlib.sha256()
    total = 0
    request = Request(url, headers={"User-Agent": "AshenAI/1.0"})
    try:
        with urlopen(request, timeout=DOWNLOAD_TIMEOUT) as response, temporary.open("wb") as output:
            length = response.headers.get("Content-Length")
            if length and int(length) > MAX_BINARY_BYTES:
                raise RuntimeError("Bifrost binary exceeds the configured download limit.")
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_BINARY_BYTES:
                    raise RuntimeError("Bifrost binary exceeds the configured download limit.")
                digest.update(chunk)
                output.write(chunk)
        if total < 1024 * 1024 or digest.hexdigest() != expected:
            raise RuntimeError("Bifrost binary failed its SHA-256 or size check.")
        temporary.chmod(0o755)
        os.replace(temporary, binary)
        log.info("Installed verified Bifrost %s (%s, %.1f MB)", version, arch, total / 1024 / 1024)
    except Exception:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _read_or_create_secrets(path: Path) -> dict[str, str]:
    import json
    import secrets

    try:
        current = json.loads(path.read_text("utf-8"))
        if not isinstance(current, dict):
            current = {}
    except (OSError, ValueError):
        current = {}
    generated = {
        "BIFROST_ENCRYPTION_KEY": secrets.token_hex(32),
        "BIFROST_SETUP_TOKEN": secrets.token_urlsafe(48),
        "BIFROST_ADMIN_USERNAME": "ashenai-admin",
        "BIFROST_ADMIN_PASSWORD": secrets.token_urlsafe(48),
        "BIFROST_VIRTUAL_KEY": "sk-bf-" + secrets.token_hex(24),
        "DASHBOARD_BIFROST_VIRTUAL_KEY": "sk-bf-" + secrets.token_hex(24),
    }
    for key, value in generated.items():
        if not isinstance(current.get(key), str) or not current[key]:
            current[key] = os.getenv(key) or value
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(current), encoding="utf-8")
    try:
        temporary.chmod(0o600)
    except OSError:
        pass
    os.replace(temporary, path)
    return {key: os.getenv(key) or str(current[key]) for key in generated}


def start() -> subprocess.Popen:
    """Start Bifrost, wait for health, and fail closed if it is unavailable."""
    data_dir = Path(os.getenv("BIFROST_APP_DIR", "/data/bifrost"))
    data_dir.mkdir(parents=True, exist_ok=True)
    binary = Path(os.getenv("BIFROST_BIN", str(data_dir / "bin" / "bifrost-http")))
    _ensure_binary(binary)
    secrets_file = Path(os.getenv("BIFROST_SECRET_FILE", "/data/.ashenai-bifrost-secrets.json"))
    values = _read_or_create_secrets(secrets_file)
    os.environ.update(values)

    template = Path(__file__).resolve().parent.parent / "bifrost" / "single-host-config.json"
    if not template.is_file():
        raise RuntimeError("Bifrost single-host config template is missing.")
    config_path = data_dir / "config.json"
    shutil.copyfile(template, config_path)
    try:
        config_path.chmod(0o600)
    except OSError:
        pass

    port = int(os.getenv("BIFROST_PORT", "8080"))
    host = "127.0.0.1"
    os.environ.update({
        "APP_DIR": str(data_dir),
        "APP_HOST": host,
        "APP_PORT": str(port),
        "GOGC": os.getenv("BIFROST_GOGC", "100"),
        "GOMEMLIMIT": os.getenv("BIFROST_GOMEMLIMIT", "3GiB"),
    })
    process = subprocess.Popen(
        [
            str(binary), "-app-dir", str(data_dir), "-port", str(port),
            "-host", host, "-log-level", "info", "-log-style", "json",
        ],
        env=os.environ.copy(),
        stdin=subprocess.DEVNULL,
    )
    health_url = f"http://{host}:{port}/health"
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Bifrost exited during startup (code {process.returncode}).")
        try:
            with urlopen(health_url, timeout=2) as response:
                if response.status == 200:
                    log.info("Bifrost is healthy on loopback port %s", port)
                    return process
        except (URLError, TimeoutError, OSError):
            pass
        time.sleep(1)
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
    raise RuntimeError("Bifrost did not become healthy within 60 seconds.")


async def monitor(bot: object, interval: float = 5.0) -> None:
    """Restart Bifrost if it exits while the Discord bot remains online."""
    import asyncio

    delay = interval
    while not bot.is_closed():
        process = getattr(bot, "bifrost_process", None)
        if process is not None and process.poll() is not None:
            log.error("Bifrost exited unexpectedly; restarting the local gateway")
            try:
                replacement = await asyncio.to_thread(start)
                bot.bifrost_process = replacement
                delay = interval
                log.info("Bifrost recovery completed")
            except Exception as exc:
                log.error("Bifrost recovery failed (%s); retrying in %.0fs", type(exc).__name__, delay)
                await asyncio.sleep(delay)
                delay = min(60.0, delay * 2)
                continue
        await asyncio.sleep(interval)


def stop(process: subprocess.Popen | None) -> None:
    if not process or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)
