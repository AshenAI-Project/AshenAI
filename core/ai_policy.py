"""Per-user AI billing-mode policy. Free is the safe default; paid is opt-in."""
from __future__ import annotations

from core import db, models

FREE = "free"
PAID = "paid"


def normalize_mode(value: str | None) -> str:
    return PAID if str(value or "").strip().lower() == PAID else FREE


async def get_mode(user_id: int) -> str:
    row = await db.fetchone("SELECT value FROM meta WHERE key=?", (f"ai_billing_mode:{int(user_id)}",))
    try:
        value = row["value"] if row else None
    except (KeyError, IndexError, TypeError):
        value = None
    return normalize_mode(value)


async def set_mode(user_id: int, mode: str) -> str:
    normalized = normalize_mode(mode)
    await db.execute(
        "INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (f"ai_billing_mode:{int(user_id)}", normalized),
    )
    return normalized


def model_allowed(mode: str, provider: str, model: str) -> bool:
    """Free mode is allow-list based, never inferred from a provider name."""
    if normalize_mode(mode) == PAID:
        return True
    return models.is_free_model(provider, model)


def fallback_model(mode: str, provider: str) -> str | None:
    if normalize_mode(mode) == FREE:
        return models.default_free_model(provider)
    available = models.catalog(provider)
    return available[0] if available else None


def describe_mode(mode: str) -> str:
    return (
        "Free mode: only explicitly catalogued free routes/models and free media providers are allowed. "
        "Personal keys for paid-only providers are blocked. Groq and SambaNova are available only "
        "when the user confirms the provider's Free plan during setup. Shared operator "
        "media keys remain available only within the shared daily quota. When free capacity is exhausted, "
        "AshenAI stops instead of choosing a paid model. AshenAI cannot inspect provider billing plans."
        if normalize_mode(mode) == FREE else
        "Paid mode: configured paid models and personal media providers may be used; "
        "provider charges are your responsibility."
    )


def _free_tier_attestation_key(user_id: int, provider: str) -> str:
    return f"free_tier_attestation:{int(user_id)}:{str(provider).strip().lower()}"


async def has_free_tier_attestation(user_id: int, provider: str) -> bool:
    """Check whether this user explicitly confirmed a conditional provider Free plan."""
    if not models.free_tier_attestation(provider):
        return True
    row = await db.fetchone(
        "SELECT value FROM meta WHERE key=?",
        (_free_tier_attestation_key(user_id, provider),),
    )
    try:
        return bool(row and row["value"] == "confirmed-v1")
    except (KeyError, TypeError, IndexError):
        return False


async def set_free_tier_attestation(user_id: int, provider: str, confirmed: bool = True) -> None:
    """Persist or revoke a versioned confirmation marker; never store account details."""
    key = _free_tier_attestation_key(user_id, provider)
    if confirmed:
        if not models.free_tier_attestation(provider):
            raise ValueError("This provider does not require a conditional Free-tier confirmation.")
        await db.execute(
            "INSERT INTO meta(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, "confirmed-v1"),
        )
    else:
        # Revocation must remain possible even after provider policy changes.
        await db.execute("DELETE FROM meta WHERE key=?", (key,))


async def provider_allowed(user_id: int, mode: str, provider: str, model: str) -> bool:
    """Apply the model allow-list and the user's conditional Free-tier attestation."""
    if not model_allowed(mode, provider, model):
        return False
    if normalize_mode(mode) == FREE and models.free_tier_attestation(provider):
        return await has_free_tier_attestation(user_id, provider)
    return True


def _paid_model_consent_key(user_id: int, provider: str, model: str) -> str:
    """Stable, provider/model-scoped key; values never contain credentials."""
    provider_id = str(provider or "").strip().lower()
    model_id = str(model or "").strip()
    if not provider_id or not model_id or len(provider_id) > 128 or len(model_id) > 256:
        raise ValueError("A valid provider and model are required.")
    return f"ai_paid_model_consent:v1:{int(user_id)}:{provider_id}:{model_id}"


async def has_paid_model_consent(user_id: int, provider: str, model: str) -> bool:
    """Check consent for exactly one paid/unverified provider-model pair."""
    row = await db.fetchone(
        "SELECT value FROM meta WHERE key=?",
        (_paid_model_consent_key(user_id, provider, model),),
    )
    try:
        return bool(row and row["value"] == "confirmed-v1")
    except (KeyError, TypeError, IndexError):
        return False


async def set_paid_model_consent(
    user_id: int, provider: str, model: str, confirmed: bool = True
) -> None:
    """Grant or revoke paid-use consent for one exact provider/model pair."""
    key = _paid_model_consent_key(user_id, provider, model)
    if confirmed:
        await db.execute(
            "INSERT INTO meta(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, "confirmed-v1"),
        )
    else:
        await db.execute("DELETE FROM meta WHERE key=?", (key,))


async def model_allowed_for_user(user_id: int, provider: str, model: str) -> bool:
    """Billing gate for automatic routing: verified free or exact paid consent.

    Conditional-Free providers additionally require their existing per-user tier
    attestation. Unknown models are never auto-enrolled.
    """
    label = models.billing_label(provider, model)
    if label == "FREE":
        return True
    if label == "CONDITIONAL FREE" and models.free_tier_attestation(provider):
        if await has_free_tier_attestation(user_id, provider):
            return True
        # A user whose account is on a billable tier may still use this model
        # after explicitly authorizing charges for the exact provider/model.
        return await has_paid_model_consent(user_id, provider, model)
    return await has_paid_model_consent(user_id, provider, model)


def _paid_media_consent_key(user_id: int, service: str, provider: str) -> str:
    service_id = str(service or "").strip().lower()
    provider_id = str(provider or "").strip().lower()
    if service_id not in ("image", "voice") or not provider_id or len(provider_id) > 128:
        raise ValueError("A valid media service and provider are required.")
    return f"ai_paid_media_consent:v1:{int(user_id)}:{service_id}:{provider_id}"


async def has_paid_media_consent(user_id: int, service: str, provider: str) -> bool:
    row = await db.fetchone(
        "SELECT value FROM meta WHERE key=?",
        (_paid_media_consent_key(user_id, service, provider),),
    )
    try:
        return bool(row and row["value"] == "confirmed-v1")
    except (KeyError, TypeError, IndexError):
        return False


async def set_paid_media_consent(
    user_id: int, service: str, provider: str, confirmed: bool = True
) -> None:
    key = _paid_media_consent_key(user_id, service, provider)
    if confirmed:
        await db.execute(
            "INSERT INTO meta(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, "confirmed-v1"),
        )
    else:
        await db.execute("DELETE FROM meta WHERE key=?", (key,))



async def media_provider_allowed_for_user(user_id: int, service: str, provider: str) -> bool:
    """Allow verified no-charge media routes or an exact per-user provider consent."""
    from core import providers
    media_catalog = providers.catalog
    if media_catalog.media_provider_available(service, provider, FREE):
        return True
    return await has_paid_media_consent(user_id, service, provider)


def media_billing_label(service: str, provider: str) -> str:
    """Conservative billing label for a personal media provider."""
    from core import providers
    media_catalog = providers.catalog
    return "FREE" if media_catalog.media_provider_available(service, provider, FREE) else "PAID / PLAN-DEPENDENT"
