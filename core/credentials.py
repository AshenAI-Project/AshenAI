"""Encrypted multi-key storage for each user's provider connections.

Legacy user_keys rows remain supported; new credentials are stored independently
so adding a backup never overwrites an existing provider key.
"""
from __future__ import annotations

import secrets
import time

from core import db, vault

MAX_KEYS_PER_PROVIDER = 5


class CredentialDecryptionError(ValueError):
    pass


async def list_keys(
    user_id: int, provider: str, *, include_disabled: bool = False
) -> list[dict]:
    """List usable keys by default; management callers may include disabled keys."""
    enabled_filter = "" if include_disabled else " AND enabled=1"
    rows = await db.fetchall(
        f"""SELECT credential_id, ciphertext, nonce, key_version, created_at,
                   last_used, last_error, priority, enabled
            FROM provider_credentials
            WHERE user_id=? AND provider=?{enabled_filter}
            ORDER BY priority DESC, created_at DESC, credential_id""",
        (user_id, provider),
    )
    result = []
    seen = set()
    for row in rows:
        fingerprint = bytes(row["ciphertext"])
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        try:
            key = vault.decrypt(row["ciphertext"], row["nonce"], user_id, provider)
        except Exception as exc:
            raise CredentialDecryptionError(
                "A saved provider credential could not be decrypted; reconnect it before use."
            ) from exc
        result.append({
            "id": str(row["credential_id"]),
            "key": key,
            "created_at": int(row["created_at"] or 0),
            "last_used": row["last_used"],
            "last_error": row["last_error"],
            "priority": int(row["priority"] or 0),
        })

    # Legacy /setup credentials remain usable, but they have no explicit
    # priority field. Keep them after managed credentials so a user's
    # Make primary choice is never overridden by the legacy compatibility row.
    legacy = await db.fetchone(
        "SELECT ciphertext, nonce, created_at, last_used, last_error FROM user_keys WHERE user_id=? AND provider=?",
        (user_id, provider),
    )
    if legacy and bytes(legacy["ciphertext"]) not in seen:
        try:
            key = vault.decrypt(legacy["ciphertext"], legacy["nonce"], user_id, provider)
            result.append({
                "id": "legacy",
                "key": key,
                "created_at": int(legacy["created_at"] or 0),
                "last_used": legacy["last_used"],
                "last_error": legacy["last_error"],
                "priority": 0,
            })
        except Exception as exc:
            raise CredentialDecryptionError(
                "A saved provider credential could not be decrypted; reconnect it before use."
            ) from exc
    return result


async def add_key(user_id: int, provider: str, api_key: str) -> str:
    # Disabled credentials still occupy storage and count toward the per-provider cap.
    existing = await list_keys(user_id, provider, include_disabled=True)
    if any(item["key"] == api_key for item in existing):
        raise ValueError("That exact provider key is already saved.")
    rows = await db.fetchall(
        "SELECT ciphertext FROM provider_credentials WHERE user_id=? AND provider=?",
        (user_id, provider),
    )
    legacy = await db.fetchone(
        "SELECT ciphertext FROM user_keys WHERE user_id=? AND provider=?",
        (user_id, provider),
    )
    fingerprints = {bytes(row["ciphertext"]) for row in rows}
    if legacy:
        fingerprints.add(bytes(legacy["ciphertext"]))
    if len(fingerprints) >= MAX_KEYS_PER_PROVIDER:
        raise ValueError(f"You can save up to {MAX_KEYS_PER_PROVIDER} keys for this provider.")
    ciphertext, nonce = vault.encrypt(api_key, user_id, provider)
    credential_id = secrets.token_urlsafe(12)
    now = int(time.time())
    maximum = await db.fetchone(
        "SELECT COALESCE(MAX(priority),0) AS value FROM provider_credentials "
        "WHERE user_id=? AND provider=? AND enabled=1",
        (user_id, provider),
    )
    priority = int(maximum["value"] or 0) + 1
    await db.execute(
        """INSERT INTO provider_credentials(
               credential_id,user_id,provider,ciphertext,nonce,key_version,
               created_at,priority,enabled
           ) VALUES(?,?,?,?,?,?,?,?,1)""",
        (credential_id,user_id,provider,ciphertext,nonce,vault.KEY_VERSION,now,priority),
    )
    return credential_id


async def remove_key(user_id: int, provider: str, credential_id: str) -> bool:
    if credential_id == "legacy":
        return bool(await db.execute(
            "DELETE FROM user_keys WHERE user_id=? AND provider=?",
            (user_id, provider),
        ))
    if credential_id.startswith("legacy:"):
        row = await db.fetchone(
            "SELECT ciphertext FROM provider_credentials WHERE user_id=? AND provider=? AND credential_id=?",
            (user_id, provider, credential_id),
        )
        removed = await db.execute(
            "DELETE FROM provider_credentials WHERE user_id=? AND provider=? AND credential_id=?",
            (user_id, provider, credential_id),
        )
        if row:
            removed += await db.execute(
                "DELETE FROM user_keys WHERE user_id=? AND provider=? AND ciphertext=?",
                (user_id, provider, row["ciphertext"]),
            )
        return bool(removed)
    return bool(await db.execute(
        "DELETE FROM provider_credentials WHERE user_id=? AND provider=? AND credential_id=?",
        (user_id, provider, credential_id),
    ))


async def remove_provider(user_id: int, provider: str) -> int:
    removed = await db.execute(
        "DELETE FROM provider_credentials WHERE user_id=? AND provider=?",
        (user_id, provider),
    )
    removed += await db.execute(
        "DELETE FROM user_keys WHERE user_id=? AND provider=?",
        (user_id, provider),
    )
    return removed



async def get_key(user_id: int, provider: str, credential_id: str) -> dict | None:
    """Decrypt one credential owned by this user, including disabled entries."""
    if credential_id == "legacy":
        row = await db.fetchone(
            "SELECT ciphertext, nonce, created_at, last_used, last_error FROM user_keys WHERE user_id=? AND provider=?",
            (user_id, provider),
        )
        if not row:
            return None
        encrypted = row
    else:
        row = await db.fetchone(
            """SELECT ciphertext, nonce, created_at, last_used, last_error, priority, enabled
               FROM provider_credentials
               WHERE user_id=? AND provider=? AND credential_id=?""",
            (user_id, provider, credential_id),
        )
        if not row:
            return None
        encrypted = row
    try:
        key = vault.decrypt(encrypted["ciphertext"], encrypted["nonce"], user_id, provider)
    except Exception as exc:
        raise CredentialDecryptionError(
            "A saved provider credential could not be decrypted; reconnect it before use."
        ) from exc
    return {
        "id": credential_id,
        "key": key,
        "created_at": int(encrypted["created_at"] or 0),
        "last_used": encrypted["last_used"],
        "last_error": encrypted["last_error"],
        "priority": int(encrypted["priority"] or 0) if "priority" in encrypted.keys() else 0,
        "enabled": bool(encrypted["enabled"]) if "enabled" in encrypted.keys() else True,
    }


async def set_primary(user_id: int, provider: str, credential_id: str) -> bool:
    """Promote one enabled managed credential without exposing or changing its secret."""
    if credential_id == "legacy":
        return False
    selected = await db.fetchone(
        "SELECT 1 FROM provider_credentials "
        "WHERE user_id=? AND provider=? AND credential_id=? AND enabled=1",
        (user_id, provider, credential_id),
    )
    if not selected:
        return False
    maximum = await db.fetchone(
        "SELECT COALESCE(MAX(priority),0) AS value FROM provider_credentials "
        "WHERE user_id=? AND provider=? AND enabled=1",
        (user_id, provider),
    )
    priority = int(maximum["value"] or 0) + 1
    return bool(await db.execute(
        "UPDATE provider_credentials SET priority=? "
        "WHERE user_id=? AND provider=? AND credential_id=? AND enabled=1",
        (priority, user_id, provider, credential_id),
    ))


async def configure_key(
    user_id: int, provider: str, credential_id: str, *, enabled: bool, priority: int
) -> bool:
    """Update only non-secret routing metadata for one owned saved credential."""
    if credential_id == "legacy":
        return False
    return bool(await db.execute(
        """UPDATE provider_credentials SET enabled=?, priority=?
           WHERE user_id=? AND provider=? AND credential_id=?""",
        (1 if enabled else 0, int(priority), user_id, provider, credential_id),
    ))
