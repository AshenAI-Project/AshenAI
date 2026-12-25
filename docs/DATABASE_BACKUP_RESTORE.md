# SQLite backup and restore

AshenAI stores provider credentials, OAuth sessions, dashboard state, settings, usage records, templates and moderation cases in SQLite. Back up the database before deploying schema changes or performing a restore.

## Consistent backup

Use the repository helper, which calls SQLite's online backup API. It captures committed WAL data without copying a potentially incomplete main database file.

```bash
python scripts/db_maintenance.py backup \
  --source /data/ashen.db \
  --destination /path/to/protected-backups/ashenai-$(date -u +%Y%m%dT%H%M%SZ).db
```

- The destination must not already exist unless `--overwrite` is explicitly supplied. Existing destination WAL/SHM/journal sidecars are rejected even with overwrite; inspect and remove them deliberately before replacing a backup.
- Replace `/path/to/protected-backups` with an operator-verified writable, persistent, access-controlled backup location. Do not assume Wispbyte's `/data` mount is writable, and do not use an ephemeral application directory as the only backup copy.
- The source is checked for symlinked SQLite sidecars; the backup is integrity-checked before publication and written with owner-only permissions where supported.
- Keep backups in protected storage. The database contains encrypted credentials and personal data; the encryption key is not included in the backup.
- Store an encrypted off-host copy before destructive changes. Choose and document a retention period with the owner; this helper does not delete old backups automatically.

## Verify an existing backup

```bash
python scripts/db_maintenance.py verify --source /path/to/protected-backups/ashenai-YYYYMMDDTHHMMSSZ.db
```

This runs SQLite's `PRAGMA integrity_check` without replacing or changing database contents. SQLite may create its normal `-wal`/`-shm` sidecar files when opening a WAL-mode database.

## Restore

**Stop AshenAI first.** Do not replace the database while the bot/API process is running or while another process may write to it.

```bash
python scripts/db_maintenance.py restore \
  --source /path/to/protected-backups/ashenai-YYYYMMDDTHHMMSSZ.db \
  --destination /data/ashen.db \
  --confirm-offline
```

The explicit `--confirm-offline` flag is required. Before replacing an existing database, the tool creates and verifies a timestamped `.pre-restore-*.bak` copy. It validates the source before touching the live destination, restores through a temporary file, removes stale `-wal`/`-shm` sidecars so they cannot be replayed against the new database, checks the restored database, and atomically replaces the destination. It refuses hot rollback journals and orphaned sidecars rather than guessing how to recover them.

If restore fails before replacement, the existing database remains in place. Keep the pre-restore backup until the application has started and the owner has verified the restored state.

## Encryption-key preservation

Keep the exact existing `MASTER_KEY` used by the database. Changing it makes existing encrypted provider credentials unreadable. Never put `MASTER_KEY`, OAuth secrets, provider API keys or cookies inside a backup filename, log line or support message. The backup itself should be treated as sensitive even though provider credentials are encrypted at rest.

## Website staging

The bundled public website is copied from `website/` to `.ashenai/site` beside the application by default. `ASHENAI_SITE_DIR` can override this location. The Wispbyte `/data` mount is reserved for persistent application data and may be read-only; keep SQLite at `/data/ashen.db` and do not assume generated website assets can be written under `/data/site`. Backup destination writability and persistence must be verified separately before any operator uses the backup command.

The site stager fingerprints the public allowlist, refreshes only when public content changes, excludes private/reference files and preserves the last known-good site if a refresh fails.

## Offline validation

```bash
python -m unittest discover -s tests -p 'test_db_maintenance.py' -v
python -m unittest discover -s tests -p 'test_site_runtime.py' -v
python -m unittest discover -s tests -v
```

These commands validate the tooling against temporary local databases and directories. They do not read, back up, restore or otherwise touch the production Wispbyte database.
