"""Optional image generation and Great Sage-style text-to-speech helpers.

Image generation uses Cloudflare Workers AI. Speech uses one fixed masculine
Deepgram Aura voice so AshenAI has a consistent voice identity. Both features
are opt-in and never affect bot startup when credentials are absent.
"""

from __future__ import annotations

import base64
import binascii
import json
from typing import Any


class MediaError(RuntimeError):
    """A safe, user-displayable media service error."""


MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_AUDIO_BYTES = 8 * 1024 * 1024

async def _read_bounded(response: Any, limit: int) -> bytes:
    """Read at most limit+1 bytes so an upstream response cannot exhaust RAM."""
    content_length = getattr(response, "content_length", None)
    if content_length is not None and content_length > limit:
        raise MediaError("The provider response is too large to send to Discord.")

    stream = getattr(response, "content", None)
    if stream is not None and hasattr(stream, "read"):
        data = await stream.read(limit + 1)
    else:
        # Compatibility for lightweight test doubles; aiohttp responses use
        # StreamReader above, which enforces the limit while reading.
        data = await response.read()
    if len(data) > limit:
        raise MediaError("The provider response is too large to send to Discord.")
    return data



def decode_image_response(payload: Any) -> bytes:
    """Accept Cloudflare's base64 JSON result or a raw image response."""
    if isinstance(payload, bytes):
        data = payload
    elif isinstance(payload, str):
        encoded = payload
        if encoded.startswith("data:") and "," in encoded:
            encoded = encoded.split(",", 1)[1]
        try:
            data = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise MediaError("The image provider returned an invalid image.") from exc
    elif isinstance(payload, dict):
        image = payload.get("image")
        if image is None and isinstance(payload.get("result"), dict):
            image = payload["result"].get("image")
        if not isinstance(image, str):
            raise MediaError("The image provider returned no image.")
        return decode_image_response(image)
    else:
        raise MediaError("The image provider returned an unsupported response.")

    if not data:
        raise MediaError("The image provider returned an empty image.")
    if len(data) > MAX_IMAGE_BYTES:
        raise MediaError("The generated image is too large to send to Discord.")
    if not (
        data.startswith(b"\x89PNG\r\n\x1a\n")
        or data.startswith(b"\xff\xd8\xff")
        or (data.startswith(b"RIFF") and data[8:12] == b"WEBP")
    ):
        raise MediaError("The image provider returned an unsupported image format.")
    return data


def image_extension(data: bytes) -> str:
    """Return the file extension matching a validated image signature."""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "webp"
    return "png"


def validate_audio(data: bytes) -> bytes:
    """Validate non-empty bounded audio bytes before creating a Discord file."""
    if not data:
        raise MediaError("The speech provider returned empty audio.")
    if len(data) > MAX_AUDIO_BYTES:
        raise MediaError("The generated audio is too large to send to Discord.")
    # Deepgram is requested to return MP3; reject HTML/JSON error bodies that
    # happen to arrive with a successful HTTP status.
    if not (data.startswith(b"ID3") or (len(data) >= 2 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0)):
        raise MediaError("The speech provider returned an unsupported audio format.")
    return data


async def generate_image(session, prompt: str, account_id: str, api_token: str) -> bytes:
    """Generate a single image through Cloudflare Workers AI."""
    if not account_id or not api_token:
        raise MediaError("Image generation is not configured by the bot operator.")
    url = (
        "https://api.cloudflare.com/client/v4/accounts/"
        f"{account_id}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    )
    try:
        async with session.post(
            url,
            headers={"Authorization": f"Bearer {api_token}"},
            json={"prompt": prompt, "steps": 4},
            timeout=90,
        ) as response:
            body = await _read_bounded(response, MAX_IMAGE_BYTES)
            if response.status >= 400:
                raise MediaError(
                    f"Image generation is temporarily unavailable (HTTP {response.status})."
                )
            if "json" in response.headers.get("Content-Type", "").lower():
                try:
                    parsed = json.loads(body)
                except (ValueError, UnicodeDecodeError) as exc:
                    raise MediaError("The image provider returned invalid data.") from exc
                if parsed.get("success") is False:
                    raise MediaError("The image provider could not complete that prompt.")
                return decode_image_response(parsed.get("result", parsed))
            return decode_image_response(body)
    except MediaError:
        raise
    except Exception as exc:
        raise MediaError("Image generation is temporarily unavailable. Try again later.") from exc


async def synthesize_speech(session, text: str, api_key: str) -> bytes:
    """Speak text using the single fixed Great Sage voice (Aura-2 Zeus)."""
    if not api_key:
        raise MediaError("Text-to-speech is not configured by the bot operator.")
    url = "https://api.deepgram.com/v1/speak?model=aura-2-zeus-en&encoding=mp3"
    try:
        async with session.post(
            url,
            headers={"Authorization": f"Token {api_key}", "Content-Type": "application/json"},
            json={"text": text},
            timeout=60,
        ) as response:
            body = await _read_bounded(response, MAX_AUDIO_BYTES)
            if response.status >= 400:
                raise MediaError(
                    f"Text-to-speech is temporarily unavailable (HTTP {response.status})."
                )
            return validate_audio(body)
    except MediaError:
        raise
    except Exception as exc:
        raise MediaError("Text-to-speech is temporarily unavailable. Try again later.") from exc
