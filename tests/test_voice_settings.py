"""Regression tests for Great Sage per-user settings and Imagine art direction."""
import unittest
from unittest.mock import AsyncMock, patch

from bot import voice
from core import media
from core.providers.universal import VoiceRequest


class GreatSageIdentityTests(unittest.IsolatedAsyncioTestCase):
    async def test_great_sage_is_the_default_identity_when_no_override_exists(self):
        from types import SimpleNamespace
        from bot import chat
        from core import personalities

        with patch.object(chat.db, "fetchone", new=AsyncMock(return_value=None)):
            system, has_lore = await chat.build_system(
                SimpleNamespace(get_channel=lambda _channel_id: None),
                123,
                "",
                {"system": ""},
            )
        self.assertIn("You are Great Sage", system)
        self.assertFalse(has_lore)
        self.assertIn("great_sage", personalities.PRESETS)

class GreatSageSettingsTests(unittest.IsolatedAsyncioTestCase):
    async def test_default_speed_is_one_x(self):
        with patch.object(voice.db, "fetchone", new=AsyncMock(return_value=None)):
            self.assertEqual(await voice.get_voice_speed(123), 1.0)

    async def test_unavailable_preference_store_uses_default_speed(self):
        with patch.object(
            voice.db, "fetchone", new=AsyncMock(side_effect=RuntimeError("database unavailable"))
        ):
            self.assertEqual(await voice.get_voice_speed(123), 1.0)

    async def test_saved_speed_is_scoped_to_the_user_and_validated(self):
        async def fetchone(_sql, params):
            self.assertEqual(params, ("great_sage_speed:123",))
            return {"value": "0.85"}

        with patch.object(voice.db, "fetchone", new=AsyncMock(side_effect=fetchone)):
            self.assertEqual(await voice.get_voice_speed(123), 0.85)

        with patch.object(
            voice.db, "fetchone", new=AsyncMock(return_value={"value": "9.0"})
        ):
            self.assertEqual(await voice.get_voice_speed(123), 1.0)

    def test_settings_view_offers_only_supported_speed_choices(self):
        view = voice.VoiceSettingsView(123, 1.0)
        select = next(item for item in view.children if isinstance(item, voice.VoiceSpeedSelect))
        self.assertEqual(
            {option.value for option in select.options},
            {"0.75", "0.85", "1.00", "1.15", "1.25"},
        )

    def test_voice_request_defaults_to_neutral_speed(self):
        request = VoiceRequest(model="flux-cliff-en", credential="key", text="Hello")
        self.assertEqual(request.speed, 1.0)


class ImaginePromptTests(unittest.TestCase):
    def test_default_prompt_is_preserved_except_whitespace_normalization(self):
        self.assertEqual(
            media.compose_image_prompt("  a quiet forest\n at dawn  "),
            "a quiet forest at dawn",
        )

    def test_selected_style_adds_art_direction_without_discarding_scene(self):
        result = media.compose_image_prompt("A blue dragon above a city", "anime")
        self.assertIn("anime illustration style", result)
        self.assertIn("A blue dragon above a city", result)

    def test_unknown_style_does_not_inject_unverified_prompt_text(self):
        self.assertEqual(media.compose_image_prompt("A lighthouse", "unsupported"), "A lighthouse")


if __name__ == "__main__":
    unittest.main()
