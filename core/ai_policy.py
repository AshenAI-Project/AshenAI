"""Exact provider/model and media consent policy for personal credentials."""
from __future__ import annotations

from core import db, models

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


def _paid_auto_failover_key(user_id: int) -> str:
    return f"ai_paid_auto_failover:v1:{int(user_id)}"


async def has_paid_auto_failover(user_id: int) -> bool:
    """Return whether this user explicitly enabled paid automatic failover."""
    row = await db.fetchone(
        "SELECT value FROM meta WHERE key=?", (_paid_auto_failover_key(user_id),)
    )
    try:
        return bool(row and row["value"] == "enabled-v1")
    except (KeyError, TypeError, IndexError):
        return False


async def set_paid_auto_failover(user_id: int, enabled: bool) -> None:
    """Enable or revoke paid fallback; disabled by default and per Discord user."""
    key = _paid_auto_failover_key(user_id)
    if enabled:
        await db.execute(
            "INSERT INTO meta(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, "enabled-v1"),
        )
    else:
        await db.execute("DELETE FROM meta WHERE key=?", (key,))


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
    if media_catalog.media_provider_available(service, provider, "free"):
        return True
    return await has_paid_media_consent(user_id, service, provider)


def media_billing_label(service: str, provider: str) -> str:
    """Conservative billing label for a personal media provider."""
    from core import providers
    media_catalog = providers.catalog
    return "FREE" if media_catalog.media_provider_available(service, provider, "free") else "PAID / PLAN-DEPENDENT"
