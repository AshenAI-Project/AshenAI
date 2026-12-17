"""Pure helpers that decide which direct provider endpoint handles a request."""

import re
from urllib.parse import unquote


class RouteError(Exception):
    """The message is safe to show to users."""


def target(provider, model, api_key, *, compat, starter_url):
    """Resolve a provider URL without relying on an external gateway."""
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    if provider == "starter":
        if not starter_url:
            raise RouteError("The starter service is not set up. Add your own key with /setup.")
        return f"{starter_url}/v1/chat/completions", model, headers
    base = compat.get(provider)
    if not base:
        raise RouteError("This provider does not have a supported direct API adapter.")
    return f"{base}/chat/completions", model, headers


_SAFE = re.compile(r"[^A-Za-z0-9._:/\- ]")


def clean_via(value, limit=60):
    """Make the 'served by' header safe to show: decode, strip odd characters, shorten."""
    text = _SAFE.sub("", unquote(str(value or ""))).strip()
    return text[:limit]
