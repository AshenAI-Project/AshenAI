"""Provider branding registry for AshenAI.

Maps providers to their official branding information including emojis,
logo URLs, descriptions, and optional custom Discord application emoji IDs.

Structure per provider:
    name: str - Provider display name
    emoji: str - Unicode fallback emoji (always available)
    emoji_id: Optional[int] - Discord application emoji snowflake ID (None until uploaded)
    primary_color: str - CSS color hex code for theming
    logo_url: Optional[str] - Source logo URL (LobeHub Icons or None)
    fallback_emoji: str - Unicode fallback emoji
    description: str - Provider description
"""

import json
from pathlib import Path

PROVIDER_BRANDING = {
    "openai": {
        "name": "OpenAI",
        "emoji": "🟢",
        "emoji_id": None,
        "primary_color": "1e73be",
        "logo_url": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/dark/openai.png",
        "fallback_emoji": "🟢",
        "description": "Research company deploying safe artificial general intelligence",
    },
    "anthropic": {
        "name": "Anthropic",
        "emoji": "🟣",
        "emoji_id": None,
        "primary_color": "ff0080",
        "logo_url": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/dark/anthropic.png",
        "fallback_emoji": "🟣",
        "description": "AI safety and research company",
    },
    "google": {
        "name": "Google DeepMind",
        "emoji": "🔴",
        "emoji_id": None,
        "primary_color": "4285f4",
        "logo_url": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/google-color.png",
        "fallback_emoji": "🔴",
        "description": "Artificial intelligence research organization",
    },
    "meta": {
        "name": "Meta",
        "emoji": "🟡",
        "emoji_id": None,
        "primary_color": "25d366",
        "logo_url": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/meta-color.png",
        "fallback_emoji": "🟡",
        "description": "Technology company",
    },
    "deepseek": {
        "name": "DeepSeek",
        "emoji": "🟦",
        "emoji_id": None,
        "primary_color": "7b00ff",
        "logo_url": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/deepseek-color.png",
        "fallback_emoji": "🟦",
        "description": "Artificial intelligence company",
    },
    "qwen": {
        "name": "Qwen (Alibaba)",
        "emoji": "🟪",
        "emoji_id": None,
        "primary_color": "7a5cbf",
        "logo_url": None,
        "fallback_emoji": "🟪",
        "description": "Large language model by Alibaba",
    },
    "mistral": {
        "name": "Mistral AI",
        "emoji": "🟤",
        "emoji_id": None,
        "primary_color": "bb2ace",
        "logo_url": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/mistral-color.png",
        "fallback_emoji": "🟤",
        "description": "AI research and deployment company",
    },
    "xai": {
        "name": "xAI",
        "emoji": "⚪",
        "emoji_id": None,
        "primary_color": "unknown",
        "logo_url": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/dark/xai.png",
        "fallback_emoji": "⚪",
        "description": "Elon Musk's AI company",
    },
    "cohere": {
        "name": "Cohere",
        "emoji": "🟧",
        "emoji_id": None,
        "primary_color": "0000ff",
        "logo_url": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/cohere-color.png",
        "fallback_emoji": "🟧",
        "description": "Trial/production key cannot be distinguished · Paid mode required",
    },
    "openrouter": {
        "name": "OpenRouter",
        "emoji": "🟪",
        "emoji_id": None,
        "primary_color": "unknown",
        "logo_url": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/openrouter-color.png",
        "fallback_emoji": "🟪",
        "description": "Model routing platform",
    },

}



PROVIDER_LOGO_URLS = {
    "openai": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/dark/openai.png",
    "anthropic": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/dark/anthropic.png",
    "google": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/google-color.png",
    "gemini": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/google-color.png",
    "meta": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/meta-color.png",
    "deepseek": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/deepseek-color.png",
    "mistral": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/mistral-color.png",
    "xai": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/dark/xai.png",
    "fireworks": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/fireworks-color.png",
    "deepinfra": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/deepinfra-color.png",
    "sambanova": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/sambanova-color.png",
    "nvidia": "https://cdn.simpleicons.org/nvidia",
    "huggingface": "https://cdn.simpleicons.org/huggingface",
    "cohere": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/cohere-color.png",
    "openrouter": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/openrouter-color.png",
    "bifrost": "https://mintcdn.com/bifrost/qFMmk8bNSnvgFYDI/media/bifrost-logo.png?fit=max&auto=format&n=qFMmk8bNSnvgFYDI&q=85&s=6af701a560aee4103444fa017b226cf0",
    "groq": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/dark/groq.png",
    "together": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/together-color.png",
    "cerebras": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/cerebras-color.png",
    "cloudflare": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/cloudflare-color.png",
    "zhipu": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/zai.png",
    "zai": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/zai.png",
    "fal": "https://fal.ai/favicon.ico",
    "qwen": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/qwen-color.png",
    "deepgram": "https://deepgram.com/apple-icon.png?apple-icon.3lzbh04bm-n0p.png",
    "flux": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/flux.png",
    "stability": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/stability-color.png",
    "cogview": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/cogview-color.png",
    "aihorde": "https://aihorde.net/favicon.ico",
}

PROVIDER_IMAGE_URLS = {
    # Official Deepgram homepage social image; used as the Great Sage Voice hero artwork.
    "deepgram": "https://cdn.sanity.io/images/zf5tfwjf/production/7fda761638aa69f0a1a482d154745816a5278053-1200x630.jpg?w=1200&h=630",
}

PROVIDER_DETAILS = {
    "groq": ("Groq", "Fast inference API for open models"),
    "together": ("Together AI", "Hosted open models and inference API"),
    "cerebras": ("Cerebras", "High-speed AI inference platform"),
    "gemini": ("Google Gemini", "Google Gemini models and API"),
    "deepgram": ("Deepgram", "Speech generation and voice API"),
    "cloudflare": ("Cloudflare Workers AI", "Account billing and daily Neurons quota apply · Paid mode required"),
    "xai": ("xAI", "Grok models through xAI's OpenAI-compatible API"),
    "fireworks": ("Fireworks AI", "Hosted open-model inference · paid usage"),
    "deepinfra": ("DeepInfra", "OpenAI-compatible model inference · usage-based billing"),
    "sambanova": ("SambaNova", "OpenAI-compatible accelerated inference · paid usage"),
    "nvidia": ("NVIDIA NIM", "Hosted NVIDIA inference microservices · account billing applies"),
    "huggingface": ("Hugging Face", "Inference Providers router · provider billing applies"),
    "zhipu": ("Zhipu BigModel", "BigModel API and CogView image generation"),
    "aihorde": ("AI Horde", "Volunteer-run community image generation queue"),
    "bifrost": ("Bifrost", "Owner-configured AI gateway · user-owned virtual key · Paid mode required"),
}

def logo_url(provider: str) -> str | None:
    """Direct static provider logo URL used in setup embeds and search results."""
    key = (provider or "").strip().lower()
    value = PROVIDER_LOGO_URLS.get(key) or get_provider_info(key).get("logo_url")
    return value if isinstance(value, str) and value.startswith("https://") else None


def image_url(provider: str) -> str | None:
    """Return a verified provider hero/banner image when one is available."""
    key = (provider or "").strip().lower()
    value = PROVIDER_IMAGE_URLS.get(key)
    return value if isinstance(value, str) and value.startswith("https://") else None


def model_logo_url(model: str, provider: str | None = None) -> str | None:
    """Resolve a model-family logo, including hosted model IDs with provider prefixes."""
    model_id = (model or "").strip().lower()
    provider_key = (provider or "").strip().lower()
    if provider_key == "deepgram":
        return logo_url("deepgram")
    publisher = model_id.split("/", 1)[0] if "/" in model_id else ""
    aliases = {
        "meta-llama": "meta", "anthropic": "anthropic", "openai": "openai",
        "deepseek": "deepseek", "mistralai": "mistral", "google": "google",
        "qwen": "qwen", "zhipu": "zhipu", "black-forest-labs": "flux",
    }
    if publisher in aliases:
        return logo_url(aliases[publisher])
    # Hosted model IDs may start with a routing namespace (e.g. @cf/) rather
    # than the model publisher, so also match known family names in the ID.
    family_tokens = (
        ("black-forest-labs", "flux"), ("flux", "flux"),
        ("stable-diffusion", "stability"), ("stability", "stability"),
        ("cogview", "cogview"), ("aura-", "deepgram"),
        ("gemini", "google"), ("claude", "anthropic"),
        ("gpt-", "openai"), ("llama", "meta"), ("qwen", "qwen"),
    )
    for token, family in family_tokens:
        if token in model_id:
            return logo_url(family)
    candidate = aliases.get(publisher, publisher) if publisher else (provider or "")
    return logo_url(candidate) or (logo_url(provider) if provider else None)


def get_provider_info(provider: str) -> dict:
    """Get branding information for a provider."""
    key = provider.lower()
    if key in PROVIDER_BRANDING:
        return PROVIDER_BRANDING[key]
    name, description = PROVIDER_DETAILS.get(key, (provider.title(), "Unknown provider"))
    return {
        "name": name,
        "emoji": "⚪",
        "emoji_id": None,
        "primary_color": "unknown",
        "logo_url": PROVIDER_LOGO_URLS.get(key),
        "fallback_emoji": "⚪",
        "description": description,
    }


# Mapping of emoji names to Unicode characters for backward compatibility
EMOJI_FALLBACK_MAP = {
    "🟢": "openai",
    "🟣": "anthropic",
    "🔴": "google",
    "🟡": "meta",
    "🟦": "deepseek",
    "🟪": "qwen_or_openrouter",
    "🟤": "mistral",
    "⚪": "xai",
    "🟧": "cohere",
}


def get_emoji_for_provider(provider: str) -> str:
    """Get the Unicode emoji for a provider, using fallback if needed."""
    info = get_provider_info(provider)
    return ""


# Visible fallback icons for gateway providers without a custom emoji ID yet.
PROVIDER_FALLBACK_EMOJI = {}


def load_runtime_emojis(path: str | Path = "provider_emojis.json") -> dict[str, str]:
    """Emoji IDs created at runtime by the bot's startup sync (if any)."""
    try:
        data = json.loads(Path(path).read_text())
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): str(v) for k, v in data.items() if v}


def provider_label(provider: str) -> str:
    """Display label with the provider's custom emoji ID or fallback icon."""
    if not provider:
        return "unknown"
    info = get_provider_info(provider)
    emoji_id = info.get("emoji_id") or load_runtime_emojis().get(provider)
    if emoji_id:
        try:
            numeric_id = int(emoji_id)
        except (TypeError, ValueError, OverflowError):
            numeric_id = 0
        if numeric_id > 0:
            return f"<:{provider}:{numeric_id}> {provider}"
    return provider
