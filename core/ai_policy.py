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
        "when the user confirms the provider's no-payment-method Free tier during setup. Shared operator "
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
    """Persist only a versioned confirmation marker; never store provider account details."""
    if not models.free_tier_attestation(provider):
        raise ValueError("This provider does not require a conditional Free-tier confirmation.")
    key = _free_tier_attestation_key(user_id, provider)
    if confirmed:
        await db.execute(
            "INSERT INTO meta(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, "confirmed-v1"),
        )
    else:
        await db.execute("DELETE FROM meta WHERE key=?", (key,))


async def provider_allowed(user_id: int, mode: str, provider: str, model: str) -> bool:
    """Apply the model allow-list and the user's conditional Free-tier attestation."""
    if not model_allowed(mode, provider, model):
        return False
    if normalize_mode(mode) == FREE and models.free_tier_attestation(provider):
        return await has_free_tier_attestation(user_id, provider)
    return True
