import unittest
from unittest.mock import AsyncMock, patch

from bot.privacy_cog import delete_user_data


class PrivacyLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_delete_revokes_dashboard_and_shared_resource_records(self):
        with patch("bot.privacy_cog.db.fetchall", new=AsyncMock(return_value=[{"template_id": "owned-template"}])), patch(
            "bot.privacy_cog.db.execute", new=AsyncMock(return_value=1)
        ) as execute:
            result = await delete_user_data(424242, bot=None)

        self.assertIsNone(result)
        statements = [call.args[0] for call in execute.await_args_list]
        self.assertTrue(any("DELETE FROM dashboard_sessions" in sql for sql in statements))
        self.assertTrue(any("DELETE FROM openrouter_oauth_sessions" in sql for sql in statements))
        self.assertTrue(any("DELETE FROM global_route_reservations" in sql for sql in statements))
        self.assertTrue(any("DELETE FROM global_media_usage" in sql for sql in statements))
        self.assertTrue(any("DELETE FROM template_versions" in sql for sql in statements))
        self.assertTrue(any("DELETE FROM template_notifications" in sql for sql in statements))
        self.assertTrue(any("DELETE FROM provider_credentials" in sql for sql in statements))
        self.assertTrue(any("DELETE FROM users" in sql for sql in statements))

    async def test_owned_template_children_are_deleted_before_parent(self):
        with patch(
            "bot.privacy_cog.db.fetchall",
            new=AsyncMock(return_value=[{"template_id": "owned-template"}]),
        ), patch("bot.privacy_cog.db.execute", new=AsyncMock(return_value=1)) as execute:
            await delete_user_data(424242, bot=None)

        statements = [call.args[0] for call in execute.await_args_list]
        version_index = next(i for i, sql in enumerate(statements) if "DELETE FROM template_versions" in sql)
        parent_index = next(i for i, sql in enumerate(statements) if "DELETE FROM templates WHERE owner_id" in sql)
        self.assertLess(version_index, parent_index)


if __name__ == "__main__":
    unittest.main()
