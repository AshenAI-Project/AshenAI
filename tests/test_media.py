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

    async def test_saved_bifrost_image_selection_is_ignored_when_owner_gateway_is_disabled(self):
        from bot.media_cog import MediaCog
        from core import config

        cog = MediaCog(object())
        with patch.object(config, "BIFROST_URL", ""), patch(
            "bot.media_cog.db.fetchone", new=AsyncMock(side_effect=[
                {"value": "bifrost"}, None,
            ])
        ):
            provider = await cog._selected_provider(123, "image")
        self.assertEqual(provider, "cloudflare")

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


class BifrostDiscordSetupTests(unittest.TestCase):
    def test_discord_setup_exposes_exact_model_and_virtual_key_entry(self):
        from bot.commands import MediaCredentialModal, MediaModelSelectView

        view = MediaModelSelectView("image", "bifrost", 123, object())
        self.assertIn(
            "Enter exact model ID and virtual key",
            [item.label for item in view.children if hasattr(item, "label")],
        )
        modal = MediaCredentialModal("image", "bifrost", "", object())
        labels = [item.label for item in modal.children]
        self.assertIn("Exact Bifrost image model ID", labels)
        self.assertIn("Bifrost virtual key", labels)
        self.assertEqual(modal.api_key.max_length, 4000)

class BifrostImageProviderTests(unittest.IsolatedAsyncioTestCase):
    async def test_bifrost_image_uses_user_virtual_key_and_base64_response(self):
        from core import config
        from core.media import generate_bifrost_image

        png = b"\x89PNG\r\n\x1a\npng-data"
        encoded = base64.b64encode(png).decode()
        response = FakeResponse(
            json.dumps({"data": [{"b64_json": encoded}]}).encode(),
            content_type="application/json",
        )
        session = FakeSession(response)
        with patch.object(config, "BIFROST_URL", "https://bifrost.example.test"):
            result = await generate_bifrost_image(session, "a tree", "sk-bf-user-key", "openai/dall-e-3")
        self.assertEqual(result, png)
        url, kwargs = session.calls[0]
        self.assertEqual(url, "https://bifrost.example.test/openai/v1/images/generations")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer sk-bf-user-key")
        self.assertEqual(kwargs["json"]["response_format"], "b64_json")
        self.assertNotIn("output_format", kwargs["json"])
        self.assertFalse(kwargs["allow_redirects"])

    async def test_bifrost_remote_image_urls_are_rejected_without_fetching(self):
        from core import config
        from core.media import generate_bifrost_image

        response = FakeResponse(
            json.dumps({"data": [{"url": "https://untrusted.example/image.png"}]}).encode(),
            content_type="application/json",
        )
        session = FakeSession(response)
        with patch.object(config, "BIFROST_URL", "https://bifrost.example.test"):
            with self.assertRaisesRegex(MediaError, "Remote image URL fetching is disabled"):
                await generate_bifrost_image(session, "a tree", "sk-bf-user-key", "openai/dall-e-3")
        self.assertEqual(len(session.calls), 1)

    async def test_bifrost_image_rejects_non_virtual_key(self):
        from core import config
        from core.media import generate_bifrost_image

        with patch.object(config, "BIFROST_URL", "https://bifrost.example.test"):
            with self.assertRaisesRegex(MediaError, "virtual key"):
                await generate_bifrost_image(FakeSession(None), "a tree", "provider-key", "openai/dall-e-3")


class MediaProviderTests(unittest.IsolatedAsyncioTestCase):
    async def test_ai_horde_routes_selected_model_in_generation_payload(self):
        from core.media import generate_ai_horde_image

        png = b"\x89PNG\r\n\x1a\n" + b"image-data"
        image_b64 = base64.b64encode(png).decode()
        class HordeSession:
            def __init__(self):
                self.calls = []
                self.responses = [
                    FakeResponse(b'{"id":"job-123"}', content_type="application/json"),
                    FakeResponse(b'{"done":true}', content_type="application/json"),
                    FakeResponse(
                        json.dumps({"generations": [{"img": image_b64}]}).encode(),
                        content_type="application/json",
                    ),
                ]
            def post(self, url, **kwargs):
                self.calls.append(("POST", url, kwargs))
                return self.responses.pop(0)
            def get(self, url, **kwargs):
                self.calls.append(("GET", url, kwargs))
                return self.responses.pop(0)

        session = HordeSession()
        with patch("asyncio.sleep", new=AsyncMock()):
            result = await generate_ai_horde_image(
                session, "orange dragon", "test-key", model="Deliberate"
            )
        self.assertEqual(result, png)
        self.assertEqual(session.calls[0][2]["json"]["models"], ["Deliberate"])

    async def test_image_provider_returns_valid_png(self):
        png = b"\x89PNG\r\n\x1a\n" + b"image-data"
        session = FakeSession(FakeResponse(png))
        result = await generate_image(session, "a small orange dragon", "a" * 32, "token")
        self.assertEqual(result, png)
        self.assertIn("/ai/run/@cf/black-forest-labs/flux-1-schnell", session.calls[0][0])
        self.assertEqual(session.calls[0][1]["json"]["steps"], 4)

    async def test_image_provider_json_error_and_invalid_payload_are_safe(self):
        error = FakeSession(FakeResponse(b'{"success":false}', content_type="application/json"))
        with self.assertRaisesRegex(MediaError, "could not generate"):
            await generate_image(error, "prompt", "a" * 32, "token")

        invalid = FakeSession(FakeResponse(b'{"result":{"image":"not-base64"}}', content_type="application/json"))
        with self.assertRaises(MediaError):
            await generate_image(invalid, "prompt", "a" * 32, "token")

    async def test_cloudflare_image_url_uses_only_fixed_model_and_valid_account_id(self):
        png = b"\x89PNG\r\n\x1a\n" + b"x" * 64
        session = FakeSession(response=FakeResponse(png, content_type="image/png"))
        account_id = "a" * 32
        result = await generate_image(
            session, "A small orange flame", account_id, "cloudflare-test-key"
        )
        self.assertEqual(result, png)
        url, kwargs = session.calls[0]
        self.assertEqual(
            url,
            "https://api.cloudflare.com/client/v4/accounts/"
            + account_id
            + "/ai/run/@cf/black-forest-labs/flux-1-schnell",
        )
        self.assertFalse(kwargs["allow_redirects"])

    async def test_cloudflare_image_rejects_untrusted_account_and_model_before_request(self):
        session = FakeSession(response=FakeResponse(b"unused", content_type="image/png"))
        with self.assertRaisesRegex(MediaError, "32-character hexadecimal"):
            await generate_image(session, "prompt", "../attacker", "cloudflare-test-key")
        with self.assertRaisesRegex(MediaError, "only the configured FLUX Schnell"):
            await generate_image(
                session, "prompt", "a" * 32, "cloudflare-test-key",
                model="@cf/attacker/redirect",
            )
        self.assertEqual(session.calls, [])

    async def test_fal_queue_image_generation_polls_and_downloads_safe_result(self):
        request_id = "764cabcf-b745-4b3e-ae38-1200304cf45b"
        status_url = f"https://queue.fal.run/fal-ai/flux/schnell/requests/{request_id}/status"
        response_url = f"https://queue.fal.run/fal-ai/flux/schnell/requests/{request_id}"
        session = FakeFalSession([
            FakeResponse(json.dumps({
                "request_id": request_id, "status_url": status_url, "response_url": response_url,
                "cancel_url": f"https://queue.fal.run/fal-ai/flux/schnell/requests/{request_id}/cancel",
            }).encode(), content_type="application/json"),
            FakeResponse(b'{"status":"IN_QUEUE"}', content_type="application/json"),
            FakeResponse(b'{"status":"COMPLETED"}', content_type="application/json"),
            FakeResponse(b'{"images":[{"url":"https://v3.fal.media/files/example.jpg"}]}', content_type="application/json"),
        ])
        png = b"\x89PNG\r\n\x1a\n" + b"x" * 64
        with patch("core.media._validate_public_https_url", new=AsyncMock(side_effect=lambda url, _domains: urlparse(url))), patch(
            "core.media._fetch_remote_image", new=AsyncMock(return_value=png)
        ) as fetch_image, patch("core.media.asyncio.sleep", new=AsyncMock()):
            result = await generate_fal_image(session, "A small orange flame", "fal-test-key")
        self.assertEqual(result, png)
        self.assertEqual(session.calls[0][0], "POST")
        self.assertEqual(session.calls[0][1], "https://queue.fal.run/fal-ai/flux/schnell")
        self.assertEqual(session.calls[0][2]["headers"]["Authorization"], "Key fal-test-key")
        self.assertFalse(session.calls[0][2]["allow_redirects"])
        self.assertEqual(session.calls[0][2]["json"]["enable_safety_checker"], True)
        fetch_image.assert_awaited_once_with(
            session, "https://v3.fal.media/files/example.jpg",
            timeout=45, allowed_domains=("fal.media",),
        )

    async def test_fal_queue_rejects_untrusted_status_urls(self):
        request_id = "764cabcf-b745-4b3e-ae38-1200304cf45b"
        session = FakeFalSession([
            FakeResponse(json.dumps({
                "request_id": request_id,
                "status_url": f"https://attacker.invalid/fal-ai/flux/schnell/requests/{request_id}/status",
                "response_url": f"https://queue.fal.run/fal-ai/flux/schnell/requests/{request_id}",
                "cancel_url": f"https://queue.fal.run/fal-ai/flux/schnell/requests/{request_id}/cancel",
            }).encode(), content_type="application/json"),
        ])
        with self.assertRaisesRegex(MediaError, "untrusted image URL"):
            await generate_fal_image(session, "prompt", "fal-test-key")

    async def test_image_provider_http_and_timeout_failures_are_normalized(self):
        http_error = FakeSession(FakeResponse(b"unavailable", status=503))
        with self.assertRaisesRegex(MediaError, "HTTP 503"):
            await generate_image(http_error, "prompt", "a" * 32, "token")

        timeout = FakeSession(error=asyncio.TimeoutError())
        with self.assertRaisesRegex(MediaError, "temporarily unavailable"):
            await generate_image(timeout, "prompt", "a" * 32, "token")

    def test_great_sage_speech_normalization_adds_clear_pauses(self):
        self.assertEqual(
            normalize_speech_text(" Hello   there\nI am AshenAI "),
            "Hello there. I am AshenAI.",
        )
        self.assertEqual(normalize_speech_text("Hello!"), "Hello!")
        self.assertEqual(
            normalize_speech_text("First sentence.\nSecond sentence"),
            "First sentence. Second sentence.",
        )
        self.assertEqual(
            normalize_speech_text("First clause,\nsecond clause"),
            "First clause, second clause.",
        )
        with self.assertRaisesRegex(MediaError, "Enter text"):
            normalize_speech_text("   ")

    async def test_speech_provider_returns_mp3_and_uses_fixed_voice(self):
        mp3 = fake_mp3()
        session = FakeSession(FakeResponse(mp3, content_type="audio/mpeg"))
        result = await synthesize_speech(session, "Hello there", "deepgram-key")
        self.assertEqual(result, mp3)
        self.assertIn("/v2/speak?", session.calls[0][0])
        self.assertIn("model=flux-cliff-en", session.calls[0][0])
        self.assertIn("encoding=mp3", session.calls[0][0])
        self.assertIn("speed=0.65", session.calls[0][0])
        self.assertIn("expressivity=0", session.calls[0][0])
        self.assertIn("normalize_volume=true", session.calls[0][0])
        self.assertNotIn("aura-", session.calls[0][0])
        self.assertEqual(session.calls[0][1]["json"], {"text": "Hello there."})


    async def test_provider_streams_are_drained_across_partial_reads(self):
        png = b"\x89PNG\r\n\x1a\n" + b"x" * 200_000
        image_response = FakeResponse(png)
        image_response.content = FakeContent(png, chunk_size=137)
        image_result = await generate_image(
            FakeSession(image_response), "prompt", "a" * 32, "token"
        )
        self.assertEqual(image_result, png)

        mp3 = fake_mp3() + bytes(200_000)
        audio_response = FakeResponse(mp3, content_type="audio/mpeg")
        audio_response.content = FakeContent(mp3, chunk_size=113)
        audio_result = await synthesize_speech(
            FakeSession(audio_response), "hello", "key"
        )
        self.assertEqual(audio_result, mp3)

    async def test_provider_responses_are_bounded_before_full_read(self):
        from core.media import MAX_IMAGE_BYTES, MAX_AUDIO_BYTES

        oversized_png = b"x" * (MAX_IMAGE_BYTES + 1)
        image_response = FakeResponse(oversized_png)
        image_session = FakeSession(image_response)
        with self.assertRaisesRegex(MediaError, "too large"):
            await generate_image(image_session, "prompt", "a" * 32, "token")
        self.assertEqual(image_response.content.requested, [])

        oversized_mp3 = fake_mp3() + b"x" * MAX_AUDIO_BYTES
        audio_response = FakeResponse(oversized_mp3, content_type="audio/mpeg")
        audio_session = FakeSession(audio_response)
        with self.assertRaisesRegex(MediaError, "too large"):
            await synthesize_speech(audio_session, "text", "key")
        self.assertEqual(audio_response.content.requested, [])

    async def test_speech_provider_http_invalid_and_timeout_failures(self):
        http_error = FakeSession(FakeResponse(b"error", status=429))
        with self.assertRaisesRegex(MediaError, "rate-limited") as raised:
            await synthesize_speech(http_error, "Hello", "key")
        self.assertEqual(raised.exception.status, 429)

        invalid = FakeSession(FakeResponse(b"<html>error</html>", content_type="audio/mpeg"))
        with self.assertRaisesRegex(MediaError, "incomplete audio|playable speech"):
            await synthesize_speech(invalid, "Hello", "key")

        timeout = FakeSession(error=asyncio.TimeoutError())
        with self.assertRaisesRegex(MediaError, "temporarily unavailable"):
            await synthesize_speech(timeout, "Hello", "key")

    async def test_deepgram_bad_audio_format_has_safe_actionable_error(self):
        body = json.dumps({
            "err_code": "INVALID_QUERY_PARAMETER",
            "err_msg": "Unsupported audio format: sample_rate is not applicable when encoding=mp3",
            "request_id": "request-test-123",
        }).encode()
        session = FakeSession(FakeResponse(body, status=400, content_type="application/json"))
        with self.assertRaisesRegex(MediaError, "Deepgram rejected the speech request"):
            await synthesize_speech(session, "Hello", "key")

    async def test_deepgram_auth_error_identifies_project_access(self):
        body = json.dumps({"err_code": "INVALID_AUTH", "err_msg": "Invalid credentials"}).encode()
        session = FakeSession(FakeResponse(body, status=401, content_type="application/json"))
        with self.assertRaisesRegex(MediaError, "Deepgram rejected the API key") as raised:
            await synthesize_speech(session, "Hello", "key")
        self.assertEqual(raised.exception.status, 401)

    async def test_deepgram_pins_great_sage_model_and_uses_provider_defaults(self):
        session = FakeSession(FakeResponse(fake_mp3(), content_type="audio/mpeg"))
        await synthesize_speech(session, "Hello", "key", model="retired-model-id")
        self.assertIn("/v2/speak?", session.calls[0][0])
        self.assertIn("model=flux-cliff-en", session.calls[0][0])
        self.assertNotIn("retired-model-id", session.calls[0][0])
        self.assertIn("speed=0.65", session.calls[0][0])
        self.assertIn("expressivity=0", session.calls[0][0])
        self.assertIn("normalize_volume=true", session.calls[0][0])
        self.assertIn("encoding=mp3", session.calls[0][0])

    async def test_deepgram_400_exposes_provider_reason_not_key_blame(self):
        body = json.dumps({
            "err_code": "Bad Request",
            "err_msg": "No such model/language/tier combination found.",
            "request_id": "dg-request-400",
        }).encode()
        session = FakeSession(FakeResponse(body, status=400, content_type="application/json"))
        with self.assertRaisesRegex(MediaError, "No such model/language/tier combination"):
            await synthesize_speech(session, "Hello", "key")

    async def test_deepgram_403_identifies_model_access(self):
        body = json.dumps({
            "err_code": "INSUFFICIENT_PERMISSIONS",
            "err_msg": "Project does not have access to the requested model.",
        }).encode()
        session = FakeSession(FakeResponse(body, status=403, content_type="application/json"))
        with self.assertRaisesRegex(MediaError, "project does not have access"):
            await synthesize_speech(session, "Hello", "key")


class MediaCredentialFailureTests(unittest.IsolatedAsyncioTestCase):
    async def test_unreadable_personal_key_fails_closed_instead_of_looking_missing(self):
        from bot.media_cog import MediaCog

        cog = MediaCog(object())
        from core.credentials import CredentialDecryptionError

        with patch(
            "bot.media_cog.credentials.list_keys",
            new=AsyncMock(side_effect=CredentialDecryptionError("credential cannot be decrypted")),
        ):
            with self.assertRaisesRegex(MediaError, "saved media API key could not be decrypted"):
                await cog._personal_secret(123, "media_image_cloudflare")

    async def test_unreadable_shared_key_allows_environment_fallback(self):
        from bot.media_cog import MediaCog

        cog = MediaCog(object())
        row = {"ciphertext": b"unreadable", "nonce": b"nonce"}
        with patch("bot.media_cog.config.OWNER_ID", 987), \
             patch("bot.media_cog.db.fetchone", new=AsyncMock(return_value=row)), \
             patch("bot.media_cog.vault.decrypt", side_effect=ValueError("invalid tag")):
            self.assertIsNone(await cog._global_secret("voice", "deepgram"))


if __name__ == "__main__":
    unittest.main()
