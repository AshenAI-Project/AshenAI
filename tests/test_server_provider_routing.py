"""Server-scoped Discord provider routing must enforce explicit credential boundaries."""
import os
import unittest
from unittest.mock import AsyncMock, patch

from bot import chat


class ServerProviderRoutingTests(unittest.IsolatedAsyncioTestCase):
    async def _server_row(self, *, personal=False, global_free=False):
        return {
            "ai_provider": "openai",
            "ai_model": "gpt-4o-mini",
            "ai_owner_id": 111,
            "allow_personal_fallback": int(personal),
            "allow_global_free": int(global_free),
        }

    async def test_server_owner_personal_key_has_priority(self):
        server = await self._server_row(personal=True, global_free=True)
        user = {"personality": "friendly", "custom_prompt": None}

        async def fetchone(sql, params=()):
            return server if "FROM guild_settings" in sql else user

        with patch.object(chat.db, "fetchone", AsyncMock(side_effect=fetchone)), \
             patch.object(chat.db, "fetchall", AsyncMock(return_value=[])), \
             patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)), \
             patch.object(chat, "load_key", AsyncMock(return_value="server-owner-key")) as load_key, \
             patch("core.gateway.resolve_provider", AsyncMock(side_effect=AssertionError("member provider must not win"))):
            setup = await chat.load_setup(222, 333)

        self.assertEqual(setup["provider"], "openai")
        self.assertEqual(setup["model"], "gpt-4o-mini")
        self.assertEqual(setup["key"], "server-owner-key")
        load_key.assert_awaited_once_with(111, "openai")

    async def test_missing_server_key_fails_closed_without_explicit_fallback(self):
        server = await self._server_row()
        with patch.object(chat.db, "fetchone", AsyncMock(return_value=server)), \
             patch.object(chat, "load_key", AsyncMock(side_effect=chat.UserError("missing"))), \
             patch("core.gateway.resolve_provider", AsyncMock(side_effect=AssertionError("must not fall back"))):
            with self.assertRaises(chat.UserError):
                await chat.load_setup(222, 333)

    async def test_personal_fallback_is_used_only_when_enabled(self):
        server = await self._server_row(personal=True)
        user = {"personality": "friendly", "custom_prompt": None}

        async def fetchone(sql, params=()):
            return server if "FROM guild_settings" in sql else user

        with patch.object(chat.db, "fetchone", AsyncMock(side_effect=fetchone)), \
             patch.object(chat.db, "fetchall", AsyncMock(return_value=[])), \
             patch("core.ai_policy.model_allowed_for_user", new=AsyncMock(return_value=True)), \
             patch.object(chat, "load_key", AsyncMock(side_effect=[chat.UserError("missing"), "member-key"])), \
             patch("core.gateway.resolve_provider", AsyncMock(return_value=("groq", "llama-3.3-70b"))):
            setup = await chat.load_setup(222, 333)

        self.assertEqual(setup["provider"], "groq")
        self.assertEqual(setup["key"], "member-key")

    async def test_global_free_route_requires_explicit_server_opt_in(self):
        server = await self._server_row(global_free=True)
        user = {"personality": "friendly", "custom_prompt": None}

        async def fetchone(sql, params=()):
            return server if "FROM guild_settings" in sql else user

        with patch.object(chat.db, "fetchone", AsyncMock(side_effect=fetchone)), \
             patch.object(chat.db, "fetchall", AsyncMock(return_value=[])), \
             patch.object(chat, "load_key", AsyncMock(side_effect=chat.UserError("missing"))), \
             patch.dict(os.environ, {"OPENROUTER_API_KEY": "global-free-key"}):
            setup = await chat.load_setup(222, 333)

        self.assertEqual(setup["provider"], "openrouter")
        self.assertEqual(setup["model"], "openrouter/free")
        self.assertEqual(setup["key"], "global-free-key")
        self.assertEqual(setup["request_source"], "global_free")


if __name__ == "__main__":
    unittest.main()
