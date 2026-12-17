"""Hand-maintained model catalog for /model autocomplete (guide A4).

No API calls, no key use. Model names change often: bump UPDATED when you
refresh a list. Typed names that are not in the list are still accepted by
/model -- the catalog only removes the most common beginner mistake.
"""

from . import db

UPDATED = "2026-12"

MODELS: dict[str, list[str]] = {
    "openai": [
        "gpt-4o",
        "gpt-4o-mini",
        "gpt-4.1",
        "gpt-4.1-mini",
        "gpt-4.1-nano",
        "o4-mini",
        "gpt-4-turbo",
        "gpt-3.5-turbo",
    ],
    "groq": [
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "qwen/qwen3.8-27b",
    ],
    "cloudflare": [
        "@cf/openai/gpt-oss-20b",
        "@cf/zai-org/glm-4.7-flash",
        "@cf/google/gemma-4-26b-a4b-it",
        "@cf/nvidia/nemotron-3-120b-a12b",
    ],
    "cohere": [
        "command-a-03-2025",
        "command-r7b-12-2024",
        "command-r-08-2024",
    ],
    "deepseek": ["deepseek-chat", "deepseek-reasoner"],
    "openrouter": [
        "openrouter/free",
        "openai/gpt-4o",
        "openai/gpt-4o-mini",
        "anthropic/claude-3.5-sonnet",
        "meta-llama/llama-3.3-70b-instruct",
        "meta-llama/llama-3.3-70b-instruct:free",
        "qwen/qwen-2.5-72b-instruct:free",
        "deepseek/deepseek-chat:free",
        "google/gemini-flash-1.5",
        "qwen/qwen-2.5-72b-instruct",
        "deepseek/deepseek-chat",
    ],
    "mistral": [
        "mistral-large-latest",
        "mistral-small-latest",
        "open-mistral-7b",
        "codestral-latest",
        "pixtral-large-latest",
    ],
    "together": [
        "meta-llama/Llama-3.3-70B-Instruct-Turbo",
        "meta-llama/Meta-Llama-3.1-8B-Instruct-Turbo",
        "Qwen/Qwen2.5-72B-Instruct-Turbo",
        "mistralai/Mixtral-8x7B-Instruct-v0.1",
    ],
    "cerebras": [
        "llama3.1-8b",
        "llama3.1-70b",
        "qwen-3-32b",
        "gpt-oss-120b",
    ],
    "gemini": [
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
    ],
    "anthropic": [
        "claude-sonnet-4-5",
        "claude-opus-4-1",
        "claude-3-7-sonnet-latest",
        "claude-3-5-haiku-latest",
    ],
}


# Models with a provider free tier (or, for OpenRouter, explicitly free routes).
# Ordered: try the lightest / most available first, then fall back in order when
# one is rate-limited or out of quota. Providers not listed here have no known
# free model in this catalog, so callers fall back to the global OpenRouter free
# route instead of silently charging a paid model.
FREE_MODELS: dict[str, list[str]] = {
    "openrouter": [
        "openrouter/free",
        "meta-llama/llama-3.3-70b-instruct:free",
        "qwen/qwen-2.5-72b-instruct:free",
        "deepseek/deepseek-chat:free",
    ],
    "groq": [
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "qwen/qwen3.8-27b",
    ],
    "gemini": [
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
    ],
    "cloudflare": [
        "@cf/openai/gpt-oss-20b",
        "@cf/zai-org/glm-4.7-flash",
        "@cf/google/gemma-4-26b-a4b-it",
        "@cf/nvidia/nemotron-3-120b-a12b",
    ],
    "cohere": [
        "command-r7b-12-2024",
        "command-r-08-2024",
    ],
}



MODEL_DESCRIPTIONS = {
    "openai": {
        "gpt-4o": "Multimodal general-purpose model",
        "gpt-4o-mini": "Lightweight general-purpose model",
        "gpt-4.1": "Advanced general-purpose model",
        "gpt-4.1-mini": "Balanced speed and capability",
        "gpt-4.1-nano": "Small, fast model",
        "o4-mini": "Reasoning-focused model",
    },
    "anthropic": {
        "claude-sonnet-4-5": "Advanced balanced Claude model",
        "claude-opus-4-1": "High-capability Claude model",
        "claude-3-7-sonnet-latest": "Reasoning-capable Claude model",
        "claude-3-5-haiku-latest": "Fast, lightweight Claude model",
    },
    "gemini": {
        "gemini-3.8-flash": "Fast general-purpose Gemini model · free-tier eligibility varies",
        "gemini-3.5-flash-lite": "Lightweight Gemini model · free-tier eligibility varies",
    },
    "openrouter": {
        "openrouter/free": "Automatically routes to available free models",
    },
    "groq": {
        "openai/gpt-oss-120b": "High-capability open model · free plan quota",
        "openai/gpt-oss-20b": "Fast open model · free plan quota",
        "qwen/qwen3.8-27b": "Qwen reasoning model · free plan quota",
    },
    "cloudflare": {
        "@cf/openai/gpt-oss-20b": "Open model · 10,000 free Neurons/day allocation",
        "@cf/zai-org/glm-4.7-flash": "Fast GLM model · free allocation applies",
    },
    "cohere": {
        "command-r7b-12-2024": "Lightweight Command model · trial quota",
        "command-r-08-2024": "Command R · trial quota",
    },
}

def model_description(provider: str, model: str) -> str:
    """Short catalogue hint, without claiming live availability or pricing."""
    description = MODEL_DESCRIPTIONS.get(provider, {}).get(model, "Provider-listed model")
    return f"{description} · Free route" if is_free_model(provider, model) else description


def free_models(provider: str) -> list[str]:
    return list(FREE_MODELS.get(provider or "", []))


def default_free_model(provider: str) -> str | None:
    models = free_models(provider)
    return models[0] if models else None


def is_free_model(provider: str, model: str | None) -> bool:
    if not model:
        return False
    if model in FREE_MODELS.get(provider or "", []):
        return True
    return provider == "openrouter" and (
        model == "openrouter/free" or model.endswith(":free")
    )


def free_candidates(
    provider: str, current_model: str | None = None, limit: int = 4
) -> list[str]:
    """Ordered models to try: the selected model first, then free fallbacks."""
    out: list[str] = []
    if current_model:
        out.append(current_model)
    for model in free_models(provider):
        if model not in out:
            out.append(model)
    return out[:limit]


def catalog(provider: str) -> list[str]:
    return list(MODELS.get(provider or "", []))


def search(
    provider: str, query: str = "", extra: list[str] | None = None, limit: int = 25
) -> list[str]:
    """Favorites first, then the catalog, filtered by what the user typed."""
    q = (query or "").strip().lower()
    out: list[str] = []
    for name in list(extra or []) + catalog(provider):
        if name in out:
            continue
        if q and q not in name.lower() and q not in model_description(provider, name).lower():
            continue
        out.append(name)
        if len(out) >= limit:
            break
    return out


async def favorites(user_id: int, provider: str) -> list[str]:
    rows = await db.fetchall(
        "SELECT model FROM favorite_models WHERE user_id=? AND provider=? ORDER BY model",
        (user_id, provider),
    )
    return [r["model"] for r in rows]
