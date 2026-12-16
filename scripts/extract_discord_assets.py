"""Extract only Discord-ready ai_* emoji from the original AshenAI asset pack.

The source archive is kept intact. Files are flattened into bot/assets/discord-emoji
because Discord application emoji require a simple, stable filename namespace.
No paths from the ZIP are trusted and unrelated website/provider art is ignored.
"""
from __future__ import annotations

import argparse
import re
import zipfile
from pathlib import Path, PurePosixPath

SUPPORTED = {".png", ".gif", ".jpg", ".jpeg", ".webp"}
MAX_FILE_BYTES = 256 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024
EMOJI_NAME = re.compile(r"^ai_[A-Za-z0-9_]{1,29}$")


def extract(source: Path, destination: Path) -> list[str]:
    destination.mkdir(parents=True, exist_ok=True)
    extracted: list[str] = []
    total = 0
    seen: set[str] = set()
    with zipfile.ZipFile(source) as archive:
        for info in archive.infolist():
            member = PurePosixPath(info.filename)
            name = member.name
            if info.is_dir() or not name.lower().startswith("ai_"):
                continue
            if member.is_absolute() or ".." in member.parts:
                continue
            if Path(name).suffix.lower() not in SUPPORTED or not EMOJI_NAME.fullmatch(Path(name).stem):
                continue
            if name in seen:
                continue
            if info.file_size <= 0 or info.file_size > MAX_FILE_BYTES:
                continue
            if total + info.file_size > MAX_TOTAL_BYTES:
                break
            # Read bytes through ZipFile and write only the basename, never the ZIP path.
            data = archive.read(info)
            if len(data) != info.file_size:
                continue
            target = destination / name
            if target.exists() and target.read_bytes() == data:
                continue
            target.write_bytes(data)
            extracted.append(name)
            seen.add(name)
            total += len(data)
    return extracted


def stage_animated_expressions(source: Path, destination: Path) -> list[str]:
    """Stage valid animated expression GIFs with collision-free Discord names."""
    destination.mkdir(parents=True, exist_ok=True)
    staged: list[str] = []
    if not source.is_dir():
        return staged
    for path in sorted(source.glob("ai_emoji_*.gif")):
        expression = path.stem.removeprefix("ai_emoji_")
        name = f"ai_animated_{expression}.gif"
        if not EMOJI_NAME.fullmatch(Path(name).stem):
            continue
        data = path.read_bytes()
        if not data or len(data) > MAX_FILE_BYTES:
            continue
        if not data.startswith((b"GIF87a", b"GIF89a")):
            continue
        target = destination / name
        if target.is_file() and target.read_bytes() == data:
            continue
        target.write_bytes(data)
        staged.append(name)
    return staged


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("--out", type=Path, default=Path("bot/assets/discord-emoji"))
    args = parser.parse_args()
    names = extract(args.archive, args.out)
    print(f"Prepared {len(names)} Discord emoji asset(s) in {args.out}")


if __name__ == "__main__":
    main()
