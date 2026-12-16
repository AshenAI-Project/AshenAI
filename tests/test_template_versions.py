"""Tests for template version snapshots, listing and restoration."""
import json
import unittest
from unittest.mock import AsyncMock, patch

from bot import template_api


class FakeRequest:
    def __init__(self, template_id="tpl123", version="1", payload=None):
        self.match_info = {"template_id": template_id, "version": version}
        self._payload = payload or {}

    async def json(self):
        return self._payload


class TemplateVersionTests(unittest.IsolatedAsyncioTestCase):
    async def test_update_records_new_version_and_changelog(self):
        request = FakeRequest(payload={
            "template": {"metadata": {"name": "Updated Hub"}},
            "changelog": "Improve welcome channels",
        })
        with patch.object(template_api, "_write_session", new=AsyncMock(return_value={"discord_user_id": "123"})), \
             patch.object(template_api.db, "fetchone", new=AsyncMock(return_value={"version": 2})), \
             patch.object(template_api.db, "execute", new=AsyncMock(return_value=1)) as execute:
            response = await template_api.update_template(request)
        payload = json.loads(response.text)
        self.assertEqual(payload["version"], 3)
        self.assertTrue(any("INSERT INTO template_versions" in call.args[0] for call in execute.await_args_list))
        version_call = next(call for call in execute.await_args_list if "INSERT INTO template_versions" in call.args[0])
        self.assertEqual(version_call.args[1][3], "Improve welcome channels")

    async def test_list_versions_returns_history_for_authorized_template(self):
        request = FakeRequest()
        rows = [{"version": 2, "changelog": "Second version", "created_at": 200}]
        with patch.object(template_api, "_session", new=AsyncMock(return_value={"discord_user_id": "123"})), \
             patch.object(template_api.db, "fetchone", new=AsyncMock(return_value={"owner_id": 123, "visibility": "private", "version": 2})), \
             patch.object(template_api.db, "fetchall", new=AsyncMock(return_value=rows)):
            response = await template_api.list_template_versions(request)
        payload = json.loads(response.text)
        self.assertEqual(payload["currentVersion"], 2)
        self.assertEqual(payload["versions"][0]["changelog"], "Second version")

    async def test_restore_creates_a_new_version_instead_of_rewriting_history(self):
        request = FakeRequest(version="1")
        current = {"version": 3}
        target = {"template_json": '{"metadata":{"name":"Original"}}'}
        with patch.object(template_api, "_write_session", new=AsyncMock(return_value={"discord_user_id": "123"})), \
             patch.object(template_api.db, "fetchone", new=AsyncMock(side_effect=[current, target])), \
             patch.object(template_api.db, "execute", new=AsyncMock(return_value=1)) as execute:
            response = await template_api.restore_template_version(request)
        payload = json.loads(response.text)
        self.assertEqual(payload["version"], 4)
        self.assertEqual(payload["restoredFrom"], 1)
        self.assertTrue(any("INSERT INTO template_versions" in call.args[0] for call in execute.await_args_list))
        update_call = next(call for call in execute.await_args_list if "UPDATE templates SET name" in call.args[0])
        self.assertEqual(update_call.args[1][4], 4)


if __name__ == "__main__":
    unittest.main()
