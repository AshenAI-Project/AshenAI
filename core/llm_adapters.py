"""Provider-neutral adapter registry for AshenAI's in-process LLM gateway."""
from __future__ import annotations
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping
import re
from urllib.parse import quote

@dataclass(frozen=True, slots=True)
class AdapterSpec:
    provider_id: str
    display_name: str
    protocol: str
    base_url: str | None
    chat_path: str
    model_list_path: str | None
    credential_scheme: str
    transport_features: frozenset[str]
    model_list_base_url: str | None = None
    model_list_credential_scheme: str | None = None

_TEXT_STREAM = frozenset({"text_chat", "streaming_chat"})
# Only enable live discovery where the provider documents the catalog endpoint.
# Missing entries intentionally use curated model IDs instead of guessing /models.
_MODEL_LIST_PATHS = {
    "deepseek": "/models",
    "openrouter": "/models",
    "mistral": "/models",
    "cerebras": "/models",
    "gemini": "/models",
    "cohere": "/models",
    "xai": "/language-models",
    "sambanova": "/api/v1/models",
    "huggingface": "/models",
    "chutes": "/models",
    "llm7": "/models",
    "anthropic": "/models",
}
_OPENAI_BASES = {
    "openai": ("OpenAI", "https://api.openai.com/v1"),
    "groq": ("Groq", "https://api.groq.com/openai/v1"),
    "deepseek": ("DeepSeek", "https://api.deepseek.com"),
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1"),
    "mistral": ("Mistral", "https://api.mistral.ai/v1"),
    "together": ("Together AI", "https://api.together.xyz/v1"),
    "cerebras": ("Cerebras", "https://api.cerebras.ai/v1"),
    "gemini": ("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai"),
    "cohere": ("Cohere", "https://api.cohere.ai/compatibility/v1"),
    "xai": ("xAI", "https://api.grok.com/v1"),
    "fireworks": ("Fireworks AI", "https://api.fireworks.ai/inference/v1"),
    "deepinfra": ("DeepInfra", "https://api.deepinfra.com/v1/openai"),
    "sambanova": ("SambaNova", "https://api.sambanova.ai/v1"),
    "nvidia": ("NVIDIA NIM", "https://integrate.api.nvidia.com/v1"),
    "huggingface": ("Hugging Face", "https://router.huggingface.co/v1"),
    "chutes": ("Chutes", "https://llm.chutes.ai/v1"),
    "siliconflow": ("SiliconFlow", "https://api.siliconflow.com/v1"),
    "zai": ("Z AI", "https://api.z.ai/api/paas/v4"),
    "llm7": ("LLM7", "https://api.llm7.io/v1"),
}
_specs = {
    key: AdapterSpec(key, name, "openai_compatible_chat_completions", base,
                     "/chat/completions", _MODEL_LIST_PATHS.get(key), "bearer", _TEXT_STREAM)
    for key, (name, base) in _OPENAI_BASES.items()
}
# Gemini chat uses the OpenAI-compatible API, but its documented model catalog
# is the native Gemini API and requires x-goog-api-key authentication.
_specs["fireworks"] = AdapterSpec(
    "fireworks", "Fireworks AI", "openai_compatible_chat_completions",
    "https://api.fireworks.ai/inference/v1", "/chat/completions", None, "bearer", _TEXT_STREAM,
)
_specs["deepseek"] = AdapterSpec(
    "deepseek", "DeepSeek", "openai_compatible_chat_completions",
    "https://api.deepseek.com", "/chat/completions", "/models", "bearer", _TEXT_STREAM,
    model_list_base_url="https://api.deepseek.com",
)
_specs["sambanova"] = AdapterSpec(
    "sambanova", "SambaNova", "openai_compatible_chat_completions",
    "https://api.sambanova.ai/v1", "/chat/completions", "/api/v1/models", "bearer", _TEXT_STREAM,
    model_list_base_url="https://api.sambanovacloud.com",
)
_specs["gemini"] = AdapterSpec(
    "gemini", "Google Gemini", "openai_compatible_chat_completions",
    "https://generativelanguage.googleapis.com/v1beta/openai", "/chat/completions",
    "/models", "bearer", _TEXT_STREAM,
    model_list_base_url="https://generativelanguage.googleapis.com/v1beta",
    model_list_credential_scheme="x_goog_api_key",
)
_specs["cohere"] = AdapterSpec(
    "cohere", "Cohere", "openai_compatible_chat_completions",
    "https://api.cohere.ai/compatibility/v1", "/chat/completions", "/models",
    "bearer", _TEXT_STREAM, model_list_base_url="https://api.cohere.ai/v1",
)
_specs["anthropic"] = AdapterSpec(
    "anthropic", "Anthropic", "anthropic_messages",
    "https://api.anthropic.com/v1", "/messages", "/models", "x_api_key", _TEXT_STREAM,
    model_list_credential_scheme="anthropic_bearer",
)
_specs["cloudflare"] = AdapterSpec(
    "cloudflare", "Cloudflare Workers AI", "cloudflare_openai_compatible_chat",
    None, "/chat/completions", None, "account_id_and_bearer_token", _TEXT_STREAM
)
ADAPTERS: Mapping[str, AdapterSpec] = MappingProxyType(_specs)
NATIVE_ADAPTER_IDS = frozenset(ADAPTERS)
OPENAI_COMPAT_BASES: Mapping[str, str] = MappingProxyType({
    key: spec.base_url for key, spec in ADAPTERS.items()
    if spec.protocol == "openai_compatible_chat_completions" and spec.base_url
})
ANTHROPIC_MESSAGES_URL = "https://api.anthropic.com/v1/messages"


def get_adapter(provider_id: str) -> AdapterSpec | None:
    return ADAPTERS.get(provider_id.strip().lower()) if isinstance(provider_id, str) else None

def protocol_for(provider_id: str) -> str:
    spec = get_adapter(provider_id)
    return spec.protocol if spec else "unsupported"

def build_chat_target(provider_id: str, model: str, api_key: str) -> tuple[str, str, dict[str, str]]:
    spec = get_adapter(provider_id)
    if spec is None:
        raise ValueError("This provider does not have a registered native adapter.")
    headers = {"Content-Type": "application/json"}
    if spec.credential_scheme == "account_id_and_bearer_token":
        account_id, separator, token = api_key.partition("|")
        account_id, token = account_id.strip(), token.strip()
        if not separator or not account_id or not token:
            raise ValueError("Cloudflare setup requires ACCOUNT_ID|API_TOKEN.")
        if not re.fullmatch(r"[0-9a-fA-F]{32}", account_id):
            raise ValueError("Cloudflare account ID must be 32 hexadecimal characters.")
        account_path = quote(account_id, safe="")
        url = "https://api.cloudflare.com/client/v4/accounts/" + account_path + "/ai/v1" + spec.chat_path
        headers["Authorization"] = "Bearer " + token
        return url, model, headers
    if spec.protocol == "anthropic_messages":
        headers.update({"x-api-key": api_key, "anthropic-version": "2023-06-01"})
        return spec.base_url + spec.chat_path, model, headers
    if not spec.base_url:
        raise ValueError("The registered provider adapter has no base URL.")
    headers["Authorization"] = "Bearer " + api_key
    return spec.base_url + spec.chat_path, model, headers

def capability_report(provider_id: str) -> dict:
    spec = get_adapter(provider_id)
    if spec is None:
        return {"provider": provider_id, "adapterAvailable": False, "protocol": "unsupported",
                "transport": {}, "modelCapabilities": {"toolCalling": "not_tested", "vision": "not_tested",
                "jsonSchema": "not_tested", "contextWindow": "not_tested"}}
    return {"provider": spec.provider_id, "adapterAvailable": True, "protocol": spec.protocol,
            "transport": {name: "supported" for name in sorted(spec.transport_features)},
            "modelListEndpoint": "available" if spec.model_list_path else "not_implemented",
            "modelCapabilities": {"toolCalling": "not_tested", "vision": "not_tested",
            "jsonSchema": "not_tested", "contextWindow": "not_tested"}}
