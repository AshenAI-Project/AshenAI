"""Validation tests for server-specific channel personas."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from aiohttp import web

from bot import server_api


class FakeTextChannel:
    def __init__(self, channel_id):
        self.id = channel_id


class FakeGuild:
    def __init__(self):
        self.channels = {123: FakeTextChannel(123), 456: SimpleNamespace(id=456)}

    def get_channel(self, channel_id):
        return self.channels.get(channel_id)


class ChannelPersonaValidationTests(unittest.TestCase):
    def test_accepts_personas_only_for_text_channels_in_this_guild(self):
        guild = FakeGuild()
        with patch.object(server_api.discord, "TextChannel", FakeTextChannel):
            result = server_api._validate_channel_personas(
                guild, [{"channelId": "123", "text": "Keep this channel focused on study."}]
            )
        self.assertEqual(result, {123: "Keep this channel focused on study."})

    def test_rejects_non_text_channels_and_unknown_ids(self):
        guild = FakeGuild()
        with patch.object(server_api.discord, "TextChannel", FakeTextChannel):
            for channel_id in ("456", "999"):
                with self.subTest(channel_id=channel_id):
                    with self.assertRaises(web.HTTPBadRequest):
                        server_api._validate_channel_personas(
                            guild, [{"channelId": channel_id, "text": "Persona"}]
                        )

    def test_rejects_duplicate_channels_and_oversized_prompts(self):
        guild = FakeGuild()
        with patch.object(server_api.discord, "TextChannel", FakeTextChannel):
            with self.assertRaises(web.HTTPBadRequest):
                server_api._validate_channel_personas(
                    guild,
                    [{"channelId": "123", "text": "One"}, {"channelId": "123", "text": "Two"}],
                )
            with self.assertRaises(web.HTTPBadRequest):
                server_api._validate_channel_personas(
                    guild, [{"channelId": "123", "text": "x" * 1501}]
                )


if __name__ == "__main__":
    unittest.main()
