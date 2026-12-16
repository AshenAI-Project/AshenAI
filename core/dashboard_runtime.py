"""Strict personal-BYOK dashboard runtime.

This module intentionally has no global-key fallback. It never reads
OPENROUTER_API_KEY, STARTER_KEY or BIFROST_VIRTUAL_KEY.
"""
from __future__ import annotations

import os
import aiohttp

from core import config
from core.gateway import OPENAI_COMPAT, ANTHROPIC_URL, GatewayError


class DashboardProviderError(ValueError):
    pass


def _request_target(provider: str, model: str, api_key: str):
    if provider not in (*OPENAI_COMPAT.keys(), "anthropic"):
        raise DashboardProviderError("This provider is not supported for dashboard BYOK.")
    headers = {"Content-Type": "application/json"}
    if provider == "anthropic":
        if config.BIFROST_URL:
            virtual_key = os.getenv("DASHBOARD_BIFROST_VIRTUAL_KEY", "").strip()
            if not virtual_key:
                raise DashboardProviderError("Dashboard Bifrost is not configured. Add DASHBOARD_BIFROST_VIRTUAL_KEY.")
            return (
                f"{config.BIFROST_URL.rstrip('/')}/v1/messages",
                {**headers, "x-api-key": api_key, "anthropic-version": "2023-06-01",
                 "x-bf-direct-key": "true", "x-bf-vk": virtual_key},
                {"model": model, "max_tokens": 1, "messages": [{"role": "user", "content": "Reply OK."}]},
            )
        return (
            ANTHROPIC_URL,
            {**headers, "x-api-key": api_key, "anthropic-version": "2023-06-01"},
            {"model": model, "max_tokens": 1, "messages": [{"role": "user", "content": "Reply OK."}]},
        )
    if config.BIFROST_URL:
        virtual_key = os.getenv("DASHBOARD_BIFROST_VIRTUAL_KEY", "").strip()
        if not virtual_key:
            raise DashboardProviderError("Dashboard Bifrost is not configured. Add DASHBOARD_BIFROST_VIRTUAL_KEY.")
        return (
            f"{config.BIFROST_URL.rstrip('/')}/v1/chat/completions",
            {**headers, "Authorization": f"Bearer {api_key}", "x-bf-direct-key": "true", "x-bf-vk": virtual_key},
            {"model": f"{provider}/{model}", "messages": [{"role": "user", "content": "Reply OK."}], "max_tokens": 1},
        )
    return (
        f"{OPENAI_COMPAT[provider]}/chat/completions",
        {**headers, "Authorization": f"Bearer {api_key}"},
        {"model": model, "messages": [{"role": "user", "content": "Reply OK."}], "max_tokens": 1},
    )


async def test_personal_key(session: aiohttp.ClientSession, provider: str, model: str, api_key: str) -> None:
    """Test exactly the supplied personal credential; never resolve another key."""
    if not isinstance(api_key, str) or not 8 <= len(api_key) <= 4096:
        raise DashboardProviderError("Enter a valid provider API key.")
    if not isinstance(model, str) or not model.strip() or len(model) > 160:
        raise DashboardProviderError("Enter a model name.")
    url, headers, payload = _request_target(provider, model.strip(), api_key)
    timeout = aiohttp.ClientTimeout(total=20)
    try:
        async with session.post(url, headers=headers, json=payload, timeout=timeout) as response:
            if response.status in (200, 201):
                return
            if response.status in (401, 403):
                raise DashboardProviderError("The provider rejected this API key.")
            if response.status == 402:
                raise DashboardProviderError("The provider account requires credits or billing.")
            if response.status == 404:
                raise DashboardProviderError("The model was not found for this provider.")
            if response.status == 429:
                raise DashboardProviderError("The provider rate limit was reached. Try again later.")
            raise DashboardProviderError(f"Provider connection test failed (HTTP {response.status}).")
    except aiohttp.ClientError as exc:
        raise DashboardProviderError("Could not reach the selected provider.") from exc
