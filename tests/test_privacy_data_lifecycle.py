import json
import unittest
from unittest.mock import AsyncMock, patch

from bot.privacy_cog import delete_user_data


class PrivacyLifecycleTests(unittest.IsolatedAsyncioTestCase):
    def test_export_includes_failed_usage_but_excludes_secret_metadata(self):
        from pathlib import Path

        source = (Path(__file__).resolve().parents[1] / "bot" / "privacy_cog.py").read_text(
            encoding="utf-8"
        )
        usage_query = source.split("usage_rows = await db.fetchall(", 1)[1].split(")", 1)[0]
        self.assertNotIn("status='success'", usage_query)

        key_metadata = source.split("key_rows = await db.fetchall(", 1)[1].split("managed_key_rows", 1)[0]
        self.assertNotIn("last_error", key_metadata)

        preference_query = source.split("preference_rows = await db.fetchall(", 1)[1].split("export_data.update(", 1)[0]
        for secret_marker in ("oauth", "token", "secret", "credential", "csrf", "session", "password", "auth", "api%key"):
            self.assertIn(secret_marker, preference_query.lower())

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
        parent_index = next(i for i, sql in enumerate(statements) if "UPDATE templates SET owner_id=0" in sql)
        self.assertLess(version_index, parent_index)




    async def test_sqlite_deletion_anonymizes_owned_content_without_orphaning_community_data(self):
        import sqlite3
        from core import db

        user_id, other_user = 424242, 777777
        conn = sqlite3.connect(":memory:", check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.executescript(db.SCHEMA)
        # Apply the production migration columns used by the privacy cleanup.
        conn.execute("ALTER TABLE guild_settings ADD COLUMN ai_owner_id INTEGER")
        conn.execute("ALTER TABLE guild_settings ADD COLUMN ai_provider TEXT")
        conn.execute("ALTER TABLE guild_settings ADD COLUMN ai_model TEXT")
        conn.execute("ALTER TABLE guild_settings ADD COLUMN allow_personal_fallback INTEGER NOT NULL DEFAULT 0")
        conn.execute(
            "INSERT INTO guild_settings(guild_id, ai_owner_id, ai_provider, ai_model, allow_personal_fallback) "
            "VALUES(1, ?, 'openai', 'model-x', 1)", (user_id,)
        )
        conn.execute(
            "INSERT INTO users(user_id, provider, model, personality, created_at) "
            "VALUES(?, 'openai', 'model-x', 'friendly', 1)", (user_id,)
        )
        template_json = (
            '{"schemaVersion":1,"metadata":{"name":"Original","description":"private",'
            '"category":"custom","tags":[]},"server":{"roles":[],"channels":[]},'
            '"ai":{"personality":"friendly","systemPrompt":"","lore":"",'
            '"channelPersonas":{},"features":{},"provider":"","model":""}}'
        )
        conn.execute(
            "INSERT INTO templates(template_id, owner_id, name, description, category, "
            "visibility, version, template_json, created_at, updated_at) "
            "VALUES('owned-template', ?, 'Original', 'private', 'custom', 'published', 3, ?, 1, 2)",
            (user_id, template_json),
        )
        conn.execute(
            "INSERT INTO template_versions(template_id, version, template_json, changelog, created_at) "
            "VALUES('owned-template', 3, ?, 'private change', 2)", (template_json,)
        )
        conn.executemany(
            "INSERT INTO template_reviews(template_id, user_id, rating, review_text, created_at, updated_at) "
            "VALUES('owned-template', ?, 5, 'review', 1, 1)",
            [(user_id,), (other_user,)],
        )
        conn.executemany(
            "INSERT INTO template_favorites(template_id, user_id, created_at) VALUES('owned-template', ?, 1)",
            [(user_id,), (other_user,)],
        )
        conn.executemany(
            "INSERT INTO template_reports(template_id, reporter_id, reason, reviewed_by, created_at) "
            "VALUES('owned-template', ?, 'report', ?, 1)",
            [(user_id, None), (other_user, user_id)],
        )
        conn.execute(
            "INSERT INTO template_submissions(template_id, submitted_by, status, submitted_at, reviewed_by) "
            "VALUES('owned-template', ?, 'pending', 1, ?)", (user_id, other_user)
        )
        conn.executemany(
            "INSERT INTO template_notifications(recipient_id, actor_id, template_id, "
            "notification_type, message, created_at) VALUES(?, ?, 'owned-template', 'review', ?, 1)",
            [(user_id, other_user, 'private recipient message'),
             (other_user, user_id, 'Original owner is Xykeel')],
        )
        conn.execute(
            "INSERT INTO template_installations(installation_id, guild_id, installed_by, "
            "template_id, snapshot_json, created_at) VALUES('install-1', 1, ?, 'owned-template', '{}', 1)",
            (user_id,)
        )
        conn.execute(
            "INSERT INTO shared_characters(code, owner_id, name, prompt, status, installs, created_at) "
            "VALUES('character-code', ?, 'Original', 'private prompt', 'approved', 2, 1)",
            (user_id,)
        )
        conn.execute(
            "INSERT INTO character_reports(code, reporter_id, reason, created_at) "
            "VALUES('character-code', ?, 'report', 1)", (other_user,)
        )
        conn.execute(
            "INSERT INTO dashboard_sessions(token_hash, discord_user_id, csrf_token, username, created_at, expires_at) "
            "VALUES('session-hash', ?, 'csrf', 'owner', 1, 99)", (str(user_id),)
        )
        conn.execute(
            "INSERT INTO openrouter_oauth_sessions(state_hash, user_id, verifier, expires_at) "
            "VALUES('oauth-state', ?, 'verifier', 99)", (user_id,)
        )
        conn.execute(
            "INSERT INTO global_media_usage(user_id, service, usage_date, uses) "
            "VALUES(?, 'image', '2026-12-18', 1)", (user_id,)
        )
        conn.execute(
            "INSERT INTO global_media_usage(user_id, service, usage_date, uses) "
            "VALUES(0, 'image', '2026-12-18', 4)"
        )
        conn.execute(
            "INSERT INTO global_route_reservations(reservation_id, user_id, reserved_tokens, created_at) "
            "VALUES('reservation', ?, 100, 1)", (user_id,)
        )
        conn.execute(
            "INSERT INTO provider_credentials(credential_id, user_id, provider, ciphertext, nonce, key_version, created_at) "
            "VALUES('credential', ?, 'openai', X'01', X'02', 1, 1)", (user_id,)
        )
        conn.execute(
            "INSERT INTO user_keys(user_id, provider, ciphertext, nonce, key_version, created_at) "
            "VALUES(?, 'openai', X'01', X'02', 1, 1)", (user_id,)
        )
        conn.execute("INSERT INTO meta(key, value) VALUES(?, 'secret-marker')", (f"media_provider:image:{user_id}",))
        conn.commit()

        try:
            with patch("bot.privacy_cog.db._conn", conn):
                await delete_user_data(user_id, bot=None)

            self.assertIsNone(conn.execute("SELECT 1 FROM users WHERE user_id=?", (user_id,)).fetchone())
            self.assertIsNone(conn.execute("SELECT 1 FROM dashboard_sessions WHERE discord_user_id=?", (str(user_id),)).fetchone())
            self.assertIsNone(conn.execute("SELECT 1 FROM openrouter_oauth_sessions WHERE user_id=?", (user_id,)).fetchone())
            self.assertIsNone(conn.execute("SELECT 1 FROM global_route_reservations WHERE user_id=?", (user_id,)).fetchone())
            guild_route = conn.execute(
                "SELECT ai_owner_id, ai_provider, ai_model, allow_personal_fallback "
                "FROM guild_settings WHERE guild_id=1"
            ).fetchone()
            self.assertIsNone(guild_route["ai_owner_id"])
            self.assertIsNone(guild_route["ai_provider"])
            self.assertIsNone(guild_route["ai_model"])
            self.assertEqual(guild_route["allow_personal_fallback"], 0)
            self.assertIsNone(conn.execute("SELECT 1 FROM global_media_usage WHERE user_id=?", (user_id,)).fetchone())
            self.assertIsNotNone(conn.execute("SELECT 1 FROM global_media_usage WHERE user_id=0").fetchone())
            self.assertIsNone(conn.execute("SELECT 1 FROM provider_credentials WHERE user_id=?", (user_id,)).fetchone())
            self.assertIsNone(conn.execute("SELECT 1 FROM user_keys WHERE user_id=?", (user_id,)).fetchone())
            self.assertIsNone(conn.execute("SELECT 1 FROM meta WHERE key LIKE ?", (f"%:{user_id}",)).fetchone())

            template = conn.execute(
                "SELECT owner_id, name, description, visibility, version, template_json, created_at "
                "FROM templates WHERE template_id='owned-template'"
            ).fetchone()
            self.assertEqual(template["owner_id"], 0)
            self.assertEqual(template["name"], "Removed template")
            self.assertEqual(template["visibility"], "published")
            self.assertEqual(template["version"], 1)
            self.assertEqual(template["created_at"], 0)
            self.assertEqual(json.loads(template["template_json"])["metadata"]["name"], "Removed template")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM template_versions").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM template_submissions").fetchone()[0], 0)
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM template_reviews WHERE user_id=?", (other_user,)).fetchone()[0],
                1,
            )
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM template_favorites WHERE user_id=?", (other_user,)).fetchone()[0],
                1,
            )
            self.assertEqual(
                conn.execute("SELECT reviewed_by FROM template_reports WHERE reporter_id=?", (other_user,)).fetchone()[0],
                None,
            )
            notification = conn.execute(
                "SELECT actor_id, message FROM template_notifications WHERE recipient_id=?", (other_user,)
            ).fetchone()
            self.assertEqual(notification["actor_id"], 0)
            self.assertNotIn("Xykeel", notification["message"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM template_notifications WHERE recipient_id=?", (user_id,)).fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT installed_by FROM template_installations").fetchone()[0], 0)

            character = conn.execute(
                "SELECT owner_id, name, prompt, status FROM shared_characters WHERE code='character-code'"
            ).fetchone()
            self.assertEqual(character["owner_id"], 0)
            self.assertEqual(character["name"], "Removed character")
            self.assertEqual(character["prompt"], "")
            self.assertEqual(character["status"], "removed")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM character_reports WHERE reporter_id=?", (other_user,)).fetchone()[0], 1)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
