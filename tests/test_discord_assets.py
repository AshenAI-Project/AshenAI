"""Offline tests for preparing the Discord emoji asset pack."""

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.extract_discord_assets import extract, stage_animated_expressions
from core.media import image_extension
from core.emoji_upload import payload_for_file


class DiscordAssetExtractionTests(unittest.TestCase):
    def test_extracts_only_supported_ai_emoji_and_flattens_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "assets.zip"
            destination = root / "out"
            with zipfile.ZipFile(archive, "w") as bundle:
                bundle.writestr("icons/ai_wave.gif", b"GIF89a" + b"x" * 8)
                bundle.writestr("provider/openai.png", b"not-an-emoji")
                bundle.writestr("nested/ai_check.png", b"png-data")
                bundle.writestr("../ai_escape.png", b"bad-path")
                bundle.writestr("ai_notes.svg", b"<svg/>")
            names = extract(archive, destination)
            self.assertEqual(set(names), {"ai_wave.gif", "ai_check.png"})
            self.assertTrue((destination / "ai_wave.gif").is_file())
            self.assertFalse((root / "ai_escape.png").exists())

    def test_stages_animated_expressions_with_unique_names_and_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            destination = root / "discord"
            source.mkdir()
            (source / "ai_emoji_happy.gif").write_bytes(b"GIF89a" + b"frame")
            (source / "ai_emoji_bad.gif").write_bytes(b"not a gif")
            (source / "ai_emoji_large.gif").write_bytes(
                b"GIF89a" + b"x" * (256 * 1024)
            )
            staged = stage_animated_expressions(source, destination)

            self.assertEqual(staged, ["ai_animated_happy.gif"])
            self.assertEqual(
                (destination / "ai_animated_happy.gif").read_bytes(),
                b"GIF89a" + b"frame",
            )
            # An unchanged rerun is idempotent.
            self.assertEqual(stage_animated_expressions(source, destination), [])

    def test_skips_oversized_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "large.zip"
            with zipfile.ZipFile(archive, "w") as bundle:
                bundle.writestr("ai_too_big.png", b"x" * (256 * 1024 + 1))
            self.assertEqual(extract(archive, root / "out"), [])

    def test_upload_payload_validates_emoji_images_and_names(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            good = root / "ai_wave.gif"
            good.write_bytes(b"GIF89a" + b"x" * 8)
            payload = payload_for_file(good)
            self.assertEqual(payload["name"], "ai_wave")
            self.assertTrue(payload["image"].startswith("data:image/gif;base64,"))

            bad_image = root / "ai_bad.png"
            bad_image.write_bytes(b"not a png")
            with self.assertRaises(ValueError):
                payload_for_file(bad_image)

            bad_name = root / "ai-bad.gif"
            bad_name.write_bytes(b"GIF89a" + b"x" * 8)
            with self.assertRaises(ValueError):
                payload_for_file(bad_name)

    def test_image_filename_matches_actual_signature(self):
        self.assertEqual(image_extension(b"\x89PNG\r\n\x1a\n"), "png")
        self.assertEqual(image_extension(b"\xff\xd8\xffdata"), "jpg")
        self.assertEqual(image_extension(b"RIFFxxxxWEBPdata"), "webp")


if __name__ == "__main__":
    unittest.main()
