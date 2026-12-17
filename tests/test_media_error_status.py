"""Media errors retain HTTP status for safe credential rotation."""

import unittest

from core.media import MediaError


class MediaErrorStatusTests(unittest.TestCase):
    def test_extracts_retryable_http_status(self):
        self.assertEqual(MediaError("Provider request failed (HTTP 429).").status, 429)

    def test_extracts_server_error_status(self):
        self.assertEqual(MediaError("Provider returned HTTP 503: unavailable").status, 503)

    def test_non_http_media_errors_have_no_retry_status(self):
        self.assertIsNone(MediaError("The provider returned an invalid image.").status)

    def test_network_failures_are_retryable(self):
        self.assertEqual(MediaError("The provider timed out.").status, 408)
        self.assertEqual(MediaError("Provider is temporarily unavailable.").status, 503)

    def test_explicit_status_takes_precedence(self):
        self.assertEqual(MediaError("HTTP 400", status=429).status, 429)


if __name__ == "__main__":
    unittest.main()
