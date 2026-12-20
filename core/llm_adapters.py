"""Provider-neutral adapter registry for AshenAI's in-process LLM gateway."""
from __future__ import annotations
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping
import re
from urllib.parse import quote, urlsplit, urlunsplit
from core import config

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

_TEXT_STREAM = frozenset({"text_chat", "streaming_chat"})
_OPENAI_BASES = {
    "openai": ("OpenAI", "https://api.openai.com/v1"),
    "groq": ("Groq", "https://api.groq.com/openai/v1"),
    "deepseek": ("DeepSeek", "https://api.deepseek.com/v1"),
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1"),
    "mistral": ("Mistral", "https://api.mistral.ai/v1"),
    "together": ("Together AI", "https://api.together.xyz/v1"),
    "cerebras": ("Cerebras", "https://api.cerebras.ai/v1"),
    "gemini": ("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai"),
    "cohere": ("Cohere", "https://api.cohere.ai/compatibility/v1"),
    "xai": ("xAI", "https://api.x.ai/v1"),
    "fireworks": ("Fireworks AI", "https://api.fireworks.ai/inference/v1"),
    "deepinfra": ("DeepInfra", "https://api.deepinfra.com/v1/openai"),
    "sambanova": ("SambaNova", "https://api.sambanova.ai/v1"),
    "nvidia": ("NVIDIA NIM", "https://integrate.api.nvidia.com/v1"),
    "huggingface": ("Hugging Face", "https://router.huggingface.co/v1"),
    "chutes": ("Chutes", "https://llm.chutes.ai/v1"),
    "siliconflow": ("SiliconFlow", "https://api.siliconflow.com/v1"),
    "zai": ("Z AI", "https://open.bigmodel.cn/api/paas/v4"),
    "llm7": ("LLM7", "https://api.llm7.io/v1"),
}
_specs = {
    key: AdapterSpec(key, name, "openai_compatible_chat_completions", base,
                     "/chat/completions", "/models", "bearer", _TEXT_STREAM)
    for key, (name, base) in _OPENAI_BASES.items()
}
_specs["anthropic"] = AdapterSpec(
    "anthropic", "Anthropic", "anthropic_messages",
    "https://api.anthropic.com/v1", "/messages", "/models", "x_api_key", _TEXT_STREAM
)
_specs["cloudflare"] = AdapterSpec(
    "cloudflare", "Cloudflare Workers AI", "cloudflare_openai_compatible_chat",
    None, "/chat/completions", None, "account_id_and_bearer_token", _TEXT_STREAM
)
_specs["bifrost"] = AdapterSpec(
    "bifrost", "Bifrost", "openai_compatible_chat_completions",
    None, "/openai/v1/chat/completions", "/openai/v1/models",
    "bifrost_virtual_key", _TEXT_STREAM
)
ADAPTERS: Mapping[str, AdapterSpec] = MappingProxyType(_specs)
NATIVE_ADAPTER_IDS = frozenset(ADAPTERS)
OPENAI_COMPAT_BASES: Mapping[str, str] = MappingProxyType({
    key: spec.base_url for key, spec in ADAPTERS.items()
    if spec.protocol == "openai_compatible_chat_completions" and spec.base_url
})
ANTHROPIC_MESSAGES_URL = "https://api.anthropic.com/v1/messages"

def bifrost_base_url() -> str:
    """Validate the owner-configured Bifrost origin; users cannot supply this URL."""
    raw = config.BIFROST_URL
    if not raw:
        raise ValueError("Bifrost is not enabled by the AshenAI operator.")
    try:
        parsed = urlsplit(raw)
        hostname = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError:
        raise ValueError("The configured Bifrost URL is invalid.") from None
    normalized_path = parsed.path.rstrip("/")
    if (
        parsed.scheme not in {"https", "http"}
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or any(part == ".." for part in parsed.path.split("/"))
        or normalized_path.endswith("/openai")
        or normalized_path.endswith("/openai/v1")
    ):
        raise ValueError("The configured Bifrost URL must be a clean HTTP(S) gateway root/path without credentials, query, fragment, or the /openai/v1 suffix.")
    if parsed.scheme != "https":
        loopback = hostname in {"localhost", "127.0.0.1", "::1"}
        if not (parsed.scheme == "http" and (loopback or config.BIFROST_ALLOW_INSECURE_HTTP)):
            raise ValueError("Bifrost must use HTTPS unless the operator explicitly allows trusted internal HTTP.")
    if port is not None and not 1 <= port <= 65535:
        raise ValueError("The configured Bifrost port is invalid.")
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path.rstrip("/"), "", ""))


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
    if spec.credential_scheme == "bifrost_virtual_key":
        if not isinstance(api_key, str) or not api_key.startswith("sk-bf-") or len(api_key) > 4096:
            raise ValueError("Bifrost requires your own sk-bf-* virtual key, not a provider or management key.")
        url = bifrost_base_url() + spec.chat_path
        headers["Authorization"] = "Bearer " + api_key
        return url, model, headers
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
