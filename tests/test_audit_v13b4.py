from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from siftflow.core.atomic_fs import atomic_copy_exclusive
from siftflow.core.authorization import compute_rules_digest, require_destructive_authorization
from siftflow.core.executor import migrate_legacy_batches, run_rules
from siftflow.core.integrity import compute_path_digest, sha256_single_file
from siftflow.core.migrations import run_migrations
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
from siftflow.core.planner import compute_validated_destination
from siftflow.core.recovery import undo_batch
from siftflow.core.storage import Storage


class TestAuditV13B4(unittest.TestCase):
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

    def test_req2_planner_validates_raw_target_before_resolve(self) -> None:
        """Req 2: planner.py must reject symlink/junction targets BEFORE calling Path.resolve()."""
        if os.name == "nt":
            self.skipTest("POSIX symlink test")
        real_dir = self.watch_dir / "real_out"
        real_dir.mkdir()
        sym_dir = self.watch_dir / "sym_out"
        sym_dir.symlink_to(real_dir)

        src = self.watch_dir / "doc.txt"
        src.write_text("hi", encoding="utf-8")

        act = Action(type=ActionType.MOVE, target="sym_out/Sub")
        with self.assertRaises(ValueError):
            compute_validated_destination(src, act, self.watch_dir, self.trash_dir, self.data_dir)

    def test_req3_atomic_copy_exclusive_never_follows_dir_symlinks(self) -> None:
        """Req 3: atomic_copy_exclusive must NEVER follow symlinks inside directories."""
        if os.name == "nt":
            self.skipTest("POSIX symlink test")
        secret = self.base / "outside_secret.txt"
        secret.write_text("TOP_SECRET_DATA", encoding="utf-8")

        src_dir = self.watch_dir / "bundle"
        src_dir.mkdir()
        (src_dir / "normal.txt").write_text("ok", encoding="utf-8")
        (src_dir / "leak_link.txt").symlink_to(secret)

        dest_dir = self.watch_dir / "Out" / "bundle"
        digest = compute_path_digest(src_dir)
        assert digest is not None

        with self.assertRaises(RuntimeError):
            atomic_copy_exclusive(src_dir, dest_dir, digest)
        self.assertFalse((dest_dir / "leak_link.txt").exists())

    def test_req4_8_partial_copy_cleanup_verifies_identity_before_unlink(self) -> None:
        """Req 4 & 8: Cleanup after failed copy must NOT unlink if dest was replaced by external inode."""
        src = self.watch_dir / "a.txt"
        src.write_bytes(b"SOURCE_DATA")
        dest = self.watch_dir / "Out" / "a.txt"

        ext = self.base / "external_replacement.txt"
        ext.write_bytes(b"EXTERNAL_OWNER_DATA")

        def swap_during_digest(p: Path):
            if p == dest:
                os.replace(ext, dest)
                return "0" * 64
            return compute_path_digest(p)

        with patch("siftflow.core.atomic_fs.compute_path_digest", side_effect=swap_during_digest):
            with self.assertRaises(RuntimeError):
                atomic_copy_exclusive(src, dest, "f" * 64)

        self.assertTrue(dest.exists(), "Swapped external file at dest was wrongly unlinked during cleanup!")
        self.assertEqual(dest.read_bytes(), b"EXTERNAL_OWNER_DATA")

    def test_req5_undo_force_never_deletes_sole_surviving_copy_or_archive(self) -> None:
        """Req 5: Undo with force=True must NEVER delete sole surviving COPY or ARCHIVE_ZIP when src changed."""
        f_copy = self.watch_dir / "important.txt"
        f_copy.write_text("ORIGINAL_V1", encoding="utf-8")
        f_zip = self.watch_dir / "archive_me.log"
        f_zip.write_text("LOG_V1", encoding="utf-8")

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

        copy_dest = self.watch_dir / "Copies" / "important.txt"
        zip_dest = self.watch_dir / "Zips" / "out.zip"
        self.assertTrue(copy_dest.exists())
        self.assertTrue(zip_dest.exists())

        # User edits originals so copy_dest & zip_dest are the LAST known copies of V1!
        f_copy.write_text("EDITED_V2", encoding="utf-8")
        f_zip.write_text("EDITED_LOG_V2", encoding="utf-8")

        res = undo_batch(self.storage, batch.batch_id, force=True)
        self.assertEqual(res.state, "conflict")
        # Both last-known V1 versions must be preserved (either in place or quarantined), NEVER deleted!
        quarantine_dir = self.data_dir / "quarantine"
        copy_preserved = copy_dest.exists() or any(quarantine_dir.rglob("important.txt"))
        zip_preserved = zip_dest.exists() or any(quarantine_dir.rglob("out.zip"))
        self.assertTrue(copy_preserved, "Undo(force=True) deleted the sole surviving copy!")
        self.assertTrue(zip_preserved, "Undo(force=True) deleted the sole surviving archive!")

    def test_req6_authorization_binds_folders_paths_priority_and_stop_on_match(self) -> None:
        """Req 6: Destructive authorization digest must bind folders, paths, allowed_targets, priority, stop_on_match."""
        folder = WatchFolder(id="f1", name="W", path=str(self.watch_dir), recursive=False, allowed_targets=["Out"])
        rule = Rule(
            id="r1",
            name="Trash",
            folder_id="f1",
            priority=10,
            stop_on_match=True,
            conditions=[Condition(type=ConditionType.EXTENSION, value="tmp")],
            actions=[Action(type=ActionType.TRASH, target="")],
        )
        base_digest = compute_rules_digest([rule], folders=[folder])

        # Mutate folder path
        f_bad_path = folder.model_copy(update={"path": str(self.base / "Other")})
        with self.assertRaises(PermissionError):
            require_destructive_authorization([rule], allow_destructive=True, authorized_rules_digest=base_digest, folders=[f_bad_path])

        # Mutate rule priority
        r_bad_prio = rule.model_copy(update={"priority": 999})
        with self.assertRaises(PermissionError):
            require_destructive_authorization([r_bad_prio], allow_destructive=True, authorized_rules_digest=base_digest, folders=[folder])

        # Mutate stop_on_match
        r_bad_stop = rule.model_copy(update={"stop_on_match": False})
        with self.assertRaises(PermissionError):
            require_destructive_authorization([r_bad_stop], allow_destructive=True, authorized_rules_digest=base_digest, folders=[folder])

    def test_req9_legacy_migration_never_fabricates_dest_published_from_content(self) -> None:
        """Req 9: Legacy migrations must NEVER fabricate dest_published=True from content hash match."""
        legacy_db = self.base / "legacy_req9.db"
        conn = sqlite3.connect(str(legacy_db))
        conn.execute("CREATE TABLE folders (id TEXT PRIMARY KEY, name TEXT, path TEXT, recursive INTEGER, enabled INTEGER, created_at TEXT)")
        conn.execute("CREATE TABLE rules (id TEXT PRIMARY KEY, name TEXT, description TEXT, enabled INTEGER, folder_id TEXT, match_mode TEXT, conditions_json TEXT, actions_json TEXT, priority INTEGER, stop_on_match INTEGER, created_at TEXT)")
        conn.execute("CREATE TABLE batches (batch_id TEXT PRIMARY KEY, timestamp TEXT, dry_run INTEGER, folder_id TEXT, total_scanned INTEGER, total_matched INTEGER, total_executed INTEGER, total_errors INTEGER, reverted INTEGER, operations_json TEXT)")
        ops = [{
            "op_index": 0, "rule_id": "r1", "rule_name": "OldMove",
            "source_path": str(self.watch_dir / "old.txt"),
            "destination_path": str(self.watch_dir / "Out" / "old.txt"),
            "action_type": "move", "size_bytes": 5, "status": "executed", "source_sha256": "c" * 64,
        }]
        conn.execute("INSERT INTO batches VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", ("bat_old", "2026-01-01T00:00:00Z", 0, "f1", 1, 1, 1, 0, 0, json.dumps(ops)))
        conn.commit()
        conn.close()

        run_migrations(legacy_db)
        st = Storage(legacy_db)
        b = st.get_batch("bat_old")
        assert b is not None
        self.assertFalse(b.operations[0].dest_published)

        # Also check migrate_legacy_batches never fabricates dest_published=True
        out_dir = self.watch_dir / "Out2"
        out_dir.mkdir()
        dest_f = out_dir / "legacy.txt"
        dest_f.write_text("CONTENT", encoding="utf-8")
        raw_sha = sha256_single_file(dest_f)
        b2 = ExecutionBatch(
            batch_id="bat_mig2", timestamp="2026-01-01T00:00:00Z", dry_run=False, state="completed", total_executed=1,
            operations=[PlannedOperation(
                op_index=0, rule_id="r1", rule_name="OldMove",
                source_path=str(self.watch_dir / "legacy.txt"),
                destination_path=str(dest_f),
                action_type=ActionType.MOVE, size_bytes=7, status="executed",
                hash_version="v1:raw_file", source_sha256=raw_sha, dest_published=False,
            )],
        )
        self.storage.save_batch(b2)
        migrate_legacy_batches(self.storage)
        b2_after = self.storage.get_batch("bat_mig2")
        assert b2_after is not None
        self.assertFalse(b2_after.operations[0].dest_published)
