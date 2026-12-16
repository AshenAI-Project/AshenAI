"""Tests for marketplace favorites, ratings, reviews and report moderation."""
import json
import unittest
from unittest.mock import AsyncMock, patch

from aiohttp import web

from bot import template_api


class FakeRequest:
    def __init__(self, template_id="tpl123", report_id="7", payload=None):
        self.match_info = {"template_id": template_id, "report_id": report_id}
        self._payload = payload or {}

    async def json(self):
        return self._payload


class TemplateEngagementTests(unittest.IsolatedAsyncioTestCase):
    async def test_list_templates_binds_favorite_state_to_current_user(self):
        request = FakeRequest()
        row = {
            "template_id": "tpl123", "owner_id": 1, "name": "Hub",
            "description": "", "category": "community", "visibility": "published",
            "version": 1, "created_at": 1, "updated_at": 1, "submission_status": "",
            "rating_average": 4.5, "rating_count": 2, "favorite_count": 3, "is_favorited": 1,
        }
        with patch.object(template_api, "_session", new=AsyncMock(return_value={"discord_user_id": "42"})), \
             patch.object(template_api.db, "fetchall", new=AsyncMock(return_value=[row])) as fetchall:
            response = await template_api.list_templates(request)
        self.assertEqual(fetchall.await_args.args[1], (42, 42))
        payload = json.loads(response.text)
        self.assertEqual(payload["templates"][0]["ratingAverage"], 4.5)
        self.assertIsNone(payload["templates"][0]["remixedFrom"])
        self.assertTrue(payload["templates"][0]["isFavorited"])

    async def test_save_review_upserts_rating_and_text(self):
        request = FakeRequest(payload={"rating": 5, "text": "Very useful template."})
        with patch.object(template_api, "_write_session", new=AsyncMock(return_value={"discord_user_id": "42"})), \
             patch.object(template_api, "_published_template", new=AsyncMock(return_value={"owner_id": 7})), \
             patch.object(template_api.db, "execute", new=AsyncMock(return_value=1)) as execute:
            response = await template_api.save_template_review(request)
        self.assertIn("ON CONFLICT(template_id,user_id)", execute.await_args.args[0])
        self.assertEqual(execute.await_args.args[1][:4], ("tpl123", 42, 5, "Very useful template."))
        self.assertTrue(json.loads(response.text)["ok"])

    async def test_author_cannot_review_own_template(self):
        request = FakeRequest(payload={"rating": 5, "text": "Self review"})
        with patch.object(template_api, "_write_session", new=AsyncMock(return_value={"discord_user_id": "42"})), \
             patch.object(template_api, "_published_template", new=AsyncMock(return_value={"owner_id": 42})):
            with self.assertRaises(web.HTTPForbidden):
                await template_api.save_template_review(request)

    async def test_favorite_is_idempotent(self):
        request = FakeRequest()
        with patch.object(template_api, "_write_session", new=AsyncMock(return_value={"discord_user_id": "42"})), \
             patch.object(template_api, "_published_template", new=AsyncMock(return_value={"owner_id": 7})), \
             patch.object(template_api.db, "execute", new=AsyncMock(return_value=0)) as execute:
            response = await template_api.favorite_template(request)
        self.assertIn("INSERT OR IGNORE", execute.await_args.args[0])
        self.assertEqual(execute.await_args.args[1][:2], ("tpl123", 42))
        self.assertTrue(json.loads(response.text)["favorited"])

    async def test_report_rejects_unknown_reason(self):
        request = FakeRequest(payload={"reason": "anything", "details": ""})
        with patch.object(template_api, "_write_session", new=AsyncMock(return_value={"discord_user_id": "42"})), \
             patch.object(template_api, "_published_template", new=AsyncMock(return_value={"owner_id": 7})), \
             patch.object(template_api.db, "execute", new=AsyncMock()) as execute:
            with self.assertRaises(web.HTTPBadRequest):
                await template_api.report_template(request)
        execute.assert_not_awaited()

    async def test_report_upserts_pending_report(self):
        request = FakeRequest(payload={"reason": "unsafe", "details": "Contains unsafe links."})
        with patch.object(template_api, "_write_session", new=AsyncMock(return_value={"discord_user_id": "42"})), \
             patch.object(template_api, "_published_template", new=AsyncMock(return_value={"owner_id": 7})), \
             patch.object(template_api.db, "execute", new=AsyncMock(return_value=1)) as execute:
            response = await template_api.report_template(request)
        self.assertIn("ON CONFLICT(template_id,reporter_id)", execute.await_args.args[0])
        self.assertEqual(execute.await_args.args[1][:4], ("tpl123", 42, "unsafe", "Contains unsafe links."))
        self.assertEqual(json.loads(response.text)["status"], "pending")


if __name__ == "__main__":
    unittest.main()
