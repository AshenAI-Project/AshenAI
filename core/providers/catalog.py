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
    "fal": ProviderSpec("fal", "fal.ai", "FLUX.1 Schnell · queued image inference; usage is billed by fal.ai", "https://fal.ai/favicon.ico", (("fal-ai/flux/schnell", "FLUX.1 Schnell · fast image generation"),)),
    "cloudflare": ProviderSpec("cloudflare", "Cloudflare Workers AI", "FLUX.1 Schnell · account quota and billing depend on your Cloudflare plan", "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/cloudflare-color.png", (("@cf/black-forest-labs/flux-1-schnell", "FLUX.1 Schnell · fast image generation"),)),
    "zhipu": ProviderSpec("zhipu", "Zhipu BigModel", "CogView-3-Flash is listed as a free model; account eligibility and quotas may vary", "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/zai.png", (("cogview-3-flash", "CogView-3-Flash · image model"),)),
    "aihorde": ProviderSpec("aihorde", "AI Horde", "Community GPU queue · availability and wait time vary", "https://aihorde.net/favicon.ico", (("stable-diffusion", "Stable Diffusion · community-selected worker"),)),
    "bifrost": ProviderSpec("bifrost", "Bifrost", "Owner-configured image gateway · use your own sk-bf-* virtual key; model support is verified by a real test", "https://mintcdn.com/bifrost/qFMmk8bNSnvgFYDI/media/bifrost-logo.png?fit=max&auto=format&n=qFMmk8bNSnvgFYDI&q=85&s=6af701a560aee4103444fa017b226cf0", ()),
}

# One fixed masculine Great Sage voice and one synthesis engine. This prevents
# provider/model switching from changing the character's identity or delivery.
VOICE_PROVIDERS = {
    "deepgram": ProviderSpec("deepgram", "Deepgram", "Flux Cliff · fixed masculine Great Sage voice; account quota and billing vary", "https://deepgram.com/apple-icon.png?apple-icon.3lzbh04bm-n0p.png", (("flux-cliff-en", "Flux Cliff · masculine English voice"),)),
}
