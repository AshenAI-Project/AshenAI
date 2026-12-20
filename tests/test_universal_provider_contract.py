"""Contract tests for service isolation, branding, and media normalization."""
import pytest

from core.providers.universal import (
    ProviderService,
    _detect_audio_type,
    _detect_image_type,
    get_provider,
    list_providers,
)


def test_registry_exposes_only_known_service_entries():
    chat = list_providers(ProviderService.CHAT)
    images = list_providers(ProviderService.IMAGE)
    voices = list_providers(ProviderService.VOICE)

    assert chat
    assert {item.provider_id for item in images} == {"fal", "cloudflare", "zhipu", "aihorde"}
    assert {item.provider_id for item in voices} == {"deepgram"}
    assert all(item.service == ProviderService.CHAT for item in chat)
    assert all(item.service == ProviderService.IMAGE for item in images)
    assert all(item.service == ProviderService.VOICE for item in voices)
    assert all(item.logo_url for item in images)
    assert all(item.logo_url for item in voices)


def test_provider_ids_are_isolated_by_service():
    assert get_provider("deepgram", ProviderService.VOICE) is not None
    assert get_provider("deepgram", ProviderService.CHAT) is None
    assert get_provider("fal", ProviderService.IMAGE) is not None
    assert get_provider("fal", ProviderService.VOICE) is None
    assert get_provider("unknown-provider", ProviderService.CHAT) is None


def test_chat_registry_uses_shared_provider_branding():
    providers = {item.provider_id: item for item in list_providers(ProviderService.CHAT)}
    assert providers["openai"].logo_url
    assert providers["anthropic"].logo_url
    assert providers["zai"].logo_url


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        (b"\x89PNG\r\n\x1a\npayload", "image/png"),
        (b"\xff\xd8\xffpayload", "image/jpeg"),
        (b"GIF89apayload", "image/gif"),
        (b"RIFFxxxxWEBPpayload", "image/webp"),
    ],
)
def test_image_mime_is_detected_from_magic_bytes(payload, expected):
    assert _detect_image_type(payload) == expected


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        (b"ID3payload", "audio/mpeg"),
        (b"\xff\xfbpayload", "audio/mpeg"),
        (b"RIFFxxxxWAVEpayload", "audio/wav"),
        (b"OggSpayload", "audio/ogg"),
        (b"fLaCpayload", "audio/flac"),
        (b"0000ftypM4A payload", "audio/mp4"),
    ],
)
def test_audio_mime_is_detected_from_magic_bytes(payload, expected):
    assert _detect_audio_type(payload) == expected


def test_unknown_media_formats_are_rejected():
    with pytest.raises(ValueError, match="unsupported image format"):
        _detect_image_type(b"not-an-image")
    with pytest.raises(ValueError, match="unsupported audio format"):
        _detect_audio_type(b"not-audio")
