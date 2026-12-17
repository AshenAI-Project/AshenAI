"""Media operations rotate credentials when an upstream rejects a key."""

import unittest
from unittest.mock import AsyncMock, patch

from bot.media_cog import MediaCog
from core.media import MediaError


class MediaKeyRotationTests(unittest.IsolatedAsyncioTestCase):
    async def test_media_operation_tries_next_key_after_rate_limit(self):
        cog = MediaCog(object())
        operation_keys = []

        async def operation(key):
            operation_keys.append(key)
            return b"image-bytes"

        attempts = []

        async def fake_run_media(provider, credential, callback):
            attempts.append(credential)
            if len(attempts) == 1:
                raise MediaError("Provider failed (HTTP 429).")
            return await callback()

        with patch("bot.media_cog.gateway.run_media", new=AsyncMock(side_effect=fake_run_media)):
            result = await cog._run_with_credentials(
                "cloudflare", ["rate-limited-key", "backup-key"], operation
            )

        self.assertEqual(result, b"image-bytes")
        self.assertEqual(attempts, ["rate-limited-key", "backup-key"])
        self.assertEqual(operation_keys, ["backup-key"])


if __name__ == "__main__":
    unittest.main()
