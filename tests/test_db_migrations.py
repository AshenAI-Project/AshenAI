"""Regression: existing SQLite DBs must gain the request_source column on init."""

import asyncio
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from core import db


class UsageMigrationTests(unittest.TestCase):
    def test_init_adds_request_source_to_existing_usage_table(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "old.db")
            conn = sqlite3.connect(path)
            conn.execute(
                "CREATE TABLE usage(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, "
                "provider TEXT, model TEXT, input_tokens INTEGER, output_tokens INTEGER, "
                "status TEXT NOT NULL, latency_ms INTEGER, created_at INTEGER NOT NULL)"
            )
            conn.commit()
            conn.close()

            with patch.object(db.config, "DB_PATH", path):
                asyncio.run(db.init())
                try:
                    cols = [
                        r[1]
                        for r in db._conn.execute("PRAGMA table_info(usage)").fetchall()
                    ]
                    self.assertIn("request_source", cols)
                    self.assertIn("error_status", cols)
                    reservation_table = db._conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name='personal_budget_reservations'"
                    ).fetchone()
                    self.assertIsNotNone(reservation_table)
                    session_cols = [
                        r[1]
                        for r in db._conn.execute("PRAGMA table_info(dashboard_sessions)").fetchall()
                    ]
                    self.assertIn("token_hash", session_cols)
                    self.assertIn("discord_user_id", session_cols)
                    self.assertIn("username", session_cols)
                    self.assertIn("global_name", session_cols)
                    self.assertIn("avatar_hash", session_cols)
                    self.assertIn("oauth_access_ciphertext", session_cols)
                    self.assertIn("oauth_access_nonce", session_cols)
                    self.assertIn("oauth_refresh_ciphertext", session_cols)
                    self.assertIn("oauth_refresh_nonce", session_cols)
                    self.assertIn("oauth_expires_at", session_cols)
                    guild_cols = [r[1] for r in db._conn.execute("PRAGMA table_info(guild_settings)").fetchall()]
                    self.assertIn("system_prompt", guild_cols)
                    self.assertIn("ai_provider", guild_cols)
                    self.assertIn("ai_model", guild_cols)
                    self.assertIn("ai_owner_id", guild_cols)
                    self.assertIn("allow_personal_fallback", guild_cols)
                    self.assertIn("allow_global_free", guild_cols)
                    user_key_cols = [r[1] for r in db._conn.execute("PRAGMA table_info(user_keys)").fetchall()]
                    self.assertIn("last_error", user_key_cols)
                    self.assertIn("last_used", user_key_cols)
                    installation_table = db._conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name='template_installations'"
                    ).fetchone()
                    self.assertIsNotNone(installation_table)
                    template_tables = db._conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name='templates'"
                    ).fetchone()
                    self.assertIsNotNone(template_tables)
                    submission_table = db._conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name='template_submissions'"
                    ).fetchone()
                    self.assertIsNotNone(submission_table)
                    version_table = db._conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name='template_versions'"
                    ).fetchone()
                    self.assertIsNotNone(version_table)
                    seeded_versions = db._conn.execute(
                        "SELECT COUNT(*) FROM template_versions"
                    ).fetchone()[0]
                    self.assertGreaterEqual(seeded_versions, 5)
                    builtins = db._conn.execute(
                        "SELECT COUNT(*) FROM templates WHERE template_id LIKE 'builtin-%' AND visibility='published'"
                    ).fetchone()[0]
                    self.assertGreaterEqual(builtins, 5)
                    template_cols = [
                        r[1] for r in db._conn.execute("PRAGMA table_info(templates)").fetchall()
                    ]
                    self.assertIn("template_json", template_cols)
                    self.assertIn("owner_id", template_cols)
                    default = db._conn.execute(
                        "SELECT request_source FROM usage LIMIT 1"
                    ).fetchone()
                    self.assertIsNone(
                        default
                    )  # no rows; default applies to new inserts
                finally:
                    db.close()
