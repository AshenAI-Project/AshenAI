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
        "nvidia/nemotron-3-ultra-550b-a55b:free",
        "nvidia/nemotron-3.5-super-vl:free",
        "nvidia/nemotron-3.5-lightning:free",
        "recursive/flint-v1.1:free",
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
        "liquid/lfm-3-1.7b:free",
        "z-ai/glm-5.3:free",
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
    "cloudflare": [
        "@cf/zai-org/glm-4.7-flash",
        "@cf/google/gemma-4-26b-a4b-it",
        "@cf/nvidia/nemotron-3-120b-a12b",
    ],
    "xai": ["grok-4.6"],
    "fireworks": ["accounts/fireworks/models/llama-v3p3-70b-instruct"],
    "deepinfra": ["deepseek-ai/DeepSeek-V4-Flash-0731"],
    "sambanova": ["gpt-oss-120b", "gemma-4-31B-it", "DeepSeek-R1"],
    "nvidia": ["openai/gpt-oss-20b", "nvidia/nemotron-3.5-lightning-30b-a3b"],
    "chutes": ["Qwen/Qwen3-32B-TEE"],
    "siliconflow": ["tencent/Hunyuan-MT-7B"],
    "zai": ["glm-4.7-flash", "glm-4.5-flash", "glm-4.6v-flash"],
    "llm7": ["fast", "default", "gpt-oss:20b"],
    "huggingface": ["deepseek-ai/DeepSeek-V4.1-Flash", "meta-llama/Meta-Llama-3.3-70B-Instruct"],
    "anthropic": [
        "claude-sonnet-4-5",
        "claude-opus-4-1",
        "claude-3-7-sonnet-latest",
        "claude-3-5-haiku-latest",
    ],
}


# Models eligible for a no-charge provider free tier or explicitly free route.
# Only provider/model routes that can be safely identified as no-charge are listed.
# Conditional account-level trials and quota-overage services remain Paid-mode only.
# Providers whose published Free tier is conditional on the account staying
# on a no-payment-method plan. Free-mode setup requires an explicit user
# attestation before the credential is tested and saved. AshenAI cannot inspect
# the provider's billing dashboard, so the user must keep this account state.
FREE_TIER_ATTESTATION: dict[str, str] = {
    "groq": (
        "Groq Free tier only. Confirm your Groq console shows the Free plan "
        "and Developer tier is not enabled; Developer tier is usage-billed."
    ),
    "sambanova": (
        "SambaNova Free tier only. Confirm no payment method is linked; "
        "Developer tier is selected when one is linked."
    ),
}

FREE_MODELS: dict[str, list[str]] = {
    # Dynamic router avoids pinning stale free-model IDs. It selects an
    # available free endpoint at request time.
    "openrouter": ["openrouter/free"],
    # Groq Free plan limits are distinct from its paid Developer plan.
    # Setup requires the user to attest that their account remains Free.
    "groq": [
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "qwen/qwen3.8-27b",
    ],
    # SambaNova applies Free Tier when no payment method is linked; Developer
    # Tier is applied when one is linked. Model IDs follow its official catalog.
    "sambanova": ["gpt-oss-120b", "gemma-4-31B-it"],
    # Gemini is deliberately not enrolled: account/project Free-tier
    # eligibility is not guaranteed and some otherwise-valid projects receive
    # 403 with Free-tier-unavailable. Cloudflare Workers AI can incur overage.
}

def free_tier_attestation(provider: str) -> str | None:
    """Return the required user confirmation for conditional free-tier providers."""
    return FREE_TIER_ATTESTATION.get(str(provider or "").strip().lower())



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
        "gemini-3.8-flash": "Gemini Free tier is project/account eligibility dependent; paid tier is billed. AshenAI cannot inspect tier · Paid mode required",
        "gemini-3.5-flash-lite": "Gemini Free tier is project/account eligibility dependent; paid tier is billed. AshenAI cannot inspect tier · Paid mode required",
    },
    "openrouter": {
        "openrouter/free": "Automatically routes to available free models",
    },
    "groq": {
        "openai/gpt-oss-120b": "Groq Free plan · capped quota · no payment method; confirm account tier during setup",
        "openai/gpt-oss-20b": "Groq Free plan · capped quota · no payment method; confirm account tier during setup",
        "qwen/qwen3.8-27b": "Groq Free plan · capped quota · no payment method; confirm account tier during setup",
    },
    "cloudflare": {
        "@cf/zai-org/glm-4.7-flash": "Cloudflare Workers AI model · account billing plan applies",
        "@cf/meta/llama-3.2-1b-instruct": "Small model · Cloudflare 10,000-Neuron daily free allocation",
        "@cf/meta/llama-3.2-3b-instruct": "Lightweight chat model · Cloudflare daily free allocation",
        "@cf/meta/llama-3.1-8b-instruct-fp8-fast": "Balanced open model · Cloudflare daily free allocation",
    },
    "sambanova": {
        "gpt-oss-120b": "SambaNova Free tier · no payment method linked; confirm account tier during setup",
        "gemma-4-31B-it": "SambaNova Free tier · no payment method linked; confirm account tier during setup",
    },
    "cohere": {
        "command-r7b-12-2024": "Trial eligibility cannot be verified · Paid mode required",
        "command-r-08-2024": "Trial eligibility cannot be verified · Paid mode required",
    },
}

def billing_label(provider: str, model: str) -> str:
    """Return a conservative user-facing billing label for one provider/model.

    A model is labelled FREE only when it is in the runtime free allow-list and
    its provider does not require account-tier attestation. Conditional provider
    tiers remain CONDITIONAL FREE. Discovery data may add a reviewed classification,
    but unknown or merely discovered models are never guessed to be Paid or Free.
    """
    provider_id = str(provider or "").strip().lower()
    model_id = str(model or "").strip()
    if not provider_id or not model_id:
        return "UNVERIFIED"
    if is_free_model(provider_id, model_id):
        return "CONDITIONAL FREE" if free_tier_attestation(provider_id) else "FREE"
    try:
        from . import provider_intelligence
        providers = provider_intelligence.snapshot().get("providers", {})
        for item in providers.values():
            if item.get("adapter_id") != provider_id:
                continue
            for discovered in item.get("models", []):
                if not isinstance(discovered, dict) or discovered.get("id") != model_id:
                    continue
                classification = str(discovered.get("billing_classification") or "").lower()
                return {
                    "conditional_free": "CONDITIONAL FREE",
                    "permanent_free": "FREE",
                    "paid": "PAID",
                    "trial": "TRIAL / CREDITS",
                    "renewable_credits": "TRIAL / CREDITS",
                }.get(classification, "UNVERIFIED")
    except (ImportError, AttributeError, TypeError):
        pass
    return "UNVERIFIED"


def model_description(provider: str, model: str) -> str:
    """Short catalogue hint, without claiming live availability or pricing."""
    description = MODEL_DESCRIPTIONS.get(provider, {}).get(model, "Provider-listed model")
    return f"{description} · Free route" if is_free_model(provider, model) else description


def _context_tokens(value) -> int | None:
    """Parse discovery context sizes without guessing unknown formats."""
    import re
    match = re.fullmatch(r"\s*([0-9]+(?:\.[0-9]+)?)\s*([KMG]?)\s*", str(value or ""), re.I)
    if not match:
        return None
    try:
        amount = float(match.group(1))
        unit = match.group(2).upper()
        return int(amount * {"": 1, "K": 1024, "M": 1024 ** 2, "G": 1024 ** 3}[unit])
    except (OverflowError, ValueError):
        return None


def model_capabilities(provider: str, model: str) -> dict:
    """Return conservative capability metadata from the discovery snapshot."""
    provider_id = str(provider or "").strip().lower()
    model_id = str(model or "").strip()
    try:
        from . import provider_intelligence
        providers = provider_intelligence.snapshot().get("providers", {})
        for item in providers.values():
            if not isinstance(item, dict) or item.get("adapter_id") != provider_id:
                continue
            for discovered in item.get("models", []):
                if not isinstance(discovered, dict) or discovered.get("id") != model_id:
                    continue
                modality = str(discovered.get("modality") or "").lower()
                has_text = "text" in modality or "multimodal" in modality
                has_vision = "vision" in modality or "image" in modality
                has_audio = "audio" in modality
                has_video = "video" in modality
                return {
                    "text_input": True if has_text else (False if modality else None),
                    "vision_input": True if has_vision else (False if "text" in modality else None),
                    "audio_input": True if has_audio else (False if "text" in modality else None),
                    "video_input": True if has_video else (False if "text" in modality else None),
                    "tool_calling": discovered.get("tool_calling") if isinstance(discovered.get("tool_calling"), bool) else None,
                    "json_schema": discovered.get("json_schema") if isinstance(discovered.get("json_schema"), bool) else None,
                    "context_window_tokens": _context_tokens(discovered.get("context")),
                    "source": "provider_discovery",
                }
    except (ImportError, AttributeError, TypeError):
        pass
    if model_id in MODELS.get(provider_id, []):
        return {
            "text_input": True, "vision_input": None, "audio_input": None,
            "video_input": None, "tool_calling": None, "json_schema": None,
            "context_window_tokens": None, "source": "curated_chat_catalog",
        }
    return {
        "text_input": None, "vision_input": None, "audio_input": None,
        "video_input": None, "tool_calling": None, "json_schema": None,
        "context_window_tokens": None, "source": "unknown",
    }


def model_supports_capabilities(provider: str, model: str, required) -> bool:
    """Only return True when every requested capability is explicitly known."""
    capabilities = model_capabilities(provider, model)
    return all(capabilities.get(str(name)) is True for name in required)


def infer_task_hint(prompt: str | None) -> str:
    """Classify a prompt for fallback ranking; this never changes billing eligibility."""
    value = str(prompt or "")
    lowered = value.lower()
    if len(value) >= 20000:
        return "long_context"
    if "```" in value or any(
        token in lowered for token in (
            "python", "javascript", "typescript", "sql", "debug",
            "stack trace", "compile", "api endpoint", "write code",
            "fix code", "review code", "refactor",
        )
    ):
        return "coding"
    if any(
        token in lowered for token in (
            "reason through", "prove that", "derive", "analyze",
            "analyse", "evaluate", "compare the trade-offs",
            "step by step", "logic puzzle",
        )
    ):
        return "reasoning"
    return "general"


def task_affinity(provider: str, model: str, task_hint: str) -> int:
    """Small transparent ranking heuristic; unknown models keep catalog order."""
    name = str(model or "").lower()
    description = MODEL_DESCRIPTIONS.get(provider, {}).get(model, "").lower()
    if task_hint == "coding":
        if any(token in name for token in ("codestral", "codex", "coder")):
            return 3
        if "code" in description or "coding" in description:
            return 2
        if provider in {"openai", "anthropic", "deepseek"} and any(
            token in name for token in ("gpt-4.1", "sonnet", "opus", "deepseek")
        ):
            return 1
    elif task_hint == "reasoning":
        if any(token in name for token in (
            "reasoner", "reasoning", "o1", "o3", "o4", "-r1", "deepseek-r1"
        )):
            return 3
        if "reasoning" in description:
            return 2
        if provider in {"anthropic", "gemini"} and any(
            token in name for token in ("sonnet", "opus", "gemini-3")
        ):
            return 1
    elif task_hint == "long_context":
        context = model_capabilities(provider, model).get("context_window_tokens")
        return 2 if isinstance(context, int) and context >= 32 * 1024 else 0
    return 0


def rank_models_for_task(provider: str, model_ids: list[str], task_hint: str = "general") -> list[str]:
    """Stable task-aware ordering while preserving catalog order for ties."""
    if task_hint not in {"coding", "reasoning", "long_context"}:
        return list(model_ids)
    return [
        model for _index, model in sorted(
            enumerate(model_ids),
            key=lambda item: (-task_affinity(provider, item[1], task_hint), item[0]),
        )
    ]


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
    if current_model and is_free_model(provider, current_model):
        out.append(current_model)
    for model in free_models(provider):
        if model not in out:
            out.append(model)
    return out[:limit]


def catalog(provider: str) -> list[str]:
    """Return curated models plus refreshed discovery IDs for native adapters.

    Discovery data improves model selection but never changes FREE_MODELS.
    """
    out = list(MODELS.get(provider or "", []))
    try:
        from . import provider_intelligence
        discovered = provider_intelligence.snapshot().get("providers", {})
        for item in discovered.values():
            if item.get("adapter_id") != provider:
                continue
            for model in item.get("models", []):
                model_id = model.get("id") if isinstance(model, dict) else None
                if isinstance(model_id, str) and model_id.strip() and model_id not in out:
                    out.append(model_id.strip())
    except (ImportError, AttributeError, TypeError):
        pass
    return out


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
