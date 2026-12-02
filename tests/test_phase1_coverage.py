from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from siftflow.core.atomic_fs import preserve_metadata
from siftflow.core.backups import find_orphaned_backups, restore_backup_idempotent
from siftflow.core.models import (
    Action,
    ActionType,
    Condition,
    ConditionType,
    ExecutionBatch,
    PlannedOperation,
    Rule,
    WatchFolder,
)
from siftflow.core.path_validator import is_forbidden_system_path
from siftflow.core.recovery import recover_interrupted_batches, undo_batch
from siftflow.core.storage import Storage


class TestPhase1Coverage(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name).resolve()
        self.data_dir = self.base / ".siftflow"
        self.data_dir.mkdir()
        self.watch_dir = self.base / "Watch"
        self.watch_dir.mkdir()
        self.db_path = self.data_dir / "siftflow.db"
        self.storage = Storage(self.db_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_storage_crud_edge_cases(self) -> None:
        self.assertIsNone(self.storage.get_folder("nonexistent"))
        self.assertIsNone(self.storage.get_rule("nonexistent"))
        self.assertIsNone(self.storage.get_batch("nonexistent"))
        self.assertFalse(self.storage.delete_rule("nonexistent"))
        self.assertFalse(self.storage.delete_folder("nonexistent"))

        fld = self.storage.upsert_folder(WatchFolder(name="W", path=str(self.watch_dir)))
        r = self.storage.upsert_rule(
            Rule(
                name="R",
                folder_id=fld.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.COPY, target="Out")],
            )
        )
        self.assertIsNotNone(self.storage.get_rule(r.id))
        self.assertTrue(self.storage.delete_rule(r.id))
        self.assertIsNone(self.storage.get_rule(r.id))
        self.assertTrue(self.storage.delete_folder(fld.id))

    def test_recovery_guard_errors_and_no_auto_rollback(self) -> None:
        with self.assertRaises(ValueError):
            undo_batch(self.storage, "missing_batch")

        dry = ExecutionBatch(batch_id="bat_dry", timestamp="2026-12-02T00:00:00Z", dry_run=True, state="simulated")
        self.storage.save_batch(dry)
        with self.assertRaises(ValueError):
            undo_batch(self.storage, "bat_dry")

        rev = ExecutionBatch(batch_id="bat_rev", timestamp="2026-12-02T00:00:00Z", dry_run=False, state="reverted", reverted=True)
        self.storage.save_batch(rev)
        with self.assertRaises(ValueError):
            undo_batch(self.storage, "bat_rev")

        inter = ExecutionBatch(
            batch_id="bat_inter",
            timestamp="2026-12-02T00:00:00Z",
            dry_run=False,
            state="in_progress",
            operations=[],
        )
        self.storage.save_batch(inter)
        res = recover_interrupted_batches(self.storage, auto_rollback=False)
        self.assertEqual(res[0].state, "interrupted")

    def test_backups_missing_dir_and_missing_sha256_refusal(self) -> None:
        self.assertEqual(find_orphaned_backups(self.storage, self.base / "no_backups_dir"), [])
        dest = self.watch_dir / "dest.txt"
        b_file = self.base / "bak.txt"
        b_file.write_text("BAK", encoding="utf-8")
        op = PlannedOperation(
            op_index=0,
            rule_id="r1",
            rule_name="R",
            source_path=str(self.watch_dir / "src.txt"),
            destination_path=str(dest),
            action_type=ActionType.MOVE,
            size_bytes=3,
            overwritten_existing=True,
            backup_path=str(b_file),
            backup_sha256=None,
        )
        with self.assertRaises(ValueError):
            restore_backup_idempotent(op, dest)

    def test_forbidden_system_paths_and_preserve_metadata(self) -> None:
        self.assertTrue(is_forbidden_system_path(Path("/")))
        f1 = self.watch_dir / "m1.txt"
        f2 = self.watch_dir / "m2.txt"
        f1.write_text("a", encoding="utf-8")
        f2.write_text("a", encoding="utf-8")
        preserve_metadata(f1, f2)
        self.assertEqual(f1.stat().st_mode, f2.stat().st_mode)
