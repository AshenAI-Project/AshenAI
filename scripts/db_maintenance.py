"""Safe, offline SQLite backup and restore helpers for AshenAI.

Backups use SQLite's online backup API, which includes committed WAL data.
Restores require an explicit confirmation that the application is stopped.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def _database_uri(path: Path) -> str:
    return path.resolve().as_uri() + "?mode=ro"


def _integrity_check(connection: sqlite3.Connection) -> None:
    row = connection.execute("PRAGMA integrity_check").fetchone()
    if not row or row[0] != "ok":
        detail = row[0] if row else "no integrity result"
        raise sqlite3.DatabaseError(f"SQLite integrity check failed: {detail}")


def _validate_paths(source: Path, destination: Path) -> tuple[Path, Path]:
    source = source.expanduser()
    destination = destination.expanduser()
    if source.is_symlink() or destination.is_symlink():
        raise ValueError("Symlink database paths are not supported.")
    source = source.resolve()
    destination = destination.resolve()
    for sidecar in _sqlite_sidecars(source):
        if sidecar.is_symlink():
            raise ValueError(f"Symlink SQLite source sidecar is not supported: {sidecar}")
    if source == destination:
        raise ValueError("Source and destination must be different files.")
    if not source.is_file():
        raise FileNotFoundError(f"SQLite source does not exist: {source}")
    return source, destination


def _copy_database(source: Path, destination: Path) -> None:
    """Copy a consistent SQLite snapshot into a new destination file."""
    source_db = sqlite3.connect(_database_uri(source), uri=True, timeout=30)
    destination_db = sqlite3.connect(destination, timeout=30)
    try:
        source_db.backup(destination_db)
        _integrity_check(destination_db)
    finally:
        destination_db.close()
        source_db.close()


def verify_database(path: str | Path) -> Path:
    database_path = Path(path).expanduser()
    if database_path.is_symlink():
        raise ValueError("Symlink database paths are not supported.")
    database_path = database_path.resolve()
    if not database_path.is_file():
        raise FileNotFoundError(f"SQLite database does not exist: {database_path}")
    for sidecar in _sqlite_sidecars(database_path):
        if sidecar.is_symlink():
            raise ValueError(f"Symlink SQLite sidecar is not supported: {sidecar}")
    connection = sqlite3.connect(_database_uri(database_path), uri=True, timeout=30)
    try:
        _integrity_check(connection)
    finally:
        connection.close()
    return database_path


def backup_database(
    source: str | Path,
    destination: str | Path,
    *,
    overwrite: bool = False,
) -> Path:
    source_path, destination_path = _validate_paths(Path(source), Path(destination))
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    if destination_path.exists() and not overwrite:
        raise FileExistsError(f"Backup already exists: {destination_path}")
    # Replacing a database while stale WAL/SHM/journal files remain can cause
    # SQLite to replay sidecar data against the new snapshot. Refuse rather
    # than silently deleting potentially meaningful database state.
    if any(path.exists() or path.is_symlink() for path in _sqlite_sidecars(destination_path)):
        raise RuntimeError("Backup destination has SQLite sidecars; inspect and remove them before writing.")

    handle, temporary_name = tempfile.mkstemp(
        prefix=f".{destination_path.name}.",
        suffix=".tmp",
        dir=destination_path.parent,
    )
    os.close(handle)
    temporary_path = Path(temporary_name)
    try:
        _copy_database(source_path, temporary_path)
        os.chmod(temporary_path, 0o600)
        os.replace(temporary_path, destination_path)
    finally:
        temporary_path.unlink(missing_ok=True)
    return destination_path


def _sqlite_sidecars(database: Path) -> tuple[Path, Path, Path]:
    return (
        Path(f"{database}-wal"),
        Path(f"{database}-shm"),
        Path(f"{database}-journal"),
    )


def _validate_restore_sidecars(database: Path) -> tuple[Path, Path]:
    wal_path, shm_path, journal_path = _sqlite_sidecars(database)
    for sidecar in (wal_path, shm_path, journal_path):
        if sidecar.is_symlink():
            raise ValueError(f"Symlink SQLite sidecar is not supported: {sidecar}")
    if journal_path.exists():
        raise RuntimeError(
            f"SQLite rollback journal exists beside {database}; allow SQLite to recover it before restoring."
        )
    if not database.exists() and (wal_path.exists() or shm_path.exists()):
        raise RuntimeError(
            f"Orphaned SQLite WAL/SHM sidecars exist without {database}; inspect them before restoring."
        )
    return wal_path, shm_path


def _remove_sqlite_sidecars(database: Path) -> None:
    wal_path, shm_path, journal_path = _sqlite_sidecars(database)
    if journal_path.exists():
        raise RuntimeError(f"SQLite rollback journal appeared during restore: {journal_path}")
    for sidecar in (wal_path, shm_path):
        if sidecar.is_symlink():
            raise ValueError(f"Symlink SQLite sidecar is not supported: {sidecar}")
        sidecar.unlink(missing_ok=True)


def restore_database(
    source: str | Path,
    destination: str | Path,
    *,
    confirm_offline: bool = False,
    pre_restore_backup: str | Path | None = None,
) -> tuple[Path, Path | None]:
    if not confirm_offline:
        raise ValueError("Restore requires --confirm-offline after stopping AshenAI.")
    source_path, destination_path = _validate_paths(Path(source), Path(destination))
    if destination_path.exists() and not destination_path.is_file():
        raise ValueError(f"Restore destination is not a regular file: {destination_path}")
    _validate_restore_sidecars(destination_path)

    # Validate the source before backing up or touching the destination.
    verify_database(source_path)

    destination_path.parent.mkdir(parents=True, exist_ok=True)
    previous_backup: Path | None = None
    if destination_path.exists():
        if pre_restore_backup:
            previous_backup = Path(pre_restore_backup).expanduser().resolve()
        else:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            previous_backup = destination_path.with_name(
                f"{destination_path.name}.pre-restore-{stamp}.bak"
            )
        backup_database(destination_path, previous_backup, overwrite=False)

    handle, temporary_name = tempfile.mkstemp(
        prefix=f".{destination_path.name}.",
        suffix=".restore",
        dir=destination_path.parent,
    )
    os.close(handle)
    temporary_path = Path(temporary_name)
    try:
        _copy_database(source_path, temporary_path)
        os.chmod(temporary_path, 0o600)
        try:
            # The pre-restore backup is self-contained, including committed WAL
            # frames. Remove old sidecars before replacing the main database so
            # they cannot be replayed against the restored file.
            _remove_sqlite_sidecars(destination_path)
            os.replace(temporary_path, destination_path)
            verify_database(destination_path)
        except Exception as restore_error:
            if previous_backup is not None:
                rollback_handle, rollback_name = tempfile.mkstemp(
                    prefix=f".{destination_path.name}.",
                    suffix=".rollback",
                    dir=destination_path.parent,
                )
                os.close(rollback_handle)
                rollback_path = Path(rollback_name)
                try:
                    _remove_sqlite_sidecars(destination_path)
                    _copy_database(previous_backup, rollback_path)
                    os.chmod(rollback_path, 0o600)
                    os.replace(rollback_path, destination_path)
                    verify_database(destination_path)
                except Exception as rollback_error:
                    raise RuntimeError(
                        "Restore failed and automatic rollback also failed; "
                        f"the pre-restore backup is available at {previous_backup}"
                    ) from rollback_error
                finally:
                    rollback_path.unlink(missing_ok=True)
            raise restore_error
    finally:
        temporary_path.unlink(missing_ok=True)
    return destination_path, previous_backup


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Create or restore a verified AshenAI SQLite backup.")
    subparsers = parser.add_subparsers(dest="action", required=True)

    backup = subparsers.add_parser("backup", help="Create a consistent SQLite backup.")
    backup.add_argument("--source", default=os.getenv("DB_PATH", "data/ashen.db"))
    backup.add_argument("--destination", required=True)
    backup.add_argument("--overwrite", action="store_true")

    verify = subparsers.add_parser("verify", help="Integrity-check an existing database or backup.")
    verify.add_argument("--source", required=True)

    restore = subparsers.add_parser("restore", help="Restore a backup while AshenAI is stopped.")
    restore.add_argument("--source", required=True)
    restore.add_argument("--destination", default=os.getenv("DB_PATH", "data/ashen.db"))
    restore.add_argument(
        "--confirm-offline",
        action="store_true",
        help="Confirm the AshenAI process is stopped and no process is writing to the database.",
    )
    restore.add_argument("--pre-restore-backup")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.action == "backup":
            path = backup_database(args.source, args.destination, overwrite=args.overwrite)
            print(f"Backup created and integrity-checked: {path}")
            return 0
        if args.action == "verify":
            path = verify_database(args.source)
            print(f"SQLite integrity check passed: {path}")
            return 0
        restored, previous = restore_database(
            args.source,
            args.destination,
            confirm_offline=args.confirm_offline,
            pre_restore_backup=args.pre_restore_backup,
        )
        print(f"Database restored and integrity-checked: {restored}")
        if previous:
            print(f"Previous database backup: {previous}")
        return 0
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f"Database maintenance failed ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
