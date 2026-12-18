"""OAuth connection should auto-select OpenRouter free mode with the user's key."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot import chat
from bot.commands import AshenCog


class OAuthAutoSetupTests(unittest.TestCase):
    def test_free_model_prefers_the_oauth_key_over_the_global_key(self):
        async def fake_fetchone(sql, params=()):
            if "openrouter_oauth:" in str(params):
                return {"value": "123"}
            return None  # no personality row

        with (
            patch(
                "core.gateway.resolve_provider",
                AsyncMock(return_value=("openrouter", "openrouter/free")),
            ),
            patch.object(
                chat, "load_oauth_key", AsyncMock(return_value="sk-or-oauth-key")
            ),
            patch.object(chat.db, "fetchone", fake_fetchone),
            patch.object(chat.db, "fetchall", AsyncMock(return_value=[])),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-or-global-key"}),
        ):
            setup = asyncio.run(chat.load_setup(42))
        self.assertEqual(setup["provider"], "openrouter")
        self.assertEqual(setup["model"], "openrouter/free")
        self.assertEqual(setup["key"], "sk-or-oauth-key")

    def test_oauth_key_is_loaded_even_without_local_marker(self):
        async def fake_fetchone(sql, params=()):
            return None

        with (
            patch(
                "core.gateway.resolve_provider",
                AsyncMock(return_value=("openrouter", "openrouter/free")),
            ),
            patch.object(
                chat, "load_oauth_key", AsyncMock(return_value="sk-or-oauth-key")
            ) as load_oauth_key,
            patch.object(chat.db, "fetchone", fake_fetchone),
            patch.object(chat.db, "fetchall", AsyncMock(return_value=[])),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-or-global-key"}),
        ):
            setup = asyncio.run(chat.load_setup(42))

        load_oauth_key.assert_awaited_once_with(42)
        self.assertEqual(setup["key"], "sk-or-oauth-key")

    def test_global_free_mode_falls_back_when_no_oauth_credential_exists(self):
        async def fake_fetchone(sql, params=()):
            return None

        with (
            patch(
                "core.gateway.resolve_provider",
                AsyncMock(return_value=("openrouter", "openrouter/free")),
            ),
            patch.object(chat, "load_oauth_key", AsyncMock(return_value=None)),
            patch.object(chat.db, "fetchone", fake_fetchone),
            patch.object(chat.db, "fetchall", AsyncMock(return_value=[])),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-or-global-key"}),
        ):
            setup = asyncio.run(chat.load_setup(42))

        self.assertEqual(setup["key"], "sk-or-global-key")

    def test_free_model_uses_users_saved_openrouter_byok_before_global_key(self):
        async def fake_fetchone(sql, params=()):
            if "user_keys" in sql:
                return {"1": 1}
            return None

        with (
            patch(
                "core.gateway.resolve_provider",
                AsyncMock(return_value=("openrouter", "openrouter/free")),
            ),
            patch.object(chat, "load_oauth_key", AsyncMock(return_value=None)),
            patch.object(chat, "load_key", AsyncMock(return_value="sk-or-personal")),
            patch.object(chat.db, "fetchone", fake_fetchone),
            patch.object(chat.db, "fetchall", AsyncMock(return_value=[])),
            patch.dict("os.environ", {"OPENROUTER_API_KEY": "sk-or-global"}),
        ):
            setup = asyncio.run(chat.load_setup(42))

        self.assertEqual(setup["key"], "sk-or-personal")

    def test_oauth_connection_selects_openrouter_free_mode(self):
        with patch.object(chat.db, "execute", AsyncMock()) as execute:
            asyncio.run(chat.mark_oauth_connected(42))
        calls = [c.args for c in execute.await_args_list]
        self.assertTrue(
            any("openrouter_oauth:42" in str(params) for _, params in calls)
        )
        self.assertTrue(
            any(
                "DO UPDATE SET" in str(sql)
                and "'openrouter'" in str(sql)
                and "'openrouter/free'" in str(sql)
                for sql, _ in calls
            )
        )

    def test_existing_oauth_connection_migrates_to_free_mode_once(self):
        async def fake_fetchone(sql, params=()):
            if "openrouter_oauth_auto:" in str(params):
                return None
            if "openrouter_oauth:" in str(params):
                return {"value": "123"}
            return None

        with (
            patch(
                "core.gateway.resolve_provider",
                AsyncMock(return_value=("gemini", "gemini-2.0-flash")),
            ),
            patch.object(
                chat, "load_oauth_key", AsyncMock(return_value="sk-or-existing")
            ) as load_key,
            patch.object(chat.db, "fetchone", fake_fetchone),
            patch.object(chat.db, "fetchall", AsyncMock(return_value=[])),
            patch.object(chat.db, "execute", AsyncMock()) as execute,
        ):
            setup = asyncio.run(chat.load_setup(42))

        self.assertEqual(setup["provider"], "openrouter")
        self.assertEqual(setup["model"], "openrouter/free")
        self.assertEqual(setup["key"], "sk-or-existing")
        load_key.assert_awaited_once()
        self.assertTrue(
            any(
                "openrouter_oauth_auto:42" in str(params)
                for _, params in (c.args for c in execute.await_args_list)
            )
        )


class ProviderCommandOAuthTests(unittest.TestCase):
    def _interaction(self):
        send = AsyncMock()
        return SimpleNamespace(
            user=SimpleNamespace(id=42),
            response=SimpleNamespace(defer=AsyncMock(), send_message=AsyncMock()),
            followup=SimpleNamespace(send=send),
        ), send

    def test_provider_recognizes_connected_oauth_key_and_sets_free_model(self):
        interaction, send = self._interaction()
        cog = object.__new__(AshenCog)
        cog.bot = object()
        choice = SimpleNamespace(value="openrouter")

        with (
            patch("bot.commands.db.execute", AsyncMock()) as execute,
            patch("bot.commands.db.fetchone", AsyncMock(return_value=None)),
            patch.object(
                chat, "load_oauth_key", AsyncMock(return_value="sk-or-oauth-key")
            ),
        ):
            asyncio.run(AshenCog.provider_cmd.callback(cog, interaction, choice))

        message = send.await_args.args[0]
        self.assertIn("OAuth key is ready", message)
        self.assertNotIn("You have no key", message)
        self.assertIn("openrouter/free", message)
        self.assertTrue(
            any(
                params[1:3] == ("openrouter", "openrouter/free")
                for _, params in (c.args for c in execute.await_args_list)
            )
        )

    def test_provider_shows_gateway_error_when_oauth_lookup_fails(self):
        interaction, send = self._interaction()
        cog = object.__new__(AshenCog)
        choice = SimpleNamespace(value="openrouter")

        with (
            patch("bot.commands.db.execute", AsyncMock()),
            patch("bot.commands.db.fetchone", AsyncMock(return_value=None)),
            patch.object(
                chat,
                "load_oauth_key",
                AsyncMock(side_effect=chat.UserError("gateway unavailable")),
            ),
        ):
            asyncio.run(AshenCog.provider_cmd.callback(cog, interaction, choice))

        message = send.await_args.args[0]
        self.assertIn("gateway unavailable", message)
        self.assertNotIn("You have no key", message)


class OAuthDisconnectIsolationTests(unittest.IsolatedAsyncioTestCase):
    async def test_disconnect_without_explicit_oauth_marker_preserves_legacy_byok(self):
        with (
            patch.object(chat.db, "fetchone", new=AsyncMock(return_value=None)),
            patch.object(chat.db, "execute", new=AsyncMock()) as execute,
            patch.object(chat.credentials, "list_keys", new=AsyncMock()) as list_keys,
        ):
            removed = await chat.delete_oauth_key(42)
        self.assertFalse(removed)
        execute.assert_not_awaited()
        list_keys.assert_not_awaited()

    async def test_disconnect_removes_only_legacy_oauth_key_and_preserves_managed_byok(self):
        with (
            patch.object(chat.db, "fetchone", new=AsyncMock(return_value={"1": 1})),
            patch.object(chat.db, "execute", new=AsyncMock(return_value=1)) as execute,
            patch.object(chat.credentials, "list_keys", new=AsyncMock(return_value=[
                {"id": "managed-key", "key": "separate-byok"},
            ])),
        ):
            removed = await chat.delete_oauth_key(42)
        self.assertTrue(removed)
        statements = [call.args[0] for call in execute.await_args_list]
        self.assertTrue(any("DELETE FROM user_keys" in sql for sql in statements))
        self.assertFalse(any("DELETE FROM provider_credentials" in sql for sql in statements))
        self.assertFalse(any("UPDATE users SET provider=NULL" in sql for sql in statements))

    async def test_disconnect_clears_provider_only_when_no_openrouter_keys_remain(self):
        with (
            patch.object(chat.db, "fetchone", new=AsyncMock(side_effect=[{"1": 1}, None])),
            patch.object(chat.db, "execute", new=AsyncMock(return_value=1)) as execute,
            patch.object(chat.credentials, "list_keys", new=AsyncMock(return_value=[])),
        ):
            removed = await chat.delete_oauth_key(42)
        self.assertTrue(removed)
        self.assertTrue(any(
            "UPDATE users SET provider=NULL,model=NULL" in call.args[0]
            for call in execute.await_args_list
        ))

    async def test_oauth_marker_requires_explicit_meta_and_legacy_credential(self):
        with patch.object(chat.db, "fetchone", new=AsyncMock(side_effect=[
            None,
        ])) as fetch:
            self.assertFalse(await chat.has_oauth_marker(42))
        fetch.assert_awaited_once()

        with patch.object(chat.db, "fetchone", new=AsyncMock(side_effect=[
            {"1": 1}, None,
        ])) as fetch:
            self.assertFalse(await chat.has_oauth_marker(42))
        self.assertEqual(fetch.await_count, 2)

        with patch.object(chat.db, "fetchone", new=AsyncMock(side_effect=[
            {"1": 1}, {"1": 1},
        ])) as fetch:
            self.assertTrue(await chat.has_oauth_marker(42))
        self.assertEqual(fetch.await_count, 2)
