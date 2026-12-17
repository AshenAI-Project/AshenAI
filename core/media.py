"""Optional image generation and Great Sage-style text-to-speech helpers.

Image generation uses Cloudflare Workers AI. Speech uses one fixed masculine
Deepgram Aura voice so AshenAI has a consistent voice identity. Both features
are opt-in and never affect bot startup when credentials are absent.
"""
from __future__ import annotations

import base64
import binascii
import json
import logging
import re
from typing import Any

log = logging.getLogger("ashen.media")


class MediaError(RuntimeError):
    """A safe, user-displayable media service error with optional HTTP status."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        match = re.search(r"\bHTTP\s+(\d{3})\b", message)
        inferred = int(match.group(1)) if match else None
        if inferred is None:
            lowered = message.lower()
            if "timed out" in lowered:
                inferred = 408
            elif "temporarily unavailable" in lowered or "network error" in lowered:
                inferred = 503
        self.status = status if status is not None else inferred


MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_AUDIO_BYTES = 8 * 1024 * 1024
MIN_AUDIO_BYTES = 512


async def _read_bounded(response: Any, limit: int) -> bytes:
    """Read at most limit+1 bytes so an upstream response cannot exhaust RAM."""
    content_length = getattr(response, "content_length", None)
    if content_length is not None and content_length > limit:
        raise MediaError("The provider response is too large to send to Discord.")
    stream = getattr(response, "content", None)
    if stream is None or not hasattr(stream, "read"):
        data = await response.read()
        if len(data) > limit:
            raise MediaError("The provider response is too large to send to Discord.")
        return data

    # aiohttp StreamReader.read(n) is allowed to return fewer than n bytes
    # before EOF. A single read can therefore silently truncate large image
    # JSON/base64 responses and MP3 streams (e.g. a tiny ~144-byte MP3).
    # Drain the stream in bounded chunks until EOF, enforcing the total limit.
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await stream.read(min(64 * 1024, limit + 1 - total))
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise MediaError("The provider response is too large to send to Discord.")
        chunks.append(chunk)
    return b"".join(chunks)


def _is_image(data: bytes) -> bool:
    return (
        data.startswith(b"\x89PNG\r\n\x1a\n")
        or data.startswith(b"\xff\xd8\xff")
        or (data.startswith(b"RIFF") and data[8:12] == b"WEBP")
    )


def decode_image_response(payload: Any) -> bytes:
    """Accept Workers AI raw image bytes or its base64 JSON result variants."""
    if isinstance(payload, bytes):
        data = payload
    elif isinstance(payload, str):
        encoded = payload.strip()
        if encoded.startswith("data:") and "," in encoded:
            encoded = encoded.split(",", 1)[1]
        try:
            data = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise MediaError("The image provider returned an invalid image payload.") from exc
    elif isinstance(payload, dict):
        if payload.get("success") is False:
            errors = payload.get("errors") or []
            code = errors[0].get("code") if errors and isinstance(errors[0], dict) else None
            log.warning("Workers AI image request rejected success=false error_code=%s", code)
            raise MediaError("Cloudflare could not generate that image. Check the Workers AI token permissions and model availability.")
        image = payload.get("image")
        if image is None and isinstance(payload.get("result"), dict):
            image = payload["result"].get("image")
        if image is None and isinstance(payload.get("result"), str):
            image = payload["result"]
        if image is None:
            raise MediaError("Cloudflare's response did not contain a generated image.")
        return decode_image_response(image)
    else:
        raise MediaError("The image provider returned an unsupported response.")
    if not data:
        raise MediaError("The image provider returned an empty image.")
    if len(data) > MAX_IMAGE_BYTES:
        raise MediaError("The generated image is too large to send to Discord.")
    if not _is_image(data):
        raise MediaError("The image provider response was not a PNG, JPEG, or WebP image.")
    return data


def image_extension(data: bytes) -> str:
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "webp"
    return "png"


def _has_mp3_frame(data: bytes) -> bool:
    """Check for an MPEG audio frame, not merely an ID3 metadata header."""
    offset = 0
    if data.startswith(b"ID3") and len(data) >= 10:
        size_bytes = data[6:10]
        if any(byte & 0x80 for byte in size_bytes):
            return False
        tag_size = (
            (size_bytes[0] << 21)
            | (size_bytes[1] << 14)
            | (size_bytes[2] << 7)
            | size_bytes[3]
        )
        offset = 10 + tag_size
        if data[5] & 0x10:
            offset += 10
    # Some encoders prepend small metadata blocks; scan a bounded prefix.
    end = min(len(data) - 1, max(offset + 4096, 4096))
    for i in range(offset, end):
        if data[i] == 0xFF and (data[i + 1] & 0xE0) == 0xE0:
            version = (data[i + 1] >> 3) & 0x03
            layer = (data[i + 1] >> 1) & 0x03
            bitrate_index = (data[i + 2] >> 4) & 0x0F if i + 2 < len(data) else 0
            sample_index = (data[i + 2] >> 2) & 0x03 if i + 2 < len(data) else 3
            if version != 1 and layer != 0 and bitrate_index not in (0, 15) and sample_index != 3:
                return True
    return False


def validate_audio(data: bytes) -> bytes:
    """Reject empty, metadata-only, tiny, or non-MP3 responses."""
    if not data:
        raise MediaError("Deepgram returned an empty audio response.")
    if len(data) > MAX_AUDIO_BYTES:
        raise MediaError("The generated audio is too large to send to Discord.")
    if len(data) < MIN_AUDIO_BYTES or not _has_mp3_frame(data):
        raise MediaError("Deepgram returned an incomplete audio file instead of playable speech. Please try again.")
    return data


async def generate_image(session, prompt: str, account_id: str, api_token: str, model: str = "@cf/black-forest-labs/flux-1-schnell") -> bytes:
    """Generate an image through Cloudflare Workers AI."""
    if not account_id or not api_token:
        raise MediaError("Image generation is not configured by the bot operator.")
    url = (
        "https://api.cloudflare.com/client/v4/accounts/"
        f"{account_id}/ai/run/{model}"
    )
    try:
        async with session.post(
            url,
            headers={"Authorization": f"Bearer {api_token}"},
            json={"prompt": prompt, "steps": 4},
            timeout=90,
        ) as response:
            body = await _read_bounded(response, MAX_IMAGE_BYTES)
            content_type = response.headers.get("Content-Type", "").lower()
            if response.status >= 400:
                log.warning("Workers AI image HTTP failure status=%s content_type=%s body_bytes=%s", response.status, content_type, len(body))
                raise MediaError(f"Cloudflare image generation failed (HTTP {response.status}). Check the token's Workers AI permissions and account ID.")
            # Workers AI may return raw image bytes or a JSON envelope. Some
            # gateways mislabel a raw PNG as JSON, so inspect the magic bytes first.
            if _is_image(body):
                return decode_image_response(body)
            if "json" in content_type or body.lstrip().startswith((b"{", b"[")):
                try:
                    parsed = json.loads(body)
                except (ValueError, UnicodeDecodeError) as exc:
                    log.warning("Workers AI returned malformed JSON content_type=%s body_bytes=%s", content_type, len(body))
                    raise MediaError("Cloudflare returned malformed image data. Check the Workers AI API token and model response.") from exc
                return decode_image_response(parsed)
            log.warning("Workers AI returned non-image response content_type=%s body_bytes=%s", content_type, len(body))
            raise MediaError("Cloudflare returned data that was not an image. Check the Workers AI API token and model response.")
    except MediaError:
        raise
    except Exception as exc:
        # Keep provider/network diagnostics in the private server log. Exception
        # text is useful for DNS, TLS, connector and timeout failures; never log
        # request headers or the API token.
        log.exception(
            "Workers AI image transport/read failure error_type=%s",
            type(exc).__name__,
        )
        if isinstance(exc, TimeoutError):
            raise MediaError("Cloudflare image generation is temporarily unavailable because the request timed out. Please try again.") from exc
        raise MediaError(
            "AshenAI could not connect to Cloudflare Workers AI. "
            "The bot operator should check the server connection and provider logs."
        ) from exc


async def synthesize_speech(session, text: str, api_key: str, model: str = "aura-2-zeus-en") -> bytes:
    """Speak text using the one fixed Great Sage voice (Deepgram Aura-2 Zeus).

    The model is intentionally pinned here, not taken from persisted per-user
    settings: older setup records may contain retired or malformed model IDs.
    """
    if not api_key:
        raise MediaError("Text-to-speech is not configured by the bot operator.")
    fixed_model = "aura-2-zeus-en"
    # Use only the documented model and MP3 defaults. Avoid optional query
    # parameters so stale/unsupported format settings cannot cause HTTP 400.
    url = f"https://api.deepgram.com/v1/speak?model={fixed_model}&speed=0.90"
    try:
        async with session.post(
            url,
            headers={"Authorization": f"Token {api_key}", "Content-Type": "application/json"},
            json={"text": text},
            timeout=60,
        ) as response:
            body = await _read_bounded(response, MAX_AUDIO_BYTES)
            content_type = response.headers.get("Content-Type", "").lower()
            if response.status >= 400:
                error_code = ""
                detail = ""
                request_id = ""
                try:
                    payload = json.loads(body)
                    if isinstance(payload, dict):
                        error_code = str(payload.get("err_code") or payload.get("category") or "")
                        detail = str(payload.get("err_msg") or payload.get("message") or payload.get("details") or "")
                        request_id = str(payload.get("request_id") or "")
                except (ValueError, UnicodeDecodeError):
                    pass
                # Provider text is bounded and logged without request headers,
                # API keys, or the submitted speech text.
                safe_detail = detail.replace(api_key, "[redacted]")[:240]
                log.warning(
                    "Deepgram TTS HTTP failure status=%s code=%s request_id=%s detail=%s",
                    response.status, error_code[:80], request_id[:80], safe_detail,
                )
                if response.status == 401:
                    if error_code == "INSUFFICIENT_PERMISSIONS":
                        raise MediaError("Deepgram authenticated the key but it lacks permission for speech generation.")
                    raise MediaError("Deepgram rejected the API key. Check that it is active and belongs to the intended project.")
                if response.status == 403:
                    raise MediaError("The Deepgram project does not have access to Aura-2 Zeus. Check the project's TTS model access.")
                if response.status == 402:
                    raise MediaError("The Deepgram project has insufficient balance or credits for speech generation.")
                if response.status == 429:
                    raise MediaError("Deepgram rate-limited speech generation. Wait briefly and try again.")
                if response.status == 400:
                    reason = safe_detail or error_code or "Invalid request"
                    raise MediaError(
                        f"Deepgram rejected the speech request (HTTP 400): {reason}. "
                        "This is a request/model error, not proof that the API key is invalid."
                    )
                reason = safe_detail or error_code or "No provider details returned"
                raise MediaError(f"Deepgram speech generation failed (HTTP {response.status}): {reason}")
            if "json" in content_type or "text/" in content_type:
                log.warning("Deepgram TTS returned non-audio content_type=%s body_bytes=%s", content_type, len(body))
                raise MediaError("Deepgram returned an error response instead of speech audio.")
            try:
                return validate_audio(body)
            except MediaError:
                log.warning("Deepgram TTS returned invalid/incomplete MP3 content_type=%s body_bytes=%s", content_type, len(body))
                raise
    except MediaError:
        raise
    except Exception as exc:
        log.warning("Deepgram TTS request failed error_type=%s", type(exc).__name__)
        raise MediaError("Deepgram speech generation is temporarily unavailable. Try again later.") from exc

async def generate_zhipu_image(session, prompt: str, api_key: str, model: str = "cogview-3-flash") -> bytes:
    """Use BigModel's explicitly free CogView-3-Flash image endpoint."""
    if not api_key:
        raise MediaError("Zhipu API key is missing.")
    url = "https://open.bigmodel.cn/api/paas/v4/images/generations"
    try:
        async with session.post(
            url,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"model": model, "prompt": prompt, "size": "1024x1024"},
            timeout=120,
        ) as response:
            body = await _read_bounded(response, 1024 * 1024)
            if response.status >= 400:
                log.warning("Zhipu image HTTP failure status=%s", response.status)
                raise MediaError(f"Zhipu free image generation failed (HTTP {response.status}).")
            try:
                payload = json.loads(body)
                image_url = payload["data"][0]["url"]
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise MediaError("Zhipu returned an unexpected image response.") from exc
        from urllib.parse import urlparse
        parsed = urlparse(image_url)
        if parsed.scheme != "https" or not (parsed.hostname or "").endswith("bigmodel.cn"):
            raise MediaError("Zhipu returned an untrusted image URL.")
        async with session.get(image_url, timeout=60) as response:
            if response.status >= 400:
                raise MediaError(f"Zhipu image download failed (HTTP {response.status}).")
            return decode_image_response(await _read_bounded(response, MAX_IMAGE_BYTES))
    except MediaError:
        raise
    except Exception as exc:
        log.warning("Zhipu image request failed error_type=%s", type(exc).__name__)
        raise MediaError("Zhipu free image generation is temporarily unavailable.") from exc


async def synthesize_cloudflare_aura(session, text: str, account_id: str, api_token: str, model: str = "@cf/deepgram/aura-1") -> bytes:
    """Use Cloudflare's free-allocation Aura-1 model with a fixed male Zeus speaker."""
    if not account_id or not api_token:
        raise MediaError("Cloudflare Workers AI credentials are missing.")
    url = (
        "https://api.cloudflare.com/client/v4/accounts/"
        f"{account_id}/ai/run/{model}"
    )
    try:
        async with session.post(
            url,
            headers={"Authorization": f"Bearer {api_token}", "Content-Type": "application/json"},
            json={"text": text, "speaker": "zeus", "encoding": "mp3", "bit_rate": 128000},
            timeout=90,
        ) as response:
            body = await _read_bounded(response, MAX_AUDIO_BYTES)
            content_type = response.headers.get("Content-Type", "").lower()
            if response.status >= 400:
                log.warning("Cloudflare Aura TTS HTTP failure status=%s", response.status)
                raise MediaError(f"Cloudflare free voice generation failed (HTTP {response.status}).")
            if "json" in content_type or "text/" in content_type:
                raise MediaError("Cloudflare returned an error instead of speech audio.")
            return validate_audio(body)
    except MediaError:
        raise
    except Exception as exc:
        log.warning("Cloudflare Aura TTS request failed error_type=%s", type(exc).__name__)
        raise MediaError("Cloudflare free voice generation is temporarily unavailable.") from exc


async def synthesize_gemini_tts(session, text: str, api_key: str, model: str = "gemini-3.8-flash-tts") -> bytes:
    """Use Gemini Flash TTS on Google's explicitly free Standard tier; return WAV."""
    if not api_key:
        raise MediaError("Google AI Studio API key is missing.")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Orus"}}
            },
        },
    }
    try:
        async with session.post(
            url,
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json=payload,
            timeout=90,
        ) as response:
            body = await _read_bounded(response, MAX_AUDIO_BYTES)
            if response.status >= 400:
                log.warning("Gemini TTS HTTP failure status=%s", response.status)
                raise MediaError(f"Google free TTS failed (HTTP {response.status}).")
            try:
                result = json.loads(body)
                part = result["candidates"][0]["content"]["parts"][0]["inlineData"]
                raw = base64.b64decode(part["data"], validate=True)
                mime = part.get("mimeType", "audio/L16;rate=24000")
            except (ValueError, KeyError, IndexError, TypeError, binascii.Error) as exc:
                raise MediaError("Google TTS returned an unexpected audio response.") from exc
            if not raw or len(raw) > MAX_AUDIO_BYTES - 44:
                raise MediaError("Google TTS returned empty or oversized audio.")
            # Gemini TTS emits raw 16-bit PCM; Discord needs a playable container.
            import io
            import wave
            rate = 24000
            if "rate=" in mime:
                try:
                    rate = int(mime.split("rate=", 1)[1].split(";", 1)[0])
                except ValueError:
                    pass
            output = io.BytesIO()
            with wave.open(output, "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(rate)
                wav.writeframes(raw)
            return output.getvalue()
    except MediaError:
        raise
    except Exception as exc:
        log.warning("Gemini TTS request failed error_type=%s", type(exc).__name__)
        raise MediaError("Google free TTS is temporarily unavailable.") from exc


async def generate_ai_horde_image(session, prompt: str, api_key: str = "0000000000", model: str = "stable-diffusion") -> bytes:
    """Generate through AI Horde's free volunteer-run image service."""
    import asyncio
    headers = {
        "apikey": api_key or "0000000000",
        "Client-Agent": "AshenAI:1.0:free-media",
        "Content-Type": "application/json",
    }
    payload = {
        "prompt": prompt,
        "params": {
            "width": 512,
            "height": 512,
            "steps": 20,
            "n": 1,
            "cfg_scale": 7.0,
            "sampler_name": "k_euler",
        },
        # AI Horde's v2 GenerationInputStable selects allowed model names at
        # the top level (not inside params). Keep this tied to /setup selection.
        "models": [model] if model and model != "stable-diffusion" else [],
        "nsfw": False,
        "censor_nsfw": True,
    }
    try:
        async with session.post(
            "https://aihorde.net/api/v2/generate/async",
            headers=headers,
            json=payload,
            timeout=45,
        ) as response:
            body = await _read_bounded(response, 1024 * 1024)
            if response.status >= 400:
                raise MediaError(f"AI Horde free image request failed (HTTP {response.status}).")
            try:
                job_id = json.loads(body)["id"]
            except (ValueError, KeyError, TypeError) as exc:
                raise MediaError("AI Horde returned an unexpected job response.") from exc

        # The Horde is volunteer-powered; wait for an available worker, but
        # bound the total wait so Discord interactions do not hang indefinitely.
        for _ in range(60):
            await asyncio.sleep(4)
            async with session.get(
                f"https://aihorde.net/api/v2/generate/check/{job_id}",
                headers=headers,
                timeout=20,
            ) as response:
                body = await _read_bounded(response, 256 * 1024)
                if response.status >= 400:
                    raise MediaError(f"AI Horde status check failed (HTTP {response.status}).")
                status = json.loads(body)
            if status.get("faulted"):
                raise MediaError("AI Horde could not find a compatible free worker for this request.")
            if status.get("done"):
                break
        else:
            raise MediaError("AI Horde's free worker queue is busy. Please retry later.")

        async with session.get(
            f"https://aihorde.net/api/v2/generate/status/{job_id}",
            headers=headers,
            timeout=30,
        ) as response:
            body = await _read_bounded(response, 1024 * 1024)
            if response.status >= 400:
                raise MediaError(f"AI Horde result lookup failed (HTTP {response.status}).")
            result = json.loads(body)
        generations = result.get("generations") or []
        image_data = generations[0].get("img") if generations else None
        if not image_data:
            raise MediaError("AI Horde finished without returning a valid image.")
        if image_data.startswith("https://"):
            async with session.get(image_data, timeout=45) as response:
                if response.status >= 400:
                    raise MediaError(f"AI Horde image download failed (HTTP {response.status}).")
                return decode_image_response(await _read_bounded(response, MAX_IMAGE_BYTES))
        # AI Horde normally returns base64-encoded WebP in the img field.
        return decode_image_response(image_data)
    except MediaError:
        raise
    except Exception as exc:
        log.warning("AI Horde image request failed error_type=%s", type(exc).__name__)
        raise MediaError("AI Horde's free community image service is temporarily unavailable.") from exc
