import json
import unittest
from unittest.mock import AsyncMock, patch

from bot.privacy_cog import DeleteConfirmView, delete_user_data


class PrivacyLifecycleTests(unittest.IsolatedAsyncioTestCase):

    async def test_delete_confirmation_defers_before_long_cleanup(self):
        from types import SimpleNamespace

        view = DeleteConfirmView(424242)
        interaction = SimpleNamespace(
            response=SimpleNamespace(defer=AsyncMock()),
            edit_original_response=AsyncMock(),
        )
        button = SimpleNamespace()

        with patch(
            "bot.privacy_cog.delete_user_data", new=AsyncMock(return_value=None)
        ) as delete:
            await DeleteConfirmView.confirm(view, interaction, button)

        interaction.response.defer.assert_awaited_once_with(ephemeral=True)
        delete.assert_awaited_once_with(424242)
        interaction.edit_original_response.assert_awaited_once()
        self.assertIsNone(interaction.edit_original_response.await_args.kwargs["view"])



    async def test_delete_confirmation_reports_failure_without_false_success(self):
        from types import SimpleNamespace

        view = DeleteConfirmView(424242)
        interaction = SimpleNamespace(
            response=SimpleNamespace(defer=AsyncMock()),
            edit_original_response=AsyncMock(),
        )
        button = SimpleNamespace()

        with patch(
            "bot.privacy_cog.delete_user_data",
            new=AsyncMock(side_effect=RuntimeError("database unavailable")),
        ):
            await DeleteConfirmView.confirm(view, interaction, button)

        interaction.response.defer.assert_awaited_once_with(ephemeral=True)
        interaction.edit_original_response.assert_awaited_once()
        content = interaction.edit_original_response.await_args.kwargs["content"]
        self.assertIn("Data deletion could not be completed", content)
        self.assertNotIn("have been deleted", content)
        self.assertIsNone(interaction.edit_original_response.await_args.kwargs["view"])


    async def test_sqlite_transaction_rolls_back_every_statement_on_error(self):
        import sqlite3
        from core import db

        conn = sqlite3.connect(":memory:", check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.executescript(db.SCHEMA)
        conn.execute(
            "INSERT INTO users(user_id, provider, model, personality, created_at) "
            "VALUES(424242, 'openai', 'model-x', 'friendly', 1)"
        )
        conn.commit()
        try:
            with patch("core.db._conn", conn):
                with self.assertRaises(sqlite3.OperationalError):
                    await db.execute_transaction([
                        ("DELETE FROM users WHERE user_id=?", (424242,)),
                        ("DELETE FROM table_that_does_not_exist WHERE id=?", (1,)),
                    ])
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM users WHERE user_id=424242").fetchone()
            )
        finally:
            conn.close()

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
        with patch(
            "bot.privacy_cog.db.execute_transaction", new=AsyncMock(return_value=[])
        ) as execute_transaction:
            result = await delete_user_data(424242)

        self.assertTrue(result)
        statements = [sql for sql, _params in execute_transaction.await_args.args[0]]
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
            "bot.privacy_cog.db.execute_transaction", new=AsyncMock(return_value=[])
        ) as execute_transaction:
            await delete_user_data(424242, bot=None)

        statements = [sql for sql, _params in execute_transaction.await_args.args[0]]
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
        message_id = conn.execute(
            "INSERT INTO messages(user_id, scope, role, content, created_at) "
            "VALUES(?, 'dm', 'user', 'private message', 1)", (user_id,)
        ).lastrowid
        conn.execute(
            "INSERT INTO answer_meta(message_id, user_id, provider, model, created_at) "
            "VALUES(?, ?, 'openai', 'model-x', 1)", (message_id, user_id)
        )
        conn.execute(
            "INSERT INTO usage(user_id, provider, model, input_tokens, output_tokens, status, latency_ms, created_at) "
            "VALUES(?, 'openai', 'model-x', 10, 5, 'failed', 100, 1)", (user_id,)
        )
        conn.execute("INSERT INTO events(user_id, name, created_at) VALUES(?, 'chat', 1)", (user_id,))
        conn.execute(
            "INSERT INTO characters(owner_id, name, prompt, avatar_url) VALUES(?, 'Private', 'private prompt', NULL)",
            (user_id,),
        )
        conn.execute("INSERT INTO notes(user_id, text, created_at) VALUES(?, 'private note', 1)", (user_id,))
        conn.execute(
            "INSERT INTO favorite_models(user_id, provider, model) VALUES(?, 'openai', 'model-x')",
            (user_id,),
        )
        conn.execute(
            "INSERT INTO ratings(user_id, provider, model, rating, created_at) VALUES(?, 'openai', 'model-x', 5, 1)",
            (user_id,),
        )
        conn.execute("INSERT INTO feedback(user_id, text, created_at) VALUES(?, 'private feedback', 1)", (user_id,))
        conn.execute(
            "INSERT INTO scores(guild_id, user_id, game, points) VALUES(1, ?, 'mine', 50)",
            (user_id,),
        )
        conn.execute(
            "INSERT INTO user_personalities(user_id, name, personality, custom_prompt, created_at) "
            "VALUES(?, 'Custom', 'friendly', 'private personality', 1)", (user_id,)
        )
        conn.execute(
            "INSERT INTO profiles(user_id, name, provider, model, personality, custom_prompt, created_at) "
            "VALUES(?, 'Default', 'openai', 'model-x', 'friendly', 'private profile', 1)", (user_id,)
        )
        conn.execute(
            "INSERT INTO reminders(user_id, front, back, next_due, interval_days) "
            "VALUES(?, 'front', 'back', 100, 7)", (user_id,)
        )
        conn.execute(
            "INSERT INTO games(channel_id, type, state_json, started_by, expires_at, created_at) "
            "VALUES(1, 'mine', '{}', ?, 100, 1)", (user_id,)
        )
        own_round = conn.execute(
            "INSERT INTO arena_rounds(guild_id, channel_id, question, a_provider, a_model, a_text, "
            "b_provider, b_model, b_text, started_by, votes_needed, revealed, created_at) "
            "VALUES(1, 1, 'question', 'openai', 'a', 'answer a', 'openai', 'b', 'answer b', ?, 3, 0, 1)",
            (user_id,),
        ).lastrowid
        other_round = conn.execute(
            "INSERT INTO arena_rounds(guild_id, channel_id, question, a_provider, a_model, a_text, "
            "b_provider, b_model, b_text, started_by, votes_needed, revealed, created_at) "
            "VALUES(1, 2, 'other question', 'openai', 'a', 'answer a', 'openai', 'b', 'answer b', ?, 3, 0, 1)",
            (other_user,),
        ).lastrowid
        conn.executemany(
            "INSERT INTO arena_votes(round_id, user_id, choice) VALUES(?, ?, ?)",
            [(own_round, other_user, "A"), (other_round, user_id, "B"), (other_round, other_user, "A")],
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
            "INSERT INTO templates(template_id, owner_id, name, description, category, "
            "visibility, version, template_json, created_at, updated_at) "
            "VALUES('other-template', ?, 'Other', 'other content', 'custom', 'published', 1, ?, 1, 2)",
            (other_user, template_json),
        )
        conn.execute(
            "INSERT INTO template_submissions(template_id, submitted_by, status, submitted_at, reviewed_by) "
            "VALUES('other-template', ?, 'approved', 1, ?)", (other_user, user_id)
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
            "INSERT INTO character_reports(code, reporter_id, reason, created_at) "
            "VALUES('character-code', ?, 'own report', 1)", (user_id,)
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

            # Every table with a user-owned row is covered by the deletion.
            for table, column in (
                ("messages", "user_id"), ("usage", "user_id"), ("events", "user_id"),
                ("characters", "owner_id"), ("notes", "user_id"), ("answer_meta", "user_id"),
                ("favorite_models", "user_id"), ("ratings", "user_id"), ("feedback", "user_id"),
                ("scores", "user_id"), ("user_personalities", "user_id"), ("profiles", "user_id"),
                ("reminders", "user_id"), ("games", "started_by"),
            ):
                with self.subTest(table=table):
                    self.assertEqual(
                        conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {column}=?", (user_id,)).fetchone()[0],
                        0,
                    )
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM arena_rounds WHERE started_by=?", (user_id,)).fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM arena_rounds WHERE id=?", (other_round,)).fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM arena_votes WHERE user_id=?", (user_id,)).fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM arena_votes WHERE round_id=?", (own_round,)).fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM arena_votes WHERE round_id=? AND user_id=?", (other_round, other_user)).fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM character_reports WHERE reporter_id=?", (user_id,)).fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM template_submissions WHERE submitted_by=?", (user_id,)).fetchone()[0], 0)
            other_submission = conn.execute(
                "SELECT submitted_by, reviewed_by FROM template_submissions WHERE template_id='other-template'"
            ).fetchone()
            self.assertEqual(other_submission["submitted_by"], other_user)
            self.assertIsNone(other_submission["reviewed_by"])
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
            self.assertEqual(template["visibility"], "private")
            self.assertEqual(template["version"], 1)
            self.assertEqual(template["created_at"], 0)
            self.assertEqual(json.loads(template["template_json"])["metadata"]["name"], "Removed template")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM template_versions").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM template_submissions WHERE template_id='owned-template'").fetchone()[0], 0)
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
            installation = conn.execute(
                "SELECT installed_by, snapshot_json FROM template_installations"
            ).fetchone()
            self.assertEqual(installation["installed_by"], 0)
            self.assertEqual(json.loads(installation["snapshot_json"])["metadata"]["name"], "Removed template")
            self.assertNotIn("private", installation["snapshot_json"])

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

    async def test_delete_anonymizes_moderation_case_participants_and_reasons(self):
        import sqlite3
        from core import db

        user_id = 424242
        conn = sqlite3.connect(":memory:", check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.executescript(db.SCHEMA)
        conn.execute("ALTER TABLE guild_settings ADD COLUMN ai_owner_id INTEGER")
        conn.execute("ALTER TABLE guild_settings ADD COLUMN ai_provider TEXT")
        conn.execute("ALTER TABLE guild_settings ADD COLUMN ai_model TEXT")
        conn.execute("ALTER TABLE guild_settings ADD COLUMN allow_personal_fallback INTEGER NOT NULL DEFAULT 0")
        conn.executemany(
            """INSERT INTO moderation_cases(
                   guild_id, target_user_id, target_name, moderator_user_id,
                   moderator_name, action, reason, created_at
               ) VALUES(1, ?, ?, ?, ?, 'warn', 'sensitive moderator reason', 100)""",
            [
                (user_id, "deleted-target", 888, "other-moderator"),
                (999, "other-target", user_id, "deleted-moderator"),
            ],
        )
        conn.commit()
        try:
            with patch("bot.privacy_cog.db._conn", conn):
                await delete_user_data(user_id)
            rows = conn.execute(
                "SELECT target_user_id, target_name, moderator_user_id, moderator_name, reason "
                "FROM moderation_cases ORDER BY case_id"
            ).fetchall()
            self.assertIsNone(rows[0]["target_user_id"])
            self.assertEqual(rows[0]["target_name"], "Removed user")
            self.assertEqual(rows[0]["moderator_user_id"], 888)
            self.assertEqual(rows[0]["moderator_name"], "other-moderator")
            self.assertEqual(rows[1]["target_user_id"], 999)
            self.assertEqual(rows[1]["moderator_user_id"], 0)
            self.assertEqual(rows[1]["moderator_name"], "Removed user")
            self.assertTrue(all(row["reason"] == "Removed by user request" for row in rows))
        finally:
            conn.close()

    def test_privacy_export_includes_moderation_cases_and_masks_others(self):
        from pathlib import Path
        source = (Path(__file__).resolve().parents[1] / "bot" / "privacy_cog.py").read_text(encoding="utf-8")
        self.assertIn("moderation_case_rows = await db.fetchall", source)
        self.assertIn("WHERE target_user_id=? OR moderator_user_id=?", source)
        self.assertIn("'Other participant'", source)
        self.assertIn("'Other moderator'", source)
        self.assertIn("moderation_cases=[dict(r) for r in moderation_case_rows]", source)

    def test_public_privacy_notice_discloses_moderation_retention_and_deletion(self):
        from pathlib import Path
        html = (Path(__file__).resolve().parents[1] / "website" / "privacy.html").read_text(encoding="utf-8")
        self.assertIn("Moderation case records", html)
        self.assertIn("90 days by default", html)
        self.assertIn("/deletedata", html)


if __name__ == "__main__":
    unittest.main()
