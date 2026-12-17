"""Provider metadata for the three user-configurable AshenAI services."""
from __future__ import annotations
from dataclasses import dataclass

@dataclass(frozen=True)
class ProviderSpec:
    key: str
    name: str
    description: str
    logo_url: str | None
    models: tuple[tuple[str, str], ...] = ()

IMAGE_PROVIDERS = {
    "cloudflare": ProviderSpec("cloudflare", "Cloudflare Workers AI", "FLUX.1 Schnell · Workers AI allocation", "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/cloudflare-color.png", (("@cf/black-forest-labs/flux-1-schnell", "FLUX.1 Schnell · fast image generation"),)),
    "zhipu": ProviderSpec("zhipu", "Zhipu BigModel", "CogView-3-Flash · account quota applies", "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/zai.png", (("cogview-3-flash", "CogView-3-Flash · image model"),)),
    "aihorde": ProviderSpec("aihorde", "AI Horde", "Community GPU queue · availability varies", "https://aihorde.net/favicon.ico", (("stable-diffusion", "Stable Diffusion · community-selected worker"),)),
}

# AshenAI keeps one Great Sage voice identity across multiple TTS backends.
# Each provider exposes the same Zeus/Orus persona through its own adapter.
VOICE_PROVIDERS = {
    "deepgram": ProviderSpec("deepgram", "Deepgram", "Aura-2 Zeus · Great Sage voice", "https://cdn.simpleicons.org/deepgram", (("aura-2-zeus-en", "Aura-2 Zeus · Great Sage voice"),)),
    "cloudflare": ProviderSpec("cloudflare", "Cloudflare Workers AI", "Aura-1 Zeus · Workers AI allocation", "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/cloudflare-color.png", (("@cf/deepgram/aura-1", "Aura-1 Zeus · Great Sage voice"),)),
    "google": ProviderSpec("google", "Google AI Studio", "Gemini Flash TTS · Orus voice", "https://aistudio.google.com/favicon.ico", (("gemini-3.8-flash-tts", "Gemini Flash TTS · Orus voice"),)),
}
