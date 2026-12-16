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
        "description": "AI platform for enterprises",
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
    "groq": {
        "name": "Groq",
        "emoji": "",
        "emoji_id": None,
        "primary_color": "f55036",
        "logo_url": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/dark/groq.png",
        "fallback_emoji": "",
        "description": "Fast inference API for open models",
    },
    "together": {
        "name": "Together AI",
        "emoji": "",
        "emoji_id": None,
        "primary_color": "000000",
        "logo_url": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/together-color.png",
        "fallback_emoji": "",
        "description": "Hosted open models and inference API",
    },
    "cerebras": {
        "name": "Cerebras",
        "emoji": "",
        "emoji_id": None,
        "primary_color": "000000",
        "logo_url": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/cerebras-color.png",
        "fallback_emoji": "",
        "description": "High-speed AI inference platform",
    },
    "gemini": {
        "name": "Google Gemini",
        "emoji": "",
        "emoji_id": None,
        "primary_color": "4285f4",
        "logo_url": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/google-color.png",
        "fallback_emoji": "",
        "description": "Google Gemini models and API",
    },
    "deepgram": {
        "name": "Deepgram",
        "emoji": "",
        "emoji_id": None,
        "primary_color": "13ef93",
        "logo_url": "https://cdn.simpleicons.org/deepgram",
        "fallback_emoji": "",
        "description": "Speech generation and voice API",
    },
    "cloudflare": {
        "name": "Cloudflare Workers AI",
        "emoji": "",
        "emoji_id": None,
        "primary_color": "f38020",
        "logo_url": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/cloudflare-color.png",
        "fallback_emoji": "",
        "description": "Workers AI inference for image and voice",
    },
    "zhipu": {
        "name": "Zhipu BigModel",
        "emoji": "",
        "emoji_id": None,
        "primary_color": "4b70f5",
        "logo_url": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/zai.png",
        "fallback_emoji": "",
        "description": "BigModel API and CogView image generation",
    },
    "aihorde": {
        "name": "AI Horde",
        "emoji": "",
        "emoji_id": None,
        "primary_color": "000000",
        "logo_url": "https://aihorde.net/favicon.ico",
        "fallback_emoji": "",
        "description": "Volunteer-run community image generation queue",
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
    "cohere": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/cohere-color.png",
    "openrouter": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/openrouter-color.png",
    "groq": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/dark/groq.png",
    "together": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/together-color.png",
    "cerebras": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/cerebras-color.png",
    "cloudflare": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/cloudflare-color.png",
    "zhipu": "https://raw.githubusercontent.com/lobehub/lobe-icons/refs/heads/master/packages/static-png/light/zai.png",
    "deepgram": "https://cdn.simpleicons.org/deepgram",
    "aihorde": "https://aihorde.net/favicon.ico",
}

def logo_url(provider: str) -> str | None:
    """Direct static provider logo URL used in setup embeds and search results."""
    key = (provider or "").strip().lower()
    value = PROVIDER_LOGO_URLS.get(key) or get_provider_info(key).get("logo_url")
    return value if isinstance(value, str) and value.startswith("https://") else None


def model_logo_url(model: str, provider: str | None = None) -> str | None:
    """Resolve a model-family logo, falling back to its API provider logo."""
    model_id = (model or "").strip()
    publisher = model_id.split("/", 1)[0].lower() if "/" in model_id else ""
    aliases = {
        "meta-llama": "meta", "anthropic": "anthropic", "openai": "openai",
        "deepseek": "deepseek", "mistralai": "mistral", "google": "google",
        "qwen": "meta", "zhipu": "zhipu",
    }
    candidate = aliases.get(publisher, publisher) if publisher else (provider or "")
    return logo_url(candidate) or (logo_url(provider) if provider else None)


def get_provider_info(provider: str) -> dict:
    """Get branding information for a provider."""
    return PROVIDER_BRANDING.get(
        provider.lower(),
        {
            "name": provider.title(),
            "emoji": "⚪",
            "emoji_id": None,
            "primary_color": "unknown",
            "logo_url": None,
            "fallback_emoji": "⚪",
            "description": "Unknown provider",
        },
    )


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
