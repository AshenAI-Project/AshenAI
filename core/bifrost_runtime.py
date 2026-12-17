"""Managed Bifrost child process for the single-host production image.

Bifrost is mandatory when SINGLE_HOST_MODE=1. Secrets are generated once and
stored with owner-only permissions on the persistent /data volume.
"""
from __future__ import annotations

import json
import logging
import os
import secrets
import shutil
import subprocess
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

log = logging.getLogger("ashen.bifrost")


def _read_or_create_secrets(path: Path) -> dict[str, str]:
    try:
        current = json.loads(path.read_text("utf-8"))
        if not isinstance(current, dict):
            current = {}
    except (OSError, ValueError):
        current = {}
    generated = {
        "BIFROST_ENCRYPTION_KEY": secrets.token_urlsafe(48),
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
    binary = Path(os.getenv("BIFROST_BIN", "/usr/local/bin/bifrost"))
    if not binary.is_file():
        raise RuntimeError("SINGLE_HOST_MODE requires the bundled Bifrost binary.")
    data_dir = Path(os.getenv("BIFROST_APP_DIR", "/data/bifrost"))
    data_dir.mkdir(parents=True, exist_ok=True)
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
