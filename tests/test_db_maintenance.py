"""Offline tests for SQLite backup and restore safety."""

import sqlite3
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import db_maintenance


def create_database(path: Path, value: str) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("CREATE TABLE records(value TEXT)")
    connection.execute("INSERT INTO records(value) VALUES(?)", (value,))
    connection.commit()
    return connection


def read_value(path: Path) -> str:
    with sqlite3.connect(path) as connection:
        return connection.execute("SELECT value FROM records").fetchone()[0]


class DatabaseMaintenanceTests(unittest.TestCase):
    def test_backup_captures_committed_wal_data_and_is_private(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "live.db"
            destination = root / "backups" / "snapshot.db"
            writer = create_database(source, "committed-in-wal")
            try:
                result = db_maintenance.backup_database(source, destination)
                self.assertEqual(result, destination.resolve())
                self.assertEqual(read_value(destination), "committed-in-wal")
                self.assertEqual(stat.S_IMODE(destination.stat().st_mode), 0o600)
            finally:
                writer.close()

    def test_backup_refuses_to_overwrite_existing_snapshot_without_flag(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "live.db"
            destination = root / "snapshot.db"
            connection = create_database(source, "source")
            connection.close()
            db_maintenance.backup_database(source, destination)
            with self.assertRaises(FileExistsError):
                db_maintenance.backup_database(source, destination)
            self.assertEqual(read_value(destination), "source")

    def test_restore_requires_offline_confirmation_and_preserves_current_database(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "backup.db"
            destination = root / "live.db"
            source_connection = create_database(source, "backup-value")
            source_connection.close()
            destination_connection = create_database(destination, "current-value")
            destination_connection.close()

            with self.assertRaisesRegex(ValueError, "confirm-offline"):
                db_maintenance.restore_database(source, destination)
            self.assertEqual(read_value(destination), "current-value")

            restored, previous = db_maintenance.restore_database(
                source,
                destination,
                confirm_offline=True,
            )
            self.assertEqual(restored, destination.resolve())
            self.assertIsNotNone(previous)
            self.assertEqual(read_value(destination), "backup-value")
            self.assertEqual(read_value(previous), "current-value")
            self.assertEqual(stat.S_IMODE(destination.stat().st_mode), 0o600)

    def test_corrupt_restore_source_never_replaces_live_database(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "corrupt.db"
            destination = root / "live.db"
            source.write_text("not a SQLite database", encoding="utf-8")
            connection = create_database(destination, "keep-this")
            connection.close()

            with self.assertRaises(sqlite3.DatabaseError):
                db_maintenance.restore_database(
                    source,
                    destination,
                    confirm_offline=True,
                )
            self.assertEqual(read_value(destination), "keep-this")

    def test_source_and_destination_must_be_distinct(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "live.db"
            connection = create_database(source, "same-file")
            connection.close()
            with self.assertRaisesRegex(ValueError, "different files"):
                db_maintenance.backup_database(source, source)

    def test_symlink_database_paths_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "live.db"
            link = root / "live-link.db"
            connection = create_database(source, "source")
            connection.close()
            try:
                link.symlink_to(source)
            except (OSError, NotImplementedError):
                self.skipTest("Symlinks are not supported on this runner.")
            with self.assertRaisesRegex(ValueError, "Symlink"):
                db_maintenance.backup_database(link, root / "backup.db")


    def test_verify_checks_valid_database_without_mutating_it(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "backup.db"
            connection = create_database(source, "verified")
            connection.close()
            verified = db_maintenance.verify_database(source)
            self.assertEqual(verified, source.resolve())
            self.assertEqual(read_value(source), "verified")

    def test_verify_rejects_corrupt_database(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "corrupt.db"
            source.write_text("not sqlite", encoding="utf-8")
            with self.assertRaises(sqlite3.DatabaseError):
                db_maintenance.verify_database(source)


    def test_restore_removes_stale_wal_and_shm_sidecars_after_prebackup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "backup.db"
            destination = root / "live.db"
            for path, value in ((source, "backup-value"), (destination, "current-value")):
                connection = sqlite3.connect(path)
                connection.execute("CREATE TABLE records(value TEXT)")
                connection.execute("INSERT INTO records(value) VALUES(?)", (value,))
                connection.commit()
                connection.close()

            real_backup = db_maintenance.backup_database

            def backup_then_leave_old_sidecars(src, dest, *, overwrite=False):
                result = real_backup(src, dest, overwrite=overwrite)
                Path(f"{destination}-wal").write_bytes(b"stale WAL from old database")
                Path(f"{destination}-shm").write_bytes(b"stale shared memory from old database")
                return result

            with patch.object(
                db_maintenance,
                "backup_database",
                side_effect=backup_then_leave_old_sidecars,
            ):
                restored, previous = db_maintenance.restore_database(
                    source,
                    destination,
                    confirm_offline=True,
                )

            self.assertEqual(read_value(restored), "backup-value")
            self.assertEqual(read_value(previous), "current-value")
            self.assertFalse(Path(f"{destination}-wal").exists())
            self.assertFalse(Path(f"{destination}-shm").exists())

    def test_restore_refuses_orphaned_wal_sidecar_without_database(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "backup.db"
            destination = root / "missing-live.db"
            connection = create_database(source, "backup")
            connection.close()
            Path(f"{destination}-wal").write_bytes(b"orphaned")
            with self.assertRaisesRegex(RuntimeError, "Orphaned SQLite WAL"):
                db_maintenance.restore_database(
                    source,
                    destination,
                    confirm_offline=True,
                )
            self.assertFalse(destination.exists())


    def test_failed_restore_replace_rolls_back_previous_database(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "backup.db"
            destination = root / "live.db"
            for path, value in ((source, "backup-value"), (destination, "current-value")):
                connection = sqlite3.connect(path)
                connection.execute("CREATE TABLE records(value TEXT)")
                connection.execute("INSERT INTO records(value) VALUES(?)", (value,))
                connection.commit()
                connection.close()

            real_replace = db_maintenance.os.replace
            replace_calls = 0

            def fail_restore_replace(source_path, destination_path):
                nonlocal replace_calls
                replace_calls += 1
                if replace_calls == 2:
                    raise OSError("simulated atomic replace failure")
                return real_replace(source_path, destination_path)

            with patch.object(db_maintenance.os, "replace", side_effect=fail_restore_replace):
                with self.assertRaisesRegex(OSError, "simulated atomic replace failure"):
                    db_maintenance.restore_database(
                        source,
                        destination,
                        confirm_offline=True,
                    )

            self.assertEqual(read_value(destination), "current-value")
            self.assertGreaterEqual(replace_calls, 3)

    def test_backup_refuses_overwrite_when_destination_sidecars_exist(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.db"
            destination = root / "existing.db"
            source_connection = create_database(source, "new-snapshot")
            source_connection.close()
            destination_connection = create_database(destination, "existing-snapshot")
            destination_connection.close()
            original_bytes = destination.read_bytes()
            Path(f"{destination}-wal").write_bytes(b"stale wal")
            with self.assertRaisesRegex(RuntimeError, "destination has SQLite sidecars"):
                db_maintenance.backup_database(source, destination, overwrite=True)
            self.assertEqual(destination.read_bytes(), original_bytes)

    def test_backup_and_verify_reject_symlinked_source_sidecars(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.db"
            outside = root / "outside"
            connection = create_database(source, "source")
            connection.close()
            outside.write_bytes(b"external sidecar")
            sidecar = Path(f"{source}-wal")
            try:
                sidecar.symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("Symlinks are not supported on this runner.")
            with self.assertRaisesRegex(ValueError, "Symlink SQLite source sidecar"):
                db_maintenance.backup_database(source, root / "backup.db")
            with self.assertRaisesRegex(ValueError, "Symlink SQLite sidecar"):
                db_maintenance.verify_database(source)


if __name__ == "__main__":
    unittest.main()
