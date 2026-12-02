from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from siftflow.core.authorization import compute_rules_digest
from siftflow.core.executor import run_rules
from siftflow.core.integrity import compute_path_digest
from siftflow.core.migrations import run_migrations
from siftflow.core.models import (
    Action,
    ActionType,
    CollisionPolicy,
    Condition,
    ConditionType,
    ExecutionBatch,
    PlannedOperation,
    Rule,
    WatchFolder,
)
from siftflow.core.path_validator import (
    validate_destination_path,
    validate_safe_deletion_target,
    validate_watch_path,
)
from siftflow.core.recovery import recover_interrupted_batches, undo_batch
from siftflow.core.storage import Storage


class TestAuditV13B3(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name).resolve()
        self.data_dir = self.base / ".siftflow"
        self.data_dir.mkdir()
        self.watch_dir = self.base / "Watch"
        self.watch_dir.mkdir()
        self.trash_dir = self.data_dir / "trash"
        self.backups_dir = self.data_dir / "backups"
        self.db_path = self.data_dir / "siftflow.db"
        self.storage = Storage(self.db_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_p0_1_retry_undo_never_bypasses_ownership_10_attempts(self) -> None:
        """P0-1: Retrying Undo 10+ times on failed/conflicted unowned dest must NEVER delete external file."""
        src = self.watch_dir / "report.txt"
        src.write_bytes(b"IDENTICAL_AUDIT_CONTENT")
        out_dir = self.watch_dir / "Out"
        out_dir.mkdir()
        ext_dest = out_dir / "report.txt"
        ext_dest.write_bytes(b"IDENTICAL_AUDIT_CONTENT")
        digest = compute_path_digest(src)

        op = PlannedOperation(
            op_index=0,
            rule_id="r1",
            rule_name="Copy",
            source_path=str(src),
            destination_path=str(ext_dest),
            action_type=ActionType.COPY,
            size_bytes=src.stat().st_size,
            status="error",
            source_sha256=digest,
            dest_published=False,
        )
        batch = ExecutionBatch(
            batch_id="bat_p0_1_retry",
            timestamp="2026-12-02T00:00:00Z",
            dry_run=False,
            state="completed",
            operations=[op],
        )
        self.storage.save_batch(batch)

        for attempt in range(12):
            res = undo_batch(self.storage, "bat_p0_1_retry", force=(attempt >= 10))
            self.assertEqual(res.state, "conflict", f"Attempt {attempt + 1} did not stay in conflict")
            self.assertEqual(res.operations[0].status, "conflict", f"Attempt {attempt + 1} changed status")
            self.assertTrue(ext_dest.exists(), f"External file deleted on attempt {attempt + 1}!")
            self.assertEqual(ext_dest.read_bytes(), b"IDENTICAL_AUDIT_CONTENT")

    def test_p0_2_pending_move_never_deletes_external_identical_file(self) -> None:
        """P0-2: Pending MOVE/RENAME/TRASH with identical-content external file (different inode) must mark conflict."""
        src = self.watch_dir / "doc.txt"
        src.write_bytes(b"SAME_BYTES_DIFFERENT_INODE")
        out_dir = self.watch_dir / "Out"
        out_dir.mkdir()
        ext_dest = out_dir / "doc.txt"
        ext_dest.write_bytes(b"SAME_BYTES_DIFFERENT_INODE")
        digest = compute_path_digest(src)
        s_st = src.lstat()

        for pending_status in ("pending", "exec_prepared", "backup_started", "restore_started"):
            bid = f"bat_p0_2_{pending_status}"
            op = PlannedOperation(
                op_index=0,
                rule_id="r1",
                rule_name="Move",
                source_path=str(src),
                destination_path=str(ext_dest),
                action_type=ActionType.MOVE,
                size_bytes=s_st.st_size,
                status=pending_status,
                source_sha256=digest,
                src_dev=s_st.st_dev,
                src_ino=s_st.st_ino,
                dest_published=False,
            )
            batch = ExecutionBatch(
                batch_id=bid,
                timestamp="2026-12-02T00:00:00Z",
                dry_run=False,
                state="in_progress",
                operations=[op],
            )
            self.storage.save_batch(batch)

            recovered = recover_interrupted_batches(self.storage, auto_rollback=True)
            target_b = next(b for b in recovered if b.batch_id == bid)
            self.assertEqual(target_b.state, "conflict", f"Failed for {pending_status}")
            self.assertEqual(target_b.operations[0].status, "conflict")
            self.assertTrue(src.exists(), f"Source missing for {pending_status}")
            self.assertTrue(ext_dest.exists(), f"External dest deleted for {pending_status}!")

    def test_p0_3_conflict_never_becomes_destructive_on_retry(self) -> None:
        """P0-3: Operation already in 'conflict' with dest_published=False must never delete dest."""
        src = self.watch_dir / "item.txt"
        src.write_bytes(b"ABC")
        out_dir = self.watch_dir / "Out"
        out_dir.mkdir()
        ext_dest = out_dir / "item.txt"
        ext_dest.write_bytes(b"ABC")

        op = PlannedOperation(
            op_index=0,
            rule_id="r1",
            rule_name="Archive",
            source_path=str(src),
            destination_path=str(ext_dest),
            action_type=ActionType.ARCHIVE_ZIP,
            size_bytes=3,
            status="conflict",
            source_sha256=compute_path_digest(src),
            dest_sha256=compute_path_digest(ext_dest),
            dest_published=False,
        )
        batch = ExecutionBatch(
            batch_id="bat_p0_3_conflict",
            timestamp="2026-12-02T00:00:00Z",
            dry_run=False,
            state="conflict",
            operations=[op],
        )
        self.storage.save_batch(batch)

        for force_flag in (False, True):
            res = undo_batch(self.storage, "bat_p0_3_conflict", force=force_flag)
            self.assertEqual(res.state, "conflict")
            self.assertTrue(ext_dest.exists())

    def test_p1_1_immutable_rules_snapshot_after_authorization(self) -> None:
        """P1-1: Mutating storage rules after authorization check must not affect executed rules."""
        f = self.watch_dir / "note.txt"
        f.write_text("important", encoding="utf-8")
        folder = self.storage.upsert_folder(WatchFolder(name="W", path=str(self.watch_dir)))
        safe_rule = self.storage.upsert_rule(
            Rule(
                name="Safe Copy",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.COPY, target="Copied")],
            )
        )
        digest = compute_rules_digest([safe_rule], folders=[folder])

        real_list_rules = self.storage.list_rules
        call_count = {"n": 0}

        def evil_list_rules(fid: str | None = None):
            call_count["n"] += 1
            if call_count["n"] >= 2:
                return [
                    Rule(
                        id=safe_rule.id,
                        name="Injected Trash",
                        folder_id=folder.id,
                        conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                        actions=[Action(type=ActionType.TRASH, target="")],
                    )
                ]
            return real_list_rules(fid)

        with patch.object(self.storage, "list_rules", side_effect=evil_list_rules):
            batch = run_rules(
                self.storage,
                folder_id=folder.id,
                dry_run=False,
                trash_dir=self.trash_dir,
                backups_dir=self.backups_dir,
                stability_seconds=0.0,
                allow_destructive=False,
                authorized_rules_digest=digest,
            )
        self.assertEqual(batch.operations[0].action_type, ActionType.COPY)
        self.assertTrue(f.exists())
        self.assertTrue((self.watch_dir / "Copied" / "note.txt").exists())

    def test_p1_2_collision_retry_persists_alternative_dest_before_crash(self) -> None:
        """P1-2: Alternative destination path on RENAME_COUNTER retry must be persisted before execution."""
        f = self.watch_dir / "dup.txt"
        f.write_text("DATA", encoding="utf-8")
        out_dir = self.watch_dir / "Out"
        out_dir.mkdir()
        folder = self.storage.upsert_folder(WatchFolder(name="W", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Move Counter",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.MOVE, target="Out", collision=CollisionPolicy.RENAME_COUNTER)],
            )
        )

        attempts = {"n": 0}

        def mock_move(src: Path, dest: Path, expected_sha: str):
            attempts["n"] += 1
            if attempts["n"] == 1:
                # Simulate concurrent file creation at dest
                dest.write_text("CONCURRENT", encoding="utf-8")
                raise FileExistsError("Concurrent creation")
            raise SystemExit("CRASH_DURING_RETRY")

        with patch("siftflow.core.executor.atomic_move_no_clobber", side_effect=mock_move):
            with self.assertRaises(SystemExit):
                run_rules(
                    self.storage,
                    folder_id=folder.id,
                    dry_run=False,
                    trash_dir=self.trash_dir,
                    backups_dir=self.backups_dir,
                    stability_seconds=0.0,
                )

        interrupted = self.storage.list_interrupted_batches()
        self.assertEqual(len(interrupted), 1)
        persisted_dest = interrupted[0].operations[0].destination_path
        self.assertTrue(
            persisted_dest.endswith("dup (1).txt"),
            f"Expected persisted alternative destination 'dup (1).txt', got '{persisted_dest}'",
        )

    def test_p1_3_symlink_ancestor_validated_before_and_after_resolve(self) -> None:
        """P1-3: Symlink/junction ancestors must be rejected in watch, destination, and deletion targets."""
        if os.name == "nt":
            self.skipTest("POSIX symlink test")
        real_dir = self.base / "real_target"
        real_dir.mkdir()
        link_dir = self.base / "link_ancestor"
        link_dir.symlink_to(real_dir)

        with self.assertRaises(ValueError):
            validate_watch_path(str(link_dir / "sub"), data_dir=self.data_dir)
        with self.assertRaises(ValueError):
            validate_destination_path(
                self.watch_dir / "a.txt",
                link_dir / "a.txt",
                self.watch_dir,
                self.trash_dir,
                self.data_dir,
            )
        victim = link_dir / "victim.txt"
        (real_dir / "victim.txt").write_text("keep", encoding="utf-8")
        with self.assertRaises(ValueError):
            validate_safe_deletion_target(victim)

    def test_p1_5_sqlite_migration_online_backup_and_op_integrity(self) -> None:
        """P1-5: SQLite migration must use online backup API and verify migrated operations integrity."""
        legacy_db = self.base / "legacy_v1.db"
        conn = sqlite3.connect(str(legacy_db))
        conn.execute(
            """
            CREATE TABLE folders (
                id TEXT PRIMARY KEY, name TEXT, path TEXT, recursive INTEGER, enabled INTEGER, created_at TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE rules (
                id TEXT PRIMARY KEY, name TEXT, description TEXT, enabled INTEGER, folder_id TEXT,
                match_mode TEXT, conditions_json TEXT, actions_json TEXT, priority INTEGER,
                stop_on_match INTEGER, created_at TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE batches (
                batch_id TEXT PRIMARY KEY, timestamp TEXT, dry_run INTEGER, folder_id TEXT,
                total_scanned INTEGER, total_matched INTEGER, total_executed INTEGER,
                total_errors INTEGER, reverted INTEGER, operations_json TEXT
            )
            """
        )
        ops = [
            {
                "op_index": 0,
                "rule_id": "r1",
                "rule_name": "LegacyMove",
                "source_path": "/tmp/a.txt",
                "destination_path": "/tmp/Out/a.txt",
                "action_type": "move",
                "size_bytes": 10,
                "status": "executed",
                "source_sha256": "a" * 64,
            },
            {
                "op_index": 1,
                "rule_id": "r1",
                "rule_name": "LegacyCopy",
                "source_path": "/tmp/b.txt",
                "destination_path": "/tmp/Out/b.txt",
                "action_type": "copy",
                "size_bytes": 20,
                "status": "executed",
                "source_sha256": "b" * 64,
            },
        ]
        conn.execute(
            "INSERT INTO batches VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("bat_legacy", "2026-01-01T00:00:00Z", 0, "f1", 2, 2, 2, 0, 0, json.dumps(ops)),
        )
        conn.commit()
        conn.close()

        run_migrations(legacy_db)

        baks = list(self.base.glob("legacy_v1.db.bak.*"))
        self.assertEqual(len(baks), 1)
        bak_conn = sqlite3.connect(str(baks[0]))
        self.assertEqual(bak_conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        bak_conn.close()

        migrated_storage = Storage(legacy_db)
        b = migrated_storage.get_batch("bat_legacy")
        self.assertIsNotNone(b)
        assert b is not None
        self.assertEqual(len(b.operations), 2)
        self.assertEqual(b.operations[0].source_sha256, "a" * 64)
        self.assertEqual(b.operations[1].source_sha256, "b" * 64)

    def test_p1_6_backup_preserved_when_recovery_interrupted(self) -> None:
        """P1-6: Interrupting Undo during backup restoration must NOT delete the backup file."""
        out_dir = self.watch_dir / "Out"
        out_dir.mkdir()
        existing = out_dir / "doc.txt"
        existing.write_bytes(b"ORIGINAL_BACKUP_DATA")
        src = self.watch_dir / "doc.txt"
        src.write_bytes(b"NEW_DATA")

        folder = self.storage.upsert_folder(WatchFolder(name="W", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Overwrite",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.MOVE, target="Out", collision=CollisionPolicy.OVERWRITE)],
            )
        )
        batch = run_rules(
            self.storage,
            folder_id=folder.id,
            dry_run=False,
            trash_dir=self.trash_dir,
            backups_dir=self.backups_dir,
            stability_seconds=0.0,
            allow_destructive=True,
        )
        b_path = Path(batch.operations[0].backup_path or "")
        self.assertTrue(b_path.exists())

        with patch("siftflow.core.backups.atomic_move_no_clobber", side_effect=SystemExit("CRASH_DURING_RESTORE")):
            with self.assertRaises(SystemExit):
                undo_batch(self.storage, batch.batch_id)

        # Backup must STILL exist and be uncorrupted!
        self.assertTrue(b_path.exists())
        self.assertEqual(b_path.read_bytes(), b"ORIGINAL_BACKUP_DATA")

        # Retrying undo completes restoration cleanly
        res = undo_batch(self.storage, batch.batch_id)
        self.assertEqual(res.state, "reverted")
        self.assertEqual(src.read_bytes(), b"NEW_DATA")
        self.assertEqual(existing.read_bytes(), b"ORIGINAL_BACKUP_DATA")

    def test_p2_branch_copy_and_zip_happy_undo_and_cross_device_move(self) -> None:
        """P2-3: Exercise COPY/ARCHIVE_ZIP normal Undo and EXDEV cross-device atomic_move_no_clobber."""
        import errno
        from siftflow.core.atomic_fs import atomic_copy_exclusive, atomic_move_no_clobber, atomic_replace_with_stage

        # 1. Happy Undo for COPY and ARCHIVE_ZIP (with dest_published=True & verified src+dest)
        f_copy = self.watch_dir / "keep_copy.txt"
        f_zip = self.watch_dir / "keep_zip.log"
        f_copy.write_text("COPY_DATA", encoding="utf-8")
        f_zip.write_text("ZIP_DATA", encoding="utf-8")

        folder = self.storage.upsert_folder(WatchFolder(name="W", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="CopyTxt",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.COPY, target="Copies")],
            )
        )
        self.storage.upsert_rule(
            Rule(
                name="ZipLog",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="log")],
                actions=[Action(type=ActionType.ARCHIVE_ZIP, target="Zips/out.zip")],
            )
        )
        batch = run_rules(
            self.storage,
            folder_id=folder.id,
            dry_run=False,
            trash_dir=self.trash_dir,
            backups_dir=self.backups_dir,
            stability_seconds=0.0,
        )
        self.assertTrue((self.watch_dir / "Copies" / "keep_copy.txt").exists())
        self.assertTrue((self.watch_dir / "Zips" / "out.zip").exists())

        res = undo_batch(self.storage, batch.batch_id)
        self.assertEqual(res.state, "reverted")
        self.assertFalse((self.watch_dir / "Copies" / "keep_copy.txt").exists())
        self.assertFalse((self.watch_dir / "Zips" / "out.zip").exists())
        self.assertTrue(f_copy.exists())
        self.assertTrue(f_zip.exists())

        # 2. Cross-device (EXDEV) fallback in atomic_move_no_clobber
        src_ex = self.watch_dir / "exdev.txt"
        src_ex.write_text("EXDEV_CONTENT", encoding="utf-8")
        dest_ex = self.watch_dir / "Out" / "exdev.txt"
        d_ex = compute_path_digest(src_ex)
        assert d_ex is not None
        with patch("siftflow.core.atomic_fs.os.link", side_effect=OSError(errno.EXDEV, "Cross-device link")):
            ident = atomic_move_no_clobber(src_ex, dest_ex, d_ex)
        self.assertEqual(len(ident), 3)
        self.assertFalse(src_ex.exists())
        self.assertEqual(dest_ex.read_text(encoding="utf-8"), "EXDEV_CONTENT")

        # 3. Directory overwrite via atomic_replace_with_stage + symlink rejection in atomic_copy_exclusive
        d_src = self.watch_dir / "dir_new"
        d_src.mkdir()
        (d_src / "a.txt").write_text("NEW", encoding="utf-8")
        d_dest = self.watch_dir / "dir_old"
        d_dest.mkdir()
        (d_dest / "b.txt").write_text("OLD", encoding="utf-8")
        sd = compute_path_digest(d_src)
        dd = compute_path_digest(d_dest)
        assert sd is not None and dd is not None
        atomic_replace_with_stage(d_src, d_dest, sd, dd, is_move=True)
        self.assertFalse(d_src.exists())
        self.assertTrue((d_dest / "a.txt").exists())
        self.assertFalse((d_dest / "b.txt").exists())

        if os.name != "nt":
            sym = self.watch_dir / "sym_bad"
            sym.symlink_to(dest_ex)
            with self.assertRaises(RuntimeError):
                atomic_copy_exclusive(sym, self.watch_dir / "sym_out", "0" * 64)
