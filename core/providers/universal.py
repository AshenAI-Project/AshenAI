"""Unified provider contracts and service-aware registry for AshenAI.

This module is the compatibility layer shared by Chat, Imagine, and Great Sage.
It intentionally delegates transport execution to existing, security-reviewed
service modules until each transport is migrated behind the contract. Discovery
metadata is never treated as executable endpoint configuration.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Mapping

from core.llm_adapters import ADAPTERS
from core.providers.catalog import IMAGE_PROVIDERS, VOICE_PROVIDERS
from core.provider_branding import logo_url as provider_logo_url


class ProviderService(StrEnum):
    CHAT = "chat"
    IMAGE = "image"
    VOICE = "voice"


@dataclass(frozen=True, slots=True)
class ServiceCapabilities:
    """Transport-level capabilities; model-specific features stay unverified."""
    text: bool = False
    streaming: bool = False
    image_generation: bool = False
    image_editing: bool = False
    text_to_speech: bool = False
    speech_to_text: bool = False
    vision_input: bool = False
    tool_calling: bool = False


@dataclass(frozen=True, slots=True)
class ProviderDescriptor:
    provider_id: str
    display_name: str
    service: ProviderService
    adapter_kind: str
    native: bool
    capabilities: ServiceCapabilities
    logo_url: str | None = None
    models: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ChatRequest:
    model: str
    credential: str
    messages: tuple[Mapping[str, Any], ...]
    billing_mode: str = "free"
    free_tier_attested: bool = False


@dataclass(frozen=True, slots=True)
class ImageRequest:
    model: str
    credential: str
    prompt: str
    user_id: str | None = None


@dataclass(frozen=True, slots=True)
class VoiceRequest:
    model: str
    credential: str
    text: str
    speed: float = 1.0


@dataclass(frozen=True, slots=True)
class ChatResult:
    text: str
    usage: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class ChatStreamEvent:
    """One normalized event from a provider-neutral chat stream."""
    kind: str
    text: str = ""
    usage: Mapping[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class MediaResult:
    content: bytes
    content_type: str


CHAT_CAPABILITIES = ServiceCapabilities(text=True, streaming=True)
IMAGE_CAPABILITIES = ServiceCapabilities(image_generation=True)
VOICE_CAPABILITIES = ServiceCapabilities(text_to_speech=True)


def list_providers(service: ProviderService | str | None = None) -> tuple[ProviderDescriptor, ...]:
    """Return registered executable providers, never discovery-only candidates."""
    requested = ProviderService(service) if service else None
    entries: list[ProviderDescriptor] = []
    for key, spec in ADAPTERS.items():
        entries.append(ProviderDescriptor(
            provider_id=key, display_name=spec.display_name,
            service=ProviderService.CHAT, adapter_kind=spec.protocol,
            native=True, capabilities=CHAT_CAPABILITIES,
            logo_url=provider_logo_url(key),
        ))
    for key, spec in IMAGE_PROVIDERS.items():
        entries.append(ProviderDescriptor(
            provider_id=key, display_name=spec.name,
            service=ProviderService.IMAGE, adapter_kind="native_image",
            native=True, capabilities=IMAGE_CAPABILITIES,
            logo_url=spec.logo_url, models=tuple(model for model, _ in spec.models),
        ))
    for key, spec in VOICE_PROVIDERS.items():
        entries.append(ProviderDescriptor(
            provider_id=key, display_name=spec.name,
            service=ProviderService.VOICE, adapter_kind="native_tts",
            native=True, capabilities=VOICE_CAPABILITIES,
            logo_url=spec.logo_url, models=tuple(model for model, _ in spec.models),
        ))
    return tuple(entry for entry in entries if requested is None or entry.service == requested)


def get_provider(provider_id: str, service: ProviderService | str) -> ProviderDescriptor | None:
    """Look up a provider only within the requested service namespace."""
    key = provider_id.strip().lower() if isinstance(provider_id, str) else ""
    selected = ProviderService(service)
    return next((item for item in list_providers(selected) if item.provider_id == key), None)


def _normalize_usage(usage: Any) -> Mapping[str, Any]:
    """Normalize gateway token tuples while preserving already-normalized fields."""
    if isinstance(usage, Mapping):
        return dict(usage)
    if isinstance(usage, (tuple, list)) and len(usage) >= 2:
        input_tokens, output_tokens = usage[0], usage[1]
        if all(isinstance(value, int) and not isinstance(value, bool) and value >= 0
               for value in (input_tokens, output_tokens)):
            return {"input_tokens": input_tokens, "output_tokens": output_tokens}
    return {}


async def invoke_chat(session, provider: str, request: ChatRequest) -> ChatResult:
    """Invoke the existing guarded chat gateway through the shared contract."""
    from core import gateway
    if request.free_tier_attested:
        text, usage = await gateway.complete(
            session, provider, request.model, request.credential,
            list(request.messages), billing_mode=request.billing_mode,
            free_tier_attested=True,
        )
    else:
        text, usage = await gateway.complete(
            session, provider, request.model, request.credential,
            list(request.messages), billing_mode=request.billing_mode,
        )
    return ChatResult(text=text, usage=_normalize_usage(usage))


async def stream_chat(session, provider: str, request: ChatRequest):
    """Yield normalized chat events without bypassing gateway billing or retry policy."""
    from core import gateway
    async for kind, value in gateway.stream_chat(
        session, provider, request.model, request.credential,
        list(request.messages), billing_mode=request.billing_mode,
    ):
        if kind == "delta":
            if isinstance(value, str) and value:
                yield ChatStreamEvent(kind="delta", text=value)
        elif kind == "usage":
            yield ChatStreamEvent(kind="usage", usage=_normalize_usage(value))


async def stream_chat_chain(session, routes, messages, route_state=None):
    """Normalize routed Discord chat while preserving the gateway's route policy."""
    from core import gateway
    async for kind, value in gateway.stream_chat_chain(
        session, routes, messages, route_state=route_state
    ):
        if kind == "delta":
            if isinstance(value, str) and value:
                yield ChatStreamEvent(kind="delta", text=value)
        elif kind == "usage":
            yield ChatStreamEvent(kind="usage", usage=_normalize_usage(value))


async def invoke_image(session, provider: str, request: ImageRequest) -> MediaResult:
    """Invoke a registered image adapter and normalize its binary result."""
    if get_provider(provider, ProviderService.IMAGE) is None:
        raise ValueError("Image provider is not registered for this service.")
    from core.providers import image
    content = await image.generate(session, provider, request.model, request.prompt, request.credential, user_id=request.user_id)
    if not isinstance(content, bytes) or not content:
        raise ValueError("Image adapter returned an empty or invalid payload.")
    return MediaResult(content=content, content_type=_detect_image_type(content))


async def invoke_voice(session, provider: str, request: VoiceRequest) -> MediaResult:
    """Invoke a registered TTS adapter and normalize its binary result."""
    if get_provider(provider, ProviderService.VOICE) is None:
        raise ValueError("Voice provider is not registered for this service.")
    from core.providers import voice
    content = await voice.synthesize(session, provider, request.model, request.text, request.credential, speed=request.speed)
    if not isinstance(content, bytes) or not content:
        raise ValueError("Voice adapter returned an empty or invalid payload.")
    return MediaResult(content=content, content_type=_detect_audio_type(content))


def _detect_image_type(content: bytes) -> str:
    """Identify supported image payloads from their magic bytes, not assumptions."""
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    raise ValueError("Image adapter returned an unsupported image format.")


def _detect_audio_type(content: bytes) -> str:
    """Identify common audio formats so callers can deliver correct MIME types."""
    if content.startswith(b"ID3") or content[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "audio/mpeg"
    if content.startswith(b"RIFF") and content[8:12] == b"WAVE":
        return "audio/wav"
    if content.startswith(b"OggS"):
        return "audio/ogg"
    if content.startswith(b"fLaC"):
        return "audio/flac"
    if len(content) >= 12 and content[4:8] == b"ftyp" and content[8:12] in {
        b"M4A ", b"M4B ", b"M4P ", b"F4A ", b"F4B ", b"mp4a"
    }:
        return "audio/mp4"
    raise ValueError("Voice adapter returned an unsupported audio format.")


def media_extension(content_type: str) -> str:
    """Return a safe filename extension for a normalized media MIME type."""
    extensions = {
        "image/png": "png",
        "image/jpeg": "jpg",
        "image/gif": "gif",
        "image/webp": "webp",
        "audio/mpeg": "mp3",
        "audio/wav": "wav",
        "audio/ogg": "ogg",
        "audio/flac": "flac",
        "audio/mp4": "m4a",
    }
    try:
        return extensions[content_type.lower().split(";", 1)[0].strip()]
    except (AttributeError, KeyError):
        raise ValueError("Unsupported normalized media content type.") from None
