"""Tests for concurrent Discord OAuth refresh-token rotation."""
import asyncio
import time
import unittest
from unittest.mock import AsyncMock, patch

from aiohttp import web

from bot import dashboard_auth


class FakeResponse:
    status = 200

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def json(self):
        return {
            "access_token": "rotated-access",
            "refresh_token": "rotated-refresh",
            "expires_in": 3600,
        }


class FakeHttpSession:
    posts = 0

    def __init__(self, **_kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    def post(self, *_args, **_kwargs):
        type(self).posts += 1
        return FakeResponse()


class OAuthRefreshConcurrencyTests(unittest.IsolatedAsyncioTestCase):
    async def test_concurrent_requests_refresh_rotating_token_only_once(self):
        token_hash = "session-hash"
        base = {
            "token_hash": token_hash,
            "discord_user_id": 42,
            "oauth_access_ciphertext": b"old-access",
            "oauth_access_nonce": b"old-nonce",
            "oauth_refresh_ciphertext": b"old-refresh",
            "oauth_refresh_nonce": b"refresh-nonce",
            "oauth_expires_at": 0,
            "expires_at": int(time.time()) + 3600,
        }
        refreshed = {
            **base,
            "oauth_access_ciphertext": b"new-access",
            "oauth_access_nonce": b"new-access-nonce",
            "oauth_refresh_ciphertext": b"new-refresh",
            "oauth_refresh_nonce": b"new-refresh-nonce",
            "oauth_expires_at": int(time.time()) + 3600,
        }
        FakeHttpSession.posts = 0
        with (
            patch.object(dashboard_auth.db, "fetchone", new=AsyncMock(side_effect=[base, refreshed])) as fetch,
            patch.object(dashboard_auth.db, "execute", new=AsyncMock(return_value=1)) as execute,
            patch.object(dashboard_auth.vault, "decrypt", side_effect=["old-refresh-token", "rotated-access"]),
            patch.object(dashboard_auth.vault, "encrypt", return_value=(b"encrypted", b"nonce")),
            patch.object(dashboard_auth.aiohttp, "ClientSession", FakeHttpSession),
            patch.object(dashboard_auth.aiohttp, "ClientTimeout", return_value=object()),
        ):
            results = await asyncio.gather(
                dashboard_auth.oauth_access_token(base),
                dashboard_auth.oauth_access_token(base),
            )

        self.assertEqual(results, ["rotated-access", "rotated-access"])
        self.assertEqual(FakeHttpSession.posts, 1)
        self.assertEqual(fetch.await_count, 2)
        execute.assert_awaited_once()
        self.assertEqual(execute.await_args.args[1][-1], token_hash)

    async def test_expired_or_deleted_dashboard_session_cannot_refresh(self):
        session = {
            "token_hash": "expired-session",
            "discord_user_id": 42,
        }
        with patch.object(dashboard_auth.db, "fetchone", new=AsyncMock(return_value=None)):
            with self.assertRaises(web.HTTPUnauthorized) as raised:
                await dashboard_auth.oauth_access_token(session)
        self.assertEqual(raised.exception.status, 401)


if __name__ == "__main__":
    unittest.main()
