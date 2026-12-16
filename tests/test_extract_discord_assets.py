"""Safe extraction tests for the Discord asset pack."""
from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.extract_discord_assets import extract


class ExtractDiscordAssetsTests(unittest.TestCase):
    def test_extracts_only_supported_ai_emoji_by_basename(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "assets.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("pack/discord/ai_check.png", b"png")
                zf.writestr("pack/discord/ai_wave.gif", b"gif")
                zf.writestr("pack/provider/openai.png", b"provider")
                zf.writestr("pack/discord/readme.txt", b"text")
            names = extract(archive, root / "out")
            self.assertEqual(names, ["ai_check.png", "ai_wave.gif"])
            self.assertEqual((root / "out/ai_check.png").read_bytes(), b"png")
            self.assertFalse((root / "out/openai.png").exists())

    def test_ignores_oversized_members(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "assets.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("ai_too_big.png", b"x" * (256 * 1024 + 1))
            self.assertEqual(extract(archive, root / "out"), [])


if __name__ == "__main__":
    unittest.main()
