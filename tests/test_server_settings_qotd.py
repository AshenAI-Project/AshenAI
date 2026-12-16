"""Tests for safe QOTD channel selection in My Servers."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiohttp import web

from bot import server_api


class FakeTextChannel:
    def __init__(self, channel_id):
        self.id = channel_id


class FakeGuild:
    id = 99

    def get_channel(self, channel_id):
        return {123: FakeTextChannel(123), 456: SimpleNamespace(id=456)}.get(channel_id)


class FakeRequest:
    match_info = {"guild_id": "99"}
    headers = {"X-CSRF-Token": "csrf"}

    def __init__(self, payload):
        self.payload = payload

    async def json(self):
        return self.payload


class ServerQotdSettingsTests(unittest.IsolatedAsyncioTestCase):
    async def test_saves_qotd_channel_from_the_selected_guild(self):
        request = FakeRequest({"qotdChannelId": "123"})
        with patch.object(server_api, "_write_guild", new=AsyncMock(return_value=(
            {"discord_user_id": "42", "csrf_token": "csrf"}, FakeGuild()
        ))), patch.object(server_api.discord, "TextChannel", FakeTextChannel), \
             patch.object(server_api.db, "execute", new=AsyncMock(return_value=1)) as execute:
            response = await server_api.update_settings(request)
        self.assertEqual(json.loads(response.text)["serverId"], "99")
        self.assertEqual(execute.await_args_list[1].args[1], (123, 99))

    async def test_rejects_non_text_channel(self):
        request = FakeRequest({"qotdChannelId": "456"})
        with patch.object(server_api, "_write_guild", new=AsyncMock(return_value=(
            {"discord_user_id": "42", "csrf_token": "csrf"}, FakeGuild()
        ))), patch.object(server_api.discord, "TextChannel", FakeTextChannel), \
             patch.object(server_api.db, "execute", new=AsyncMock()) as execute:
            with self.assertRaises(web.HTTPBadRequest):
                await server_api.update_settings(request)
        execute.assert_not_awaited()

    async def test_rejects_channel_outside_selected_guild(self):
        request = FakeRequest({"qotdChannelId": "999"})
        with patch.object(server_api, "_write_guild", new=AsyncMock(return_value=(
            {"discord_user_id": "42", "csrf_token": "csrf"}, FakeGuild()
        ))), patch.object(server_api.discord, "TextChannel", FakeTextChannel), \
             patch.object(server_api.db, "execute", new=AsyncMock()) as execute:
            with self.assertRaises(web.HTTPBadRequest):
                await server_api.update_settings(request)
        execute.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
