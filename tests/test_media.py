"""Regression tests for media payload validation and provider failure handling."""

import asyncio
import base64
import json
import sys
import unittest
from unittest.mock import AsyncMock, patch
from urllib.parse import urlparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.media import (
    MediaError,
    decode_image_response,
    generate_fal_image,
    generate_image,
    generate_image,
    synthesize_speech,
    normalize_speech_text,
    validate_audio,
)


class FakeContent:
    def __init__(self, body, chunk_size=None):
        self.body = body
        self.requested = []
        self.offset = 0
        self.chunk_size = chunk_size

    async def read(self, size=-1):
        self.requested.append(size)
        if size < 0:
            size = len(self.body) - self.offset
        if self.chunk_size is not None:
            size = min(size, self.chunk_size)
        chunk = self.body[self.offset:self.offset + size]
        self.offset += len(chunk)
        return chunk


class FakeResponse:
    def __init__(self, body, status=200, content_type="image/png"):
        self.body = body
        self.status = status
        self.headers = {"Content-Type": content_type}
        self.content_length = len(body)
        self.content = FakeContent(body)

    async def read(self):
        return self.body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False


class FakeFalSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append(("POST", url, kwargs))
        return self.responses.pop(0)

    def get(self, url, **kwargs):
        self.calls.append(("GET", url, kwargs))
        return self.responses.pop(0)


class FakeSession:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.error:
            raise self.error
        return self.response


def fake_mp3():
    # ID3v2 header followed by a syntactically valid MPEG-1 Layer III frame header.
    return bytes([73,68,51,4,0,0,0,0,0,0,255,251,144,100]) + bytes(600)



class ProviderModelRoutingTests(unittest.TestCase):
    def test_cloudflare_image_model_is_used_in_endpoint(self):
        png = b"\x89PNG\r\n\x1a\nimage-data"
        session = FakeSession(FakeResponse(png))
        account_id = "a" * 32
        asyncio.run(generate_image(session, "test", account_id, "token"))
        self.assertIn(
            "/ai/run/@cf/black-forest-labs/flux-1-schnell",
            session.calls[0][0],
        )

    def test_provider_catalog_has_logo_assets_and_great_sage_voice(self):
        from core.providers.catalog import IMAGE_PROVIDERS, VOICE_PROVIDERS
        for spec in list(IMAGE_PROVIDERS.values()) + list(VOICE_PROVIDERS.values()):
            self.assertTrue(spec.logo_url and spec.logo_url.startswith("https://"), spec.key)
        self.assertEqual(set(VOICE_PROVIDERS), {"deepgram"})
        self.assertEqual(VOICE_PROVIDERS["deepgram"].models[0][0], "flux-cliff-en")

    def test_model_family_logos_cover_hosted_image_models(self):
        from core.provider_branding import model_logo_url
        self.assertIn("/flux.png", model_logo_url("@cf/black-forest-labs/flux-1-schnell", "cloudflare"))
        self.assertIn("/stability-color.png", model_logo_url("stable-diffusion", "aihorde"))
        self.assertIn("/cogview-color.png", model_logo_url("cogview-3-flash", "zhipu"))
        self.assertIn("deepgram", model_logo_url("flux-cliff-en", "deepgram"))


class GreatSageIdentityTests(unittest.IsolatedAsyncioTestCase):
    async def test_voice_provider_is_pinned_to_deepgram(self):
        from bot.media_cog import MediaCog

        cog = MediaCog(object())
        with patch(
            "bot.media_cog.db.fetchone",
            new=AsyncMock(side_effect=[{"value": "cloudflare"}, None]),
        ):
            self.assertEqual(await cog._selected_provider(123, "voice"), "deepgram")

    async def test_legacy_non_zeus_voice_selection_falls_back_to_great_sage(self):
        from bot.media_cog import MediaCog

        cog = MediaCog(object())
        with patch(
            "bot.media_cog.db.fetchone",
            new=AsyncMock(side_effect=[{"value": "google"}, None]),
        ):
            self.assertEqual(await cog._selected_provider(123, "voice"), "deepgram")

    async def test_voice_defaults_to_deepgram_when_no_personal_or_shared_choice(self):
        from bot.media_cog import MediaCog

        cog = MediaCog(object())
        with patch(
            "bot.media_cog.db.fetchone",
            new=AsyncMock(side_effect=[None, None]),
        ):
            self.assertEqual(await cog._selected_provider(123, "voice"), "deepgram")

    async def test_voice_model_ignores_legacy_saved_model(self):
        from bot.media_cog import MediaCog

        cog = MediaCog(object())
        with patch(
            "bot.media_cog.db.fetchone",
            new=AsyncMock(return_value={"value": "aura-2-zeus-en"}),
        ) as lookup:
            self.assertEqual(
                await cog._selected_model(123, "voice", "deepgram"),
                "flux-cliff-en",
            )
        lookup.assert_not_awaited()

    async def test_voice_model_defaults_to_each_provider_catalogue_model(self):
        from bot.media_cog import MediaCog

        cog = MediaCog(object())
        from core.providers.catalog import VOICE_PROVIDERS
        for provider, spec in VOICE_PROVIDERS.items():
            with patch(
                "bot.media_cog.db.fetchone",
                new=AsyncMock(side_effect=[None, None]),
            ):
                model = await cog._selected_model(123, "voice", provider)
            self.assertEqual(model, spec.models[0][0])

    async def test_saved_bifrost_image_selection_is_ignored_in_free_mode(self):
        from bot.media_cog import MediaCog
        from core import config

        cog = MediaCog(object())
        with patch.object(config, "BIFROST_URL", "https://bifrost.example.test"), patch(
            "bot.media_cog.ai_policy.get_mode", new=AsyncMock(return_value="free")
        ), patch(
            "bot.media_cog.db.fetchone", new=AsyncMock(side_effect=[
                {"value": "bifrost"}, None,
            ])
        ):
            provider = await cog._selected_provider(123, "image")
        self.assertEqual(provider, "cloudflare")

    async def test_saved_bifrost_image_selection_is_used_in_paid_mode(self):
        from bot.media_cog import MediaCog
        from core import config

        cog = MediaCog(object())
        with patch.object(config, "BIFROST_URL", "https://bifrost.example.test"), patch(
            "bot.media_cog.ai_policy.get_mode", new=AsyncMock(return_value="paid")
        ), patch(
            "bot.media_cog.db.fetchone", new=AsyncMock(return_value={"value": "bifrost"})
        ):
            provider = await cog._selected_provider(123, "image")
        self.assertEqual(provider, "bifrost")

    async def test_image_provider_uses_owner_shared_default_when_personal_is_unset(self):
        from bot.media_cog import MediaCog

        cog = MediaCog(object())
        with patch("bot.media_cog.db.fetchone", new=AsyncMock(side_effect=[
            None, {"value": "zhipu"},
        ])):
            provider = await cog._selected_provider(123, "image")
        self.assertEqual(provider, "zhipu")

    async def test_shared_credential_is_decrypted_with_owner_and_global_scope(self):
        from bot.media_cog import MediaCog

        cog = MediaCog(object())
        row = {"ciphertext": b"cipher", "nonce": b"nonce"}
        with patch("bot.media_cog.config.OWNER_ID", 987), \
             patch("bot.media_cog.db.fetchone", new=AsyncMock(return_value=row)) as fetchone, \
             patch("bot.media_cog.vault.decrypt", return_value="account|token") as decrypt:
            secret = await cog._global_secret("image", "cloudflare")
        self.assertEqual(secret, "account|token")
        self.assertEqual(fetchone.await_args.args[1], (987, "global_media_image_cloudflare"))
        decrypt.assert_called_once_with(b"cipher", b"nonce", 987, "global_media_image_cloudflare")

    async def test_global_image_model_is_used_only_for_its_selected_provider(self):
        from bot.media_cog import MediaCog

        cog = MediaCog(object())
        with patch("bot.media_cog.db.fetchone", new=AsyncMock(side_effect=[
            None, {"value": "zhipu"}, {"value": "cogview-3-flash"},
        ])):
            model = await cog._selected_model(123, "image", "zhipu")
        self.assertEqual(model, "cogview-3-flash")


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
        self.assertEqual(validate_audio(fake_mp3()), fake_mp3())
        with self.assertRaises(MediaError):
            validate_audio(b"")
        with self.assertRaises(MediaError):
            validate_audio(b"not an mp3")
        with self.assertRaises(MediaError):
            validate_audio(b"x" * (8 * 1024 * 1024 + 1))

