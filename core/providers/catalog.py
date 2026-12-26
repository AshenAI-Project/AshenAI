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
    requires_paid_mode: bool = True

IMAGE_PROVIDERS = {
    "fal": ProviderSpec("fal", "fal.ai", "FLUX.1 Schnell · queued image inference; usage is billed by fal.ai", "https://fal.ai/favicon.ico", (("fal-ai/flux/schnell", "FLUX.1 Schnell · fast image generation"),)),
    "cloudflare": ProviderSpec("cloudflare", "Cloudflare Workers AI", "FLUX.1 Schnell · account quota and billing depend on your Cloudflare plan", "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/cloudflare-color.png", (("@cf/black-forest-labs/flux-1-schnell", "FLUX.1 Schnell · fast image generation"),)),
    "zhipu": ProviderSpec("zhipu", "Z.AI", "GLM-Image · paid image generation ($0.015/image); personal keys require Paid mode", "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/zai.png", (("glm-image", "GLM-Image · paid image generation"),)),
    "aihorde": ProviderSpec("aihorde", "AI Horde", "Community GPU queue · free volunteer service; availability and wait time vary", "https://aihorde.net/favicon.ico", (("stable-diffusion", "Stable Diffusion · community-selected worker"),), requires_paid_mode=False),
}

def media_provider_available(service: str, provider: str, billing_mode: str) -> bool:
    registry = IMAGE_PROVIDERS if service == "image" else VOICE_PROVIDERS if service == "voice" else {}
    spec = registry.get(provider)
    if spec is None:
        return False
    return str(billing_mode or "free").strip().lower() == "paid" or not spec.requires_paid_mode


# One fixed masculine Great Sage voice and one synthesis engine. This prevents
# provider/model switching from changing the character's identity or delivery.
VOICE_PROVIDERS = {
    "deepgram": ProviderSpec("deepgram", "Deepgram", "Flux Cliff · fixed masculine Great Sage voice; account quota and billing vary", "https://deepgram.com/apple-icon.png?apple-icon.3lzbh04bm-n0p.png", (("flux-cliff-en", "Flux Cliff · masculine English voice"),)),
}
