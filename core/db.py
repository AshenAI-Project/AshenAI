"""Tiny async wrapper around one SQLite connection (low RAM, one file, easy backup)."""

import asyncio
import os
import sqlite3

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS dashboard_oauth_states(
  state_hash TEXT PRIMARY KEY,
  verifier TEXT NOT NULL,
  expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS openrouter_oauth_sessions(
  state_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL,
  verifier TEXT NOT NULL,
  expires_at INTEGER NOT NULL,
  used INTEGER NOT NULL DEFAULT 0 CHECK(used IN (0,1)),
  completed_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_openrouter_oauth_sessions_expiry ON openrouter_oauth_sessions(expires_at);
CREATE TABLE IF NOT EXISTS dashboard_sessions(
  token_hash TEXT PRIMARY KEY,
  discord_user_id TEXT NOT NULL,
  csrf_token TEXT NOT NULL,
  username TEXT NOT NULL DEFAULT '',
  global_name TEXT NOT NULL DEFAULT '',
  avatar_hash TEXT,
  oauth_access_ciphertext BLOB,
  oauth_access_nonce BLOB,
  oauth_refresh_ciphertext BLOB,
  oauth_refresh_nonce BLOB,
  oauth_expires_at INTEGER,
  created_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_dashboard_sessions_user ON dashboard_sessions(discord_user_id);
CREATE TABLE IF NOT EXISTS users(
  user_id INTEGER PRIMARY KEY,
  provider TEXT,
  model TEXT,
  personality TEXT NOT NULL DEFAULT 'friendly',
  custom_prompt TEXT,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS user_keys(
  user_id INTEGER NOT NULL,
  provider TEXT NOT NULL,
  ciphertext BLOB NOT NULL,
  nonce BLOB NOT NULL,
  key_version INTEGER NOT NULL,
  created_at INTEGER NOT NULL,
  PRIMARY KEY(user_id, provider)
);
CREATE TABLE IF NOT EXISTS provider_key_health(
  provider TEXT NOT NULL,
  key_fingerprint TEXT NOT NULL,
  requests INTEGER NOT NULL DEFAULT 0,
  successes INTEGER NOT NULL DEFAULT 0,
  failures INTEGER NOT NULL DEFAULT 0,
  consecutive_failures INTEGER NOT NULL DEFAULT 0,
  cooldown_until REAL NOT NULL DEFAULT 0,
  last_status INTEGER,
  last_latency_ms INTEGER,
  last_success_at INTEGER,
  updated_at INTEGER NOT NULL,
  PRIMARY KEY(provider, key_fingerprint)
);
CREATE INDEX IF NOT EXISTS idx_provider_key_health_updated
  ON provider_key_health(updated_at);
CREATE TABLE IF NOT EXISTS provider_credentials(
  credential_id TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL,
  provider TEXT NOT NULL,
  ciphertext BLOB NOT NULL,
  nonce BLOB NOT NULL,
  key_version INTEGER NOT NULL,
  created_at INTEGER NOT NULL,
  last_used INTEGER,
  last_error TEXT,
  priority INTEGER NOT NULL DEFAULT 0,
  enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1))
);
CREATE INDEX IF NOT EXISTS idx_provider_credentials_user_provider
  ON provider_credentials(user_id, provider, enabled, priority DESC, created_at DESC);
CREATE TABLE IF NOT EXISTS global_media_usage(
  user_id INTEGER NOT NULL,
  service TEXT NOT NULL,
  usage_date TEXT NOT NULL,
  uses INTEGER NOT NULL DEFAULT 0 CHECK(uses >= 0),
  PRIMARY KEY(user_id, service, usage_date)
);
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  scope TEXT NOT NULL,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages ON messages(user_id, scope, id);
CREATE TABLE IF NOT EXISTS usage(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  provider TEXT,
  model TEXT,
  input_tokens INTEGER,
  output_tokens INTEGER,
  status TEXT NOT NULL,
  latency_ms INTEGER,
request_source TEXT NOT NULL DEFAULT "personal",
  error_status INTEGER,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_usage ON usage(user_id, created_at);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  name TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events ON events(name, created_at);
CREATE TABLE IF NOT EXISTS global_route_reservations(
  reservation_id TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL,
  input_tokens INTEGER NOT NULL DEFAULT 0 CHECK(input_tokens >= 0),
  reserved_tokens INTEGER NOT NULL CHECK(reserved_tokens >= 0),
  actual_tokens INTEGER CHECK(actual_tokens >= 0),
  usage_reported INTEGER NOT NULL DEFAULT 0,
  created_at INTEGER NOT NULL,
  completed_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_global_route_reservations_created
  ON global_route_reservations(created_at);
CREATE TABLE IF NOT EXISTS characters(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_id INTEGER NOT NULL,
  name TEXT NOT NULL COLLATE NOCASE,
  prompt TEXT NOT NULL,
  avatar_url TEXT,
  UNIQUE(owner_id, name)
);
CREATE TABLE IF NOT EXISTS guild_settings(
  guild_id INTEGER PRIMARY KEY,
  allowed_channel_id INTEGER,
  keyguard INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS moderation_cases(
  case_id INTEGER PRIMARY KEY AUTOINCREMENT,
  guild_id INTEGER NOT NULL,
  target_user_id INTEGER,
  target_name TEXT NOT NULL DEFAULT '',
  moderator_user_id INTEGER NOT NULL,
  moderator_name TEXT NOT NULL DEFAULT '',
  action TEXT NOT NULL,
  reason TEXT NOT NULL,
  duration_seconds INTEGER,
  status TEXT NOT NULL DEFAULT 'pending',
  error_type TEXT,
  metadata_json TEXT NOT NULL DEFAULT '{}',
  created_at INTEGER NOT NULL,
  expires_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_moderation_cases_guild_target_case
  ON moderation_cases(guild_id, target_user_id, case_id DESC);
CREATE INDEX IF NOT EXISTS idx_moderation_cases_guild_case
  ON moderation_cases(guild_id, case_id DESC);
CREATE TABLE IF NOT EXISTS favorite_models(
  user_id INTEGER NOT NULL,
  provider TEXT NOT NULL,
  model TEXT NOT NULL,
  PRIMARY KEY(user_id, provider, model)
);
CREATE TABLE IF NOT EXISTS ratings(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  provider TEXT,
  model TEXT,
  rating INTEGER NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  text TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS notes( id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, text TEXT NOT NULL, created_at INTEGER NOT NULL );
CREATE TABLE IF NOT EXISTS answer_meta(
  message_id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL,
  provider TEXT,
  model TEXT,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_answer_meta ON answer_meta(user_id, created_at);
CREATE TABLE IF NOT EXISTS shared_characters(
  code TEXT PRIMARY KEY,
  owner_id INTEGER NOT NULL,
  name TEXT NOT NULL,
  prompt TEXT NOT NULL,
  avatar_url TEXT,
  status TEXT NOT NULL DEFAULT 'pending',
  installs INTEGER NOT NULL DEFAULT 0,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS character_reports(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL,
  reporter_id INTEGER NOT NULL,
  reason TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS guild_lore(
  guild_id INTEGER PRIMARY KEY,
  text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS channel_personas(
  channel_id INTEGER PRIMARY KEY,
  text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS arena_votes(
  round_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL,
  choice TEXT NOT NULL,
  PRIMARY KEY(round_id, user_id)
);
CREATE TABLE IF NOT EXISTS arena_rounds(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  guild_id INTEGER NOT NULL,
  channel_id INTEGER NOT NULL,
  question TEXT NOT NULL,
  a_provider TEXT, a_model TEXT, a_text TEXT,
  b_provider TEXT, b_model TEXT, b_text TEXT,
  started_by INTEGER NOT NULL,
  votes_needed INTEGER NOT NULL DEFAULT 3,
  revealed INTEGER NOT NULL DEFAULT 0,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS arena_scores(
  guild_id INTEGER NOT NULL,
  provider TEXT NOT NULL,
  model TEXT NOT NULL,
  wins INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(guild_id, provider, model)
);
CREATE TABLE IF NOT EXISTS scores(
  guild_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL,
  game TEXT NOT NULL,
  points INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(guild_id, user_id, game)
);
CREATE TABLE IF NOT EXISTS games(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  channel_id INTEGER NOT NULL,
  type TEXT NOT NULL,
  state_json TEXT NOT NULL,
  started_by INTEGER NOT NULL,
  expires_at INTEGER NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS user_personalities(
  user_id INTEGER NOT NULL,
  name TEXT NOT NULL COLLATE NOCASE,
  personality TEXT,
  custom_prompt TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  PRIMARY KEY(user_id, name)
);
CREATE TABLE IF NOT EXISTS profiles(
  user_id INTEGER NOT NULL,
  name TEXT NOT NULL COLLATE NOCASE,
  provider TEXT NOT NULL,
  model TEXT NOT NULL,
  personality TEXT NOT NULL DEFAULT 'friendly',
  custom_prompt TEXT,
  created_at INTEGER NOT NULL,
  PRIMARY KEY(user_id, name)
);
CREATE TABLE IF NOT EXISTS reminders(
  user_id INTEGER NOT NULL,
  front TEXT NOT NULL,
  back TEXT,
  next_due INTEGER NOT NULL,
  interval_days INTEGER NOT NULL DEFAULT 7,
  PRIMARY KEY(user_id, front)
);
CREATE TABLE IF NOT EXISTS meta(
  key TEXT PRIMARY KEY,
  value TEXT
);
CREATE TABLE IF NOT EXISTS templates(
  template_id TEXT PRIMARY KEY,
  owner_id INTEGER NOT NULL,
  name TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  category TEXT NOT NULL DEFAULT 'custom',
  visibility TEXT NOT NULL DEFAULT 'private' CHECK(visibility IN ('private','published')),
  version INTEGER NOT NULL DEFAULT 1 CHECK(version > 0),
  template_json TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_templates_owner_updated ON templates(owner_id, updated_at);
CREATE INDEX IF NOT EXISTS idx_templates_public_category ON templates(visibility, category, updated_at);
CREATE TABLE IF NOT EXISTS template_installations(
  installation_id TEXT PRIMARY KEY,
  guild_id INTEGER NOT NULL,
  installed_by INTEGER NOT NULL,
  template_id TEXT NOT NULL,
  snapshot_json TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  rolled_back_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_template_installations_guild ON template_installations(guild_id, created_at);
CREATE TABLE IF NOT EXISTS template_submissions(
  template_id TEXT PRIMARY KEY,
  submitted_by INTEGER NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('pending','approved','rejected')),
  review_note TEXT NOT NULL DEFAULT '',
  submitted_at INTEGER NOT NULL,
  reviewed_by INTEGER,
  reviewed_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_template_submissions_status ON template_submissions(status, submitted_at);
CREATE TABLE IF NOT EXISTS template_versions(
  template_id TEXT NOT NULL,
  version INTEGER NOT NULL CHECK(version > 0),
  template_json TEXT NOT NULL,
  changelog TEXT NOT NULL DEFAULT '',
  created_at INTEGER NOT NULL,
  PRIMARY KEY(template_id, version)
);
CREATE INDEX IF NOT EXISTS idx_template_versions_template ON template_versions(template_id, version DESC);
CREATE TABLE IF NOT EXISTS template_favorites(
  template_id TEXT NOT NULL,
  user_id INTEGER NOT NULL,
  created_at INTEGER NOT NULL,
  PRIMARY KEY(template_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_template_favorites_user ON template_favorites(user_id, created_at DESC);
CREATE TABLE IF NOT EXISTS template_reviews(
  review_id INTEGER PRIMARY KEY AUTOINCREMENT,
  template_id TEXT NOT NULL,
  user_id INTEGER NOT NULL,
  rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
  review_text TEXT NOT NULL DEFAULT '',
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL,
  UNIQUE(template_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_template_reviews_template ON template_reviews(template_id, created_at DESC);
CREATE TABLE IF NOT EXISTS template_reports(
  report_id INTEGER PRIMARY KEY AUTOINCREMENT,
  template_id TEXT NOT NULL,
  reporter_id INTEGER NOT NULL,
  reason TEXT NOT NULL,
  details TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','dismissed','hidden')),
  created_at INTEGER NOT NULL,
  reviewed_by INTEGER,
  reviewed_at INTEGER,
  UNIQUE(template_id, reporter_id)
);
CREATE INDEX IF NOT EXISTS idx_template_reports_status ON template_reports(status, created_at DESC);
CREATE TABLE IF NOT EXISTS template_notifications(
  notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
  recipient_id INTEGER NOT NULL,
  actor_id INTEGER NOT NULL,
  template_id TEXT NOT NULL,
  source_template_id TEXT,
  notification_type TEXT NOT NULL,
  message TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  read_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_template_notifications_user ON template_notifications(recipient_id, read_at, created_at DESC);
"""

_conn: sqlite3.Connection | None = None
_lock = asyncio.Lock()


def _add_column(table: str, column: str, ddl: str) -> None:
    """SQLite cannot add a column twice; guard every migration (guide 12.11)."""
    cols = [r["name"] for r in _conn.execute(f"PRAGMA table_info({table})")]
    if column not in cols:
        _conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


async def init() -> None:
    global _conn
    folder = os.path.dirname(config.DB_PATH)
    if folder:
        os.makedirs(folder, exist_ok=True)
    _conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
    _conn.row_factory = sqlite3.Row
    _conn.execute("PRAGMA journal_mode=WAL")
    _conn.execute("PRAGMA foreign_keys=ON")
    _conn.executescript(SCHEMA)
    # Release 0.2+ migrations. Each runs only if the column is missing.
    _add_column("answer_meta", "history_id", "INTEGER")
    _add_column("answer_meta", "message_ids", "TEXT")
    _add_column("global_route_reservations", "input_tokens", "INTEGER NOT NULL DEFAULT 0")
    _add_column("global_route_reservations", "usage_reported", "INTEGER NOT NULL DEFAULT 0")
    _add_column("openrouter_oauth_sessions", "completed_at", "INTEGER")
    _add_column("dashboard_sessions", "username", "TEXT NOT NULL DEFAULT ''")
    _add_column("dashboard_sessions", "global_name", "TEXT NOT NULL DEFAULT ''")
    _add_column("dashboard_sessions", "avatar_hash", "TEXT")
    _add_column("dashboard_sessions", "oauth_access_ciphertext", "BLOB")
    _add_column("dashboard_sessions", "oauth_access_nonce", "BLOB")
    _add_column("dashboard_sessions", "oauth_refresh_ciphertext", "BLOB")
    _add_column("dashboard_sessions", "oauth_refresh_nonce", "BLOB")
    _add_column("dashboard_sessions", "oauth_expires_at", "INTEGER")
    _add_column("guild_settings", "auto_thread", "INTEGER NOT NULL DEFAULT 0")
    _add_column("guild_settings", "qotd_channel_id", "INTEGER")
    _add_column("guild_settings", "qotd_index", "INTEGER NOT NULL DEFAULT 0")
    _add_column("guild_settings", "catchup_enabled", "INTEGER NOT NULL DEFAULT 0")
    _add_column("users", "starter_consent", "INTEGER NOT NULL DEFAULT 0")
    _add_column("users", "retention_days", "INTEGER NOT NULL DEFAULT 30")
    _add_column("users", "monthly_token_budget", "INTEGER")
    _add_column("users", "use_notes", "TEXT")
    _add_column("users", "reply_length", "TEXT")
    _add_column("users", "personality_custom", "INTEGER NOT NULL DEFAULT 0")
    _add_column("users", "reply_language", "TEXT")
    _add_column("guild_settings", "default_personality", "TEXT")
    _add_column("guild_settings", "system_prompt", "TEXT")
    _add_column("guild_settings", "ai_provider", "TEXT")
    _add_column("guild_settings", "ai_model", "TEXT")
    _add_column("guild_settings", "ai_owner_id", "INTEGER")
    _add_column("guild_settings", "allow_personal_fallback", "INTEGER NOT NULL DEFAULT 0")
    _add_column("guild_settings", "allow_global_free", "INTEGER NOT NULL DEFAULT 0")
    _add_column("templates", "remixed_from", "TEXT")
    _add_column("usage", "guild_id", "INTEGER")
    _add_column("usage", "request_source", "TEXT NOT NULL DEFAULT 'personal'")
    _add_column("usage", "error_status", "INTEGER")
    _add_column("user_keys", "last_used", "INTEGER")
    _add_column("user_keys", "last_error", "TEXT")
    # Copy legacy encrypted keys without decrypting or changing their AES-GCM AAD.
    # The credential table intentionally supports multiple rows per user/provider.
    _conn.execute(
        """INSERT OR IGNORE INTO provider_credentials(
               credential_id,user_id,provider,ciphertext,nonce,key_version,created_at,
               last_used,last_error,priority,enabled
           )
           SELECT 'legacy:' || user_id || ':' || provider,user_id,provider,
                  ciphertext,nonce,key_version,created_at,last_used,last_error,0,1
           FROM user_keys"""
    )
    _conn.commit()
    # Curated, read-only marketplace templates are inserted idempotently.
    from .builtin_templates import BUILTIN_TEMPLATES
    from .templates import encode_template
    now = 0
    for entry in BUILTIN_TEMPLATES:
        normalized = encode_template(entry["template"])
        metadata = entry["template"]["metadata"]
        _conn.execute(
            """INSERT OR IGNORE INTO templates(
                   template_id, owner_id, name, description, category, visibility,
                   version, template_json, created_at, updated_at
               ) VALUES(?,0,?,?,?,'published',1,?,?,?)""",
            (entry["id"], metadata["name"], metadata["description"], metadata["category"], normalized, now, now),
        )
    _conn.execute(
        """INSERT OR IGNORE INTO template_versions(template_id, version, template_json, changelog, created_at)
           SELECT template_id, version, template_json, 'Initial version', created_at FROM templates"""
    )
    _conn.commit()


def close() -> None:
    global _conn
    if _conn is not None:
        _conn.close()
        _conn = None


def _run(sql: str, params: tuple):
    cur = _conn.execute(sql, params)
    _conn.commit()
    return cur.rowcount


def _run_id(sql: str, params: tuple) -> int:
    cur = _conn.execute(sql, params)
    _conn.commit()
    return cur.lastrowid


def _run_transaction(statements: list[tuple[str, tuple]]) -> list[int]:
    """Execute a related group of statements atomically on the shared connection."""
    _conn.execute("BEGIN IMMEDIATE")
    try:
        row_counts = []
        for sql, params in statements:
            row_counts.append(_conn.execute(sql, params).rowcount)
        _conn.commit()
        return row_counts
    except BaseException:
        _conn.rollback()
        raise


def _reserve_media_usage(
    user_id: int, service: str, usage_date: str, global_limit: int, user_limit: int
) -> bool:
    """Reserve aggregate and per-user media quota in one SQLite transaction."""
    if user_id <= 0 or service not in {"image", "voice"}:
        raise ValueError("Invalid media quota reservation identity.")
    if global_limit <= 0 or user_limit <= 0:
        raise ValueError("Media quota limits must be positive.")

    _conn.execute("BEGIN IMMEDIATE")
    try:
        aggregate = _conn.execute(
            """INSERT INTO global_media_usage(user_id, service, usage_date, uses)
               VALUES(0, ?, ?, 1)
               ON CONFLICT(user_id, service, usage_date) DO UPDATE SET uses=uses+1
               WHERE global_media_usage.uses < ?""",
            (service, usage_date, global_limit),
        ).rowcount
        if aggregate != 1:
            _conn.rollback()
            return False

        personal = _conn.execute(
            """INSERT INTO global_media_usage(user_id, service, usage_date, uses)
               VALUES(?, ?, ?, 1)
               ON CONFLICT(user_id, service, usage_date) DO UPDATE SET uses=uses+1
               WHERE global_media_usage.uses < ?""",
            (user_id, service, usage_date, user_limit),
        ).rowcount
        if personal != 1:
            # Roll back the aggregate increment too; no quota is consumed.
            _conn.rollback()
            return False

        _conn.commit()
        return True
    except BaseException:
        _conn.rollback()
        raise


async def reserve_media_usage(
    user_id: int, service: str, usage_date: str, global_limit: int, user_limit: int
) -> bool:
    """Atomically reserve both shared-media quota counters."""
    async with _lock:
        return await asyncio.to_thread(
            _reserve_media_usage, user_id, service, usage_date, global_limit, user_limit
        )


def _one(sql: str, params: tuple):
    return _conn.execute(sql, params).fetchone()


def _all(sql: str, params: tuple):
    return _conn.execute(sql, params).fetchall()


async def execute(sql: str, params: tuple = ()) -> int:
    async with _lock:
        return await asyncio.to_thread(_run, sql, params)


async def insert_id(sql: str, params: tuple = ()) -> int:
    """Run an INSERT and return the new row's INTEGER PRIMARY KEY."""
    async with _lock:
        return await asyncio.to_thread(_run_id, sql, params)


async def execute_transaction(statements: list[tuple[str, tuple]]) -> list[int]:
    """Run related SQL statements atomically; any failure rolls back the entire group."""
    async with _lock:
        return await asyncio.to_thread(_run_transaction, statements)


async def fetchone(sql: str, params: tuple = ()):
    async with _lock:
        return await asyncio.to_thread(_one, sql, params)


async def fetchall(sql: str, params: tuple = ()):
    async with _lock:
        return await asyncio.to_thread(_all, sql, params)
