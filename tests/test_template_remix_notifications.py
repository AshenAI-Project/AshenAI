"""Tests for community remix attribution and creator notifications."""
import json
import unittest
from unittest.mock import AsyncMock, patch

from bot import template_api


class FakeRequest:
    def __init__(self, payload=None, notification_id="4"):
        self.match_info = {"notification_id": notification_id}
        self.payload = payload or {}

    async def json(self):
        return self.payload


class TemplateRemixNotificationTests(unittest.IsolatedAsyncioTestCase):
    async def test_remix_records_source_and_notifies_original_creator(self):
        request = FakeRequest({
            "template": {
                "schemaVersion": 1,
                "metadata": {"name": "Remix", "description": "", "category": "community", "tags": []},
                "server": {"roles": [], "channels": []},
                "ai": {"personality": "friendly", "systemPrompt": "", "lore": "", "channelPersonas": {}, "features": {}, "provider": "", "model": ""},
            },
            "remixOf": "source123",
        })
        with patch.object(template_api, "_write_session", new=AsyncMock(return_value={"discord_user_id": "22"})), \
             patch.object(template_api.db, "fetchone", new=AsyncMock(return_value={
                 "template_id": "source123", "owner_id": 11, "name": "Original"
             })), patch.object(template_api.db, "execute", new=AsyncMock(return_value=1)) as execute:
            response = await template_api.create_template(request)
        self.assertEqual(response.status, 201)
        template_insert = next(call for call in execute.await_args_list if "INSERT INTO templates" in call.args[0])
        self.assertIn("remixed_from", template_insert.args[0])
        self.assertEqual(template_insert.args[1][-1], "source123")
        notification_insert = next(call for call in execute.await_args_list if "INSERT INTO template_notifications" in call.args[0])
        self.assertEqual(notification_insert.args[1][:4], (11, 22, json.loads(response.text)["template"]["id"], "source123"))

    async def test_remix_requires_a_published_source(self):
        request = FakeRequest({
            "template": {
                "schemaVersion": 1,
                "metadata": {"name": "Remix", "description": "", "category": "community", "tags": []},
                "server": {"roles": [], "channels": []},
                "ai": {"personality": "friendly", "systemPrompt": "", "lore": "", "channelPersonas": {}, "features": {}, "provider": "", "model": ""},
            },
            "remixOf": "missing",
        })
        with patch.object(template_api, "_write_session", new=AsyncMock(return_value={"discord_user_id": "22"})), \
             patch.object(template_api.db, "fetchone", new=AsyncMock(return_value=None)), \
             patch.object(template_api.db, "execute", new=AsyncMock()) as execute:
            with self.assertRaises(Exception):
                await template_api.create_template(request)
        execute.assert_not_awaited()

    async def test_notification_list_is_scoped_to_signed_in_creator(self):
        request = FakeRequest()
        rows = [{
            "notification_id": 4, "actor_id": 22, "template_id": "remix123",
            "source_template_id": "source123", "notification_type": "remix",
            "message": "Your template was remixed.", "created_at": 100, "read_at": None,
        }]
        with patch.object(template_api, "_session", new=AsyncMock(return_value={"discord_user_id": "11"})), \
             patch.object(template_api.db, "fetchall", new=AsyncMock(return_value=rows)) as fetchall:
            response = await template_api.list_template_notifications(request)
        self.assertEqual(fetchall.await_args.args[1], (11,))
        payload = json.loads(response.text)
        self.assertEqual(payload["notifications"][0]["sourceTemplateId"], "source123")
        self.assertFalse(payload["notifications"][0]["read"])


if __name__ == "__main__":
    unittest.main()
