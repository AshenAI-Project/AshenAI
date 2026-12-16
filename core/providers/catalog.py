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

VOICE_PROVIDERS = {
    "cloudflare": ProviderSpec("cloudflare", "Cloudflare Workers AI", "Aura-1 · Zeus male voice", IMAGE_PROVIDERS["cloudflare"].logo_url, (("@cf/deepgram/aura-1", "Aura-1 · Zeus voice"),)),
    "google": ProviderSpec("google", "Google AI Studio", "Gemini Flash TTS · Orus voice", "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/google-color.png", (("gemini-3.8-flash-tts", "Gemini Flash TTS · Orus voice"),)),
    "deepgram": ProviderSpec("deepgram", "Deepgram", "Aura-2 Zeus · consistent male Great Sage voice", "https://cdn.simpleicons.org/deepgram", (("aura-2-zeus-en", "Aura-2 Zeus · Great Sage voice"),)),
}
