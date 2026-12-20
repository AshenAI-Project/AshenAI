"""Optional image generation and Great Sage-style text-to-speech helpers.

Image generation uses Cloudflare Workers AI. Speech uses one fixed masculine
Deepgram Flux voice (Cliff) with deliberately measured pacing. Both features
are opt-in and never affect bot startup when credentials are absent.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import ipaddress
import json
import logging
import re
import socket
from urllib.parse import quote, urljoin, urlparse
from typing import Any

log = logging.getLogger("ashen.media")
CLOUDFLARE_IMAGE_MODEL = "@cf/black-forest-labs/flux-1-schnell"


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
GREAT_SAGE_SPEED = 0.65  # Slower, deliberate pacing for clearer Great Sage diction.


def _parse_safe_https_url(raw_url: str, allowed_domains: tuple[str, ...] | None = None):
    """Parse an HTTPS URL and reject unsafe authorities before any network request."""
    if not isinstance(raw_url, str) or len(raw_url) > 4096:
        raise MediaError("The provider returned an invalid image URL.")
    try:
        parsed = urlparse(raw_url)
        hostname = (parsed.hostname or "").rstrip(".").lower()
        port = parsed.port
    except ValueError as exc:
        raise MediaError("The provider returned an invalid image URL.") from exc
    if (
        parsed.scheme.lower() != "https"
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or port not in (None, 443)
    ):
        raise MediaError("The provider returned an unsafe image URL.")
    if allowed_domains:
        domains = tuple(domain.lower().lstrip(".") for domain in allowed_domains)
        if not any(hostname == domain or hostname.endswith("." + domain) for domain in domains):
            raise MediaError("The provider returned an untrusted image URL.")
    try:
        literal_ip = ipaddress.ip_address(hostname)
    except ValueError:
        literal_ip = None
    if literal_ip is not None and not literal_ip.is_global:
        raise MediaError("The provider returned an unsafe image URL.")
    return parsed, hostname, port or 443, literal_ip


async def _validate_public_https_url(
    raw_url: str, allowed_domains: tuple[str, ...] | None = None
):
    """Reject private, loopback, link-local and reserved DNS destinations."""
    parsed, hostname, port, literal_ip = _parse_safe_https_url(raw_url, allowed_domains)
    if literal_ip is not None:
        addresses = [literal_ip]
    else:
        try:
            loop = asyncio.get_running_loop()
            infos = await asyncio.wait_for(
                loop.getaddrinfo(hostname, port, type=socket.SOCK_STREAM), timeout=5
            )
            addresses = [
                ipaddress.ip_address(info[4][0].split("%", 1)[0])
                for info in infos
                if info and len(info) > 4 and info[4]
            ]
        except (OSError, asyncio.TimeoutError, ValueError) as exc:
            raise MediaError("The provider returned an unreachable image URL.") from exc
    if not addresses or any(not address.is_global for address in addresses):
        raise MediaError("The provider returned an unsafe image URL.")
    return parsed


async def _fetch_remote_image(
    session: Any,
    image_url: str,
    timeout: int,
    allowed_domains: tuple[str, ...] | None = None,
) -> bytes:
    """Fetch a provider image without following unchecked redirects or SSRF targets."""
    current_url = image_url
    for redirect_count in range(4):
        await _validate_public_https_url(current_url, allowed_domains)
        async with session.get(
            current_url, timeout=timeout, allow_redirects=False
        ) as response:
            if 300 <= response.status < 400:
                location = response.headers.get("Location")
                if not location or redirect_count == 3:
                    raise MediaError("The provider returned an invalid image redirect.")
                current_url = urljoin(current_url, location)
                # Only the initial provider URL is constrained to its vendor
                # domain. Redirect targets must still resolve to public HTTPS.
                allowed_domains = None
                continue
            if response.status >= 400:
                raise MediaError(f"Image download failed (HTTP {response.status}).")
            return decode_image_response(await _read_bounded(response, MAX_IMAGE_BYTES))
    raise MediaError("The provider returned too many image redirects.")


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


async def generate_image(session, prompt: str, account_id: str, api_token: str, model: str = CLOUDFLARE_IMAGE_MODEL) -> bytes:
    """Generate an image through the fixed Cloudflare Workers AI endpoint."""
    if not isinstance(account_id, str) or not re.fullmatch(r"[0-9a-fA-F]{32}", account_id):
        raise MediaError("Cloudflare account ID must be a 32-character hexadecimal value.")
    if not api_token:
        raise MediaError("Image generation is not configured by the bot operator.")
    if model != CLOUDFLARE_IMAGE_MODEL:
        raise MediaError("This Cloudflare image adapter supports only the configured FLUX Schnell model.")
    account_path = quote(account_id, safe="")
    url = (
        "https://api.cloudflare.com/client/v4/accounts/"
        f"{account_path}/ai/run/{CLOUDFLARE_IMAGE_MODEL}"
    )
    try:
        async with session.post(
            url,
            headers={"Authorization": f"Bearer {api_token}"},
            json={"prompt": prompt, "steps": 4},
            timeout=90,
            allow_redirects=False,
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


def normalize_speech_text(text: str) -> str:
    """Normalize whitespace and add natural pauses without changing spoken words."""
    if not isinstance(text, str):
        raise MediaError("Enter text for Great Sage to speak.")
    paragraphs = [
        re.sub(r"\s+", " ", paragraph).strip()
        for paragraph in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    ]
    segments = []
    for paragraph in paragraphs:
        if not paragraph:
            continue
        if segments and not re.search(r"[.!?…][\"')\]]?$", segments[-1]):
            if not re.search(r"[,;:]$", segments[-1]):
                segments[-1] = segments[-1].rstrip() + "."
        segments.append(paragraph)
    normalized = " ".join(segments)
    normalized = re.sub(r"\s+([,.;:!?])", r"\1", normalized)
    normalized = re.sub(r"([,;:]){2,}", r"\1", normalized)
    if not normalized:
        raise MediaError("Enter text for Great Sage to speak.")
    if not re.search(r"[.!?…][\"')\]]?$", normalized):
        normalized = normalized.rstrip(",;: ") + "."
    return normalized


async def generate_bifrost_image(
    session: Any, prompt: str, api_key: str, model: str
) -> bytes:
    """Generate one image through the owner-configured Bifrost gateway."""
    if not isinstance(api_key, str) or not api_key.startswith("sk-bf-"):
        raise MediaError("Bifrost requires your own virtual key.")
    if not isinstance(model, str) or not re.fullmatch(r"[A-Za-z0-9@][A-Za-z0-9@._:/+-]{0,159}", model):
        raise MediaError("The Bifrost image model ID is invalid.")
    try:
        from core.llm_adapters import bifrost_base_url
        endpoint = bifrost_base_url() + "/openai/v1/images/generations"
        async with session.post(
            endpoint,
            headers={
                "Authorization": "Bearer " + api_key,
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "prompt": prompt,
                "n": 1,
                "response_format": "b64_json",
                "output_format": "png",
                "size": "1024x1024",
            },
            timeout=90,
            allow_redirects=False,
        ) as response:
            body = await _read_bounded(response, 12 * 1024 * 1024)
            if response.status >= 400:
                if response.status in (401, 403):
                    raise MediaError("Bifrost rejected this virtual key or its permissions.", response.status)
                if response.status == 402:
                    raise MediaError("Bifrost reports a billing or virtual-key budget issue.", response.status)
                if response.status == 429:
                    raise MediaError("Bifrost rate-limited this image request.", response.status)
                raise MediaError(f"Bifrost image generation failed (HTTP {response.status}).", response.status)
            try:
                payload = json.loads(body)
            except (ValueError, UnicodeDecodeError) as exc:
                raise MediaError("Bifrost returned an invalid image response.") from exc
        rows = payload.get("data") if isinstance(payload, dict) else None
        image = rows[0] if isinstance(rows, list) and rows else None
        encoded = image.get("b64_json") if isinstance(image, dict) else None
        if not isinstance(encoded, str) or not encoded:
            # Deliberately do not fetch provider-returned URLs: the image endpoint
            # is required to return b64_json so no untrusted URL can become SSRF.
            raise MediaError("Bifrost did not return a base64 image. Remote image URL fetching is disabled for safety.")
        return decode_image_response(encoded)
    except MediaError:
        raise
    except Exception as exc:
        log.warning("Bifrost image request failed error_type=%s", type(exc).__name__)
        raise MediaError("Bifrost image generation is temporarily unavailable.") from exc


async def generate_fal_image(
    session: Any, prompt: str, api_key: str, model: str = "fal-ai/flux/schnell"
) -> bytes:
    """Generate one FLUX Schnell image using fal.ai's documented queue API."""
    if not api_key:
        raise MediaError("fal.ai API key is missing.")
    if model != "fal-ai/flux/schnell":
        raise MediaError("This fal.ai adapter currently supports only FLUX.1 Schnell.")
    submit_url = "https://queue.fal.run/fal-ai/flux/schnell"
    headers = {"Authorization": f"Key {api_key}", "Content-Type": "application/json"}
    try:
        async with session.post(
            submit_url,
            headers=headers,
            json={
                "prompt": prompt,
                "num_inference_steps": 4,
                "image_size": "square_hd",
                "num_images": 1,
                "enable_safety_checker": True,
                "output_format": "jpeg",
            },
            timeout=45,
            allow_redirects=False,
        ) as response:
            body = await _read_bounded(response, 512 * 1024)
            if response.status >= 400:
                if response.status in (401, 403):
                    raise MediaError("fal.ai rejected the API key or account permissions.", response.status)
                if response.status in (402, 429):
                    raise MediaError("fal.ai rejected the request because of billing, credits or rate limits.", response.status)
                raise MediaError(f"fal.ai image submission failed (HTTP {response.status}).", response.status)
            try:
                submitted = json.loads(body)
            except (ValueError, UnicodeDecodeError) as exc:
                raise MediaError("fal.ai returned an invalid queue response.") from exc

        if not isinstance(submitted, dict):
            raise MediaError("fal.ai returned an invalid queue response.")
        request_id = submitted.get("request_id")
        status_url = submitted.get("status_url")
        response_url = submitted.get("response_url")
        cancel_url = submitted.get("cancel_url")
        if (
            not isinstance(request_id, str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{16,100}", request_id)
            or not isinstance(status_url, str)
            or not isinstance(response_url, str)
            or not isinstance(cancel_url, str)
        ):
            raise MediaError("fal.ai did not return valid queue tracking details.")
        expected_path = f"/fal-ai/flux/schnell/requests/{request_id}"
        status_parsed = await _validate_public_https_url(status_url, ("queue.fal.run",))
        result_parsed = await _validate_public_https_url(response_url, ("queue.fal.run",))
        cancel_parsed = await _validate_public_https_url(cancel_url, ("queue.fal.run",))
        if (
            status_parsed.path != expected_path + "/status"
            or result_parsed.path != expected_path
            or cancel_parsed.path != expected_path + "/cancel"
            or status_parsed.query
            or status_parsed.fragment
            or result_parsed.query
            or result_parsed.fragment
            or cancel_parsed.query
            or cancel_parsed.fragment
        ):
            raise MediaError("fal.ai returned untrusted queue tracking URLs.")

        async def cancel_queued_request():
            try:
                async with session.put(
                    cancel_url, headers=headers, timeout=10, allow_redirects=False
                ) as cancel_response:
                    await _read_bounded(cancel_response, 64 * 1024)
            except Exception as cancel_error:
                log.warning("fal.ai queue cancellation failed error_type=%s", type(cancel_error).__name__)

        deadline = asyncio.get_running_loop().time() + 120
        try:
            while True:
                async with session.get(
                    status_url, headers=headers, timeout=20, allow_redirects=False
                ) as response:
                    body = await _read_bounded(response, 512 * 1024)
                    if response.status >= 400:
                        raise MediaError(f"fal.ai queue status failed (HTTP {response.status}).", response.status)
                    try:
                        status_payload = json.loads(body)
                    except (ValueError, UnicodeDecodeError) as exc:
                        raise MediaError("fal.ai returned an invalid queue status.") from exc
                status = status_payload.get("status") if isinstance(status_payload, dict) else None
                if status == "COMPLETED":
                    break
                if status not in {"IN_QUEUE", "IN_PROGRESS"}:
                    raise MediaError("fal.ai returned an unknown image queue status.")
                remaining = deadline - asyncio.get_running_loop().time()
                if remaining <= 0:
                    await cancel_queued_request()
                    raise MediaError("fal.ai image generation timed out while waiting in the queue.", 408)
                await asyncio.sleep(min(2, remaining))
        except asyncio.CancelledError:
            await cancel_queued_request()
            raise
        except Exception:
            await cancel_queued_request()
            raise

        async with session.get(
            response_url, headers=headers, timeout=30, allow_redirects=False
        ) as response:
            body = await _read_bounded(response, 512 * 1024)
            if response.status >= 400:
                raise MediaError(f"fal.ai image result retrieval failed (HTTP {response.status}).", response.status)
            try:
                result = json.loads(body)
            except (ValueError, UnicodeDecodeError) as exc:
                raise MediaError("fal.ai returned an invalid image result.") from exc
        images = result.get("images") if isinstance(result, dict) else None
        if not isinstance(images, list) or not images or not isinstance(images[0], dict):
            raise MediaError("fal.ai completed the request but returned no image.")
        image_url = images[0].get("url")
        return await _fetch_remote_image(
            session, image_url, timeout=45, allowed_domains=("fal.media",)
        )
    except MediaError:
        raise
    except Exception as exc:
        log.warning("fal.ai image request failed error_type=%s", type(exc).__name__)
        if isinstance(exc, TimeoutError):
            raise MediaError("fal.ai image generation timed out. Please try again.", 408) from exc
        raise MediaError("AshenAI could not complete the fal.ai image request. Check the connection and provider status.") from exc


async def synthesize_speech(session, text: str, api_key: str, model: str = "flux-cliff-en") -> bytes:
    """Speak with the single fixed Great Sage voice: Deepgram Flux Cliff.

    The model and delivery controls are pinned here so old saved preferences
    cannot silently change the character's voice. Flux batch REST returns an
    MP3 byte stream, which Discord can attach directly.
    """
    if not api_key:
        raise MediaError("Text-to-speech is not configured by the bot operator.")
    speech_text = normalize_speech_text(text)
    fixed_model = "flux-cliff-en"
    # Flux batch supports speed from 0.5 to 1.5 in 0.05 increments. 0.65 is
    # deliberately measured for clearer Great Sage diction. Keep expressivity
    # at Deepgram's production-tuned default (0), and normalize loudness.
    url = (
        "https://api.deepgram.com/v2/speak?"
        f"model={fixed_model}&encoding=mp3&speed={GREAT_SAGE_SPEED:.2f}&expressivity=0"
        "&normalize_volume=true"
    )
    try:
        async with session.post(
            url,
            headers={"Authorization": f"Token {api_key}", "Content-Type": "application/json"},
            json={"text": speech_text},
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
                safe_detail = detail.replace(api_key, "[redacted]")[:240]
                log.warning(
                    "Deepgram Flux TTS HTTP failure status=%s code=%s request_id=%s detail=%s",
                    response.status, error_code[:80], request_id[:80], safe_detail,
                )
                if response.status == 401:
                    if error_code == "INSUFFICIENT_PERMISSIONS":
                        raise MediaError("Deepgram authenticated the key but it lacks permission for speech generation.", response.status)
                    raise MediaError("Deepgram rejected the API key. Check that it is active and belongs to the intended project.", response.status)
                if response.status == 403:
                    raise MediaError("The Deepgram project does not have access to Flux TTS Cliff. Check the project's TTS model access.", response.status)
                if response.status == 402:
                    raise MediaError("The Deepgram project has insufficient balance or credits for speech generation.", response.status)
                if response.status == 429:
                    raise MediaError("Deepgram rate-limited speech generation. Wait briefly and try again.", response.status)
                if response.status == 400:
                    reason = safe_detail or error_code or "Invalid request"
                    raise MediaError(
                        f"Deepgram rejected the speech request (HTTP 400): {reason}. "
                        "This is a request/model error, not proof that the API key is invalid.",
                        response.status,
                    )
                reason = safe_detail or error_code or "No provider details returned"
                raise MediaError(f"Deepgram speech generation failed (HTTP {response.status}): {reason}", response.status)
            if "json" in content_type or "text/" in content_type:
                log.warning("Deepgram Flux TTS returned non-audio content_type=%s body_bytes=%s", content_type, len(body))
                raise MediaError("Deepgram returned an error response instead of speech audio.")
            try:
                return validate_audio(body)
            except MediaError:
                log.warning("Deepgram Flux TTS returned invalid/incomplete MP3 content_type=%s body_bytes=%s", content_type, len(body))
                raise
    except MediaError:
        raise
    except Exception as exc:
        log.warning("Deepgram Flux TTS request failed error_type=%s", type(exc).__name__)
        raise MediaError("Deepgram speech generation is temporarily unavailable. Try again later.") from exc


async def generate_zhipu_image(session, prompt: str, api_key: str, model: str = "cogview-3-flash") -> bytes:
    """Use BigModel documented free CogView-3-Flash; account quota and availability remain provider-controlled."""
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
                raise MediaError(f"Zhipu image generation failed (HTTP {response.status}).")
            try:
                payload = json.loads(body)
                image_url = payload["data"][0]["url"]
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise MediaError("Zhipu returned an unexpected image response.") from exc
        return await _fetch_remote_image(
            session, image_url, timeout=60, allowed_domains=("bigmodel.cn",)
        )
    except MediaError:
        raise
    except Exception as exc:
        log.warning("Zhipu image request failed error_type=%s", type(exc).__name__)
        raise MediaError("Zhipu image generation is temporarily unavailable.") from exc


async def generate_ai_horde_image(session, prompt: str, api_key: str = "0000000000", model: str = "stable-diffusion") -> bytes:
    """Generate through AI Horde's free volunteer-run image service."""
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
            return await _fetch_remote_image(session, image_data, timeout=45)
        # AI Horde normally returns base64-encoded WebP in the img field.
        return decode_image_response(image_data)
    except MediaError:
        raise
    except Exception as exc:
        log.warning("AI Horde image request failed error_type=%s", type(exc).__name__)
        raise MediaError("AI Horde's free community image service is temporarily unavailable.") from exc
