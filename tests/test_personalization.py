"""Regression tests for personalization settings and prompt application."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot import chat, profile_center, style_cog


class PersonalizationCenterTests(unittest.TestCase):
    def test_center_registers_private_navigation(self):
        names = {command.name for command in profile_center.PersonalizationCenterCog.__cog_app_commands__}
        self.assertIn("personalize", names)
        self.assertEqual(
            {option.value for option in profile_center.PersonalizationSectionSelect().options},
            {"profiles", "personality", "style", "language"},
        )
        self.assertIn("/profile create", profile_center.personalization_embed("profiles").description)
        self.assertIn("/language", profile_center.personalization_embed("language").description)


class PreferenceCommandTests(unittest.IsolatedAsyncioTestCase):
    async def test_style_persists_reply_length(self):
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=123),
            response=SimpleNamespace(send_message=AsyncMock()),
        )
        with patch.object(style_cog.db, "execute", new=AsyncMock()) as execute:
            await style_cog.StyleCog.style_cmd.callback(
                style_cog.StyleCog(SimpleNamespace()),
                interaction,
                SimpleNamespace(value="detailed"),
            )
        self.assertIn("reply_length", execute.await_args.args[0])
        self.assertEqual(execute.await_args.args[1][:2], (123, "detailed"))
        self.assertTrue(interaction.response.send_message.await_args.kwargs["ephemeral"])

    async def test_language_persists_reply_language(self):
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=456),
            response=SimpleNamespace(send_message=AsyncMock()),
        )
        with patch.object(style_cog.db, "execute", new=AsyncMock()) as execute:
            await style_cog.StyleCog.language_cmd.callback(
                style_cog.StyleCog(SimpleNamespace()), interaction, "Filipino"
            )
        self.assertIn("reply_language", execute.await_args.args[0])
        self.assertEqual(execute.await_args.args[1][:2], (456, "Filipino"))

    async def test_language_rejects_invalid_input(self):
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=456),
            response=SimpleNamespace(send_message=AsyncMock()),
        )
        with patch.object(style_cog.db, "execute", new=AsyncMock()) as execute:
            await style_cog.StyleCog.language_cmd.callback(
                style_cog.StyleCog(SimpleNamespace()), interaction, "bad\\nvalue"
            )
        execute.assert_not_awaited()
        self.assertTrue(interaction.response.send_message.await_args.kwargs["ephemeral"])

    async def test_server_custom_prompt_is_appended_without_breaking_preferences(self):
        async def fetchone(sql, params):
            if "channel_personas" in sql:
                return None
            if "personality_custom" in sql:
                return {"personality_custom": None}
            if "default_personality" in sql:
                return {"default_personality": "friendly"}
            if "SELECT system_prompt" in sql:
                return {"system_prompt": "Follow this server's formatting rules."}
            if "guild_lore" in sql:
                return {"text": "The server is about astronomy."}
            if "reply_length" in sql:
                return {"reply_length": "short", "reply_language": "Filipino"}
            return None

        bot = SimpleNamespace(
            get_channel=lambda _channel: SimpleNamespace(guild_id=987)
        )
        with patch.object(chat.db, "fetchone", new=AsyncMock(side_effect=fetchone)):
            prompt, has_lore = await chat.build_system(
                bot, 123, "ch:456", {"system": "base personality"}
            )
        self.assertTrue(has_lore)
        self.assertIn("Follow this server's formatting rules.", prompt)
        self.assertIn("The server is about astronomy.", prompt)
        self.assertIn("concise", prompt)
        self.assertIn("Filipino", prompt)
        self.assertIn("\\n\\nServer instructions", prompt)
        self.assertNotIn("\\\\n", prompt)

    async def test_preferences_are_applied_to_direct_message_prompt(self):
        async def fetchone(sql, params):
            if "reply_length" in sql:
                return {"reply_length": "short", "reply_language": "Filipino"}
            return None

        with patch.object(chat.db, "fetchone", new=AsyncMock(side_effect=fetchone)):
            prompt, has_lore = await chat.build_system(
                SimpleNamespace(get_channel=lambda _channel: None),
                123,
                "dm:123",
                {"system": "base personality"},
            )
        self.assertFalse(has_lore)
        self.assertIn("concise", prompt)
        self.assertIn("Filipino", prompt)


if __name__ == "__main__":
    unittest.main()
