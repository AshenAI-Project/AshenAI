"""Regression tests for media payload validation; no network or API keys needed."""

import base64
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.media import MediaError, decode_image_response, validate_audio


class MediaPayloadTests(unittest.TestCase):
    def test_decodes_cloudflare_base64_image(self):
        png = b"\x89PNG\r\n\x1a\n" + b"image-data"
        self.assertEqual(decode_image_response(base64.b64encode(png).decode()), png)

    def test_decodes_nested_result_and_data_uri(self):
        png = b"\x89PNG\r\n\x1a\n" + b"image-data"
        data_uri = "data:image/png;base64," + base64.b64encode(png).decode()
        self.assertEqual(decode_image_response({"result": {"image": data_uri}}), png)

    def test_rejects_empty_invalid_and_unsupported_image(self):
        for value in ("", "not-base64", b"plain text", {}):
            with self.subTest(value=value), self.assertRaises(MediaError):
                decode_image_response(value)

    def test_rejects_oversized_image(self):
        with self.assertRaises(MediaError):
            decode_image_response(b"\x89PNG\r\n\x1a\n" + b"x" * (8 * 1024 * 1024))

    def test_audio_must_be_nonempty_and_bounded(self):
        self.assertEqual(validate_audio(b"ID3" + b"mp3-data"), b"ID3" + b"mp3-data")
        with self.assertRaises(MediaError):
            validate_audio(b"")
        with self.assertRaises(MediaError):
            validate_audio(b"not an mp3")
        with self.assertRaises(MediaError):
            validate_audio(b"x" * (8 * 1024 * 1024 + 1))


if __name__ == "__main__":
    unittest.main()
