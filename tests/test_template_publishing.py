"""Tests for private-to-community template publishing and owner review."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot import template_api


class FakeRequest:
    def __init__(self, template_id="tpl123", payload=None):
        self.match_info = {"template_id": template_id}
        self._payload = payload or {}

    async def json(self):
        return self._payload


class TemplatePublishingTests(unittest.IsolatedAsyncioTestCase):
    async def test_submit_places_private_template_in_pending_queue(self):
        request = FakeRequest()
        session = {"discord_user_id": "123"}
        with patch.object(template_api, "_write_session", new=AsyncMock(return_value=session)), \
             patch.object(template_api.db, "fetchone", new=AsyncMock(return_value={"visibility": "private"})), \
             patch.object(template_api.db, "execute", new=AsyncMock()) as execute:
            response = await template_api.submit_template(request)
        self.assertEqual(response.status, 200)
        self.assertEqual(json.loads(response.text)["status"], "pending")
        sql = execute.await_args.args[0]
        self.assertIn("INSERT INTO template_submissions", sql)
        self.assertIn("'pending'", sql)

    async def test_submit_rejects_templates_not_owned_by_user(self):
        request = FakeRequest()
        with patch.object(template_api, "_write_session", new=AsyncMock(return_value={"discord_user_id": "123"})), \
             patch.object(template_api.db, "fetchone", new=AsyncMock(return_value=None)):
            with self.assertRaises(Exception) as caught:
                await template_api.submit_template(request)
        self.assertEqual(getattr(caught.exception, "status", None), 404)

    async def test_owner_approval_publishes_template(self):
        request = FakeRequest(payload={"action": "approve", "note": "Validated"})
        session = {"discord_user_id": "1"}
        with patch.object(template_api, "_owner_session", new=AsyncMock(return_value=session)), \
             patch.object(template_api.db, "fetchone", new=AsyncMock(return_value={"status": "pending"})), \
             patch.object(template_api.db, "execute", new=AsyncMock()) as execute:
            response = await template_api.review_template_submission(request)
        self.assertEqual(response.status, 200)
        self.assertEqual(json.loads(response.text)["status"], "approved")
        statements = [call.args[0] for call in execute.await_args_list]
        self.assertTrue(any("UPDATE templates SET visibility='published'" in sql for sql in statements))
        self.assertTrue(any("status=?, review_note" in sql for sql in statements))

    async def test_owner_rejection_keeps_template_private(self):
        request = FakeRequest(payload={"action": "reject", "note": "Needs changes"})
        with patch.object(template_api, "_owner_session", new=AsyncMock(return_value={"discord_user_id": "1"})), \
             patch.object(template_api.db, "fetchone", new=AsyncMock(return_value={"status": "pending"})), \
             patch.object(template_api.db, "execute", new=AsyncMock()) as execute:
            response = await template_api.review_template_submission(request)
        self.assertEqual(json.loads(response.text)["status"], "rejected")
        statements = [call.args[0] for call in execute.await_args_list]
        self.assertFalse(any("UPDATE templates SET visibility='published'" in sql for sql in statements))


if __name__ == "__main__":
    unittest.main()
