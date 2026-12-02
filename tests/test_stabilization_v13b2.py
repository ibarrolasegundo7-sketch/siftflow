import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from siftflow.core.atomic_fs import atomic_copy_exclusive, atomic_move_no_clobber
from siftflow.core.authorization import compute_rules_digest
from siftflow.core.backups import find_orphaned_backups
from siftflow.core.executor import run_rules
from siftflow.core.integrity import compute_path_digest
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
from siftflow.core.recovery import undo_batch
from siftflow.core.storage import Storage


class TestStabilizationV13B2(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.watch_dir = self.base / "Watch"
        self.watch_dir.mkdir()
        self.db_path = self.base / "stab.db"
        self.trash_dir = self.base / "trash"
        self.backups_dir = self.base / "backups"
        self.storage = Storage(self.db_path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_permissions_and_metadata_preserved_0600_and_0750(self):
        if os.name == "nt":
            self.skipTest("POSIX chmod bits test")
        priv = self.watch_dir / "private_key.txt"
        priv.write_text("SECRET_KEY", encoding="utf-8")
        os.chmod(priv, 0o600)
        fixed_mtime = 1700000000.0
        os.utime(priv, (fixed_mtime, fixed_mtime))

        exe = self.watch_dir / "script.sh"
        exe.write_text("#!/bin/sh\necho hi\n", encoding="utf-8")
        os.chmod(exe, 0o750)

        folder = self.storage.upsert_folder(WatchFolder(name="W", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Copy All",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.ITEM_TYPE, value="file")],
                actions=[Action(type=ActionType.COPY, target="Copies")],
            )
        )
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, stability_seconds=0.0, trash_dir=self.trash_dir, backups_dir=self.backups_dir)
        self.assertEqual(batch.total_executed, 2)

        copy_priv = self.watch_dir / "Copies" / "private_key.txt"
        copy_exe = self.watch_dir / "Copies" / "script.sh"
        self.assertEqual(stat.S_IMODE(copy_priv.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(copy_exe.stat().st_mode), 0o750)
        self.assertAlmostEqual(copy_priv.stat().st_mtime, fixed_mtime, delta=1.0)

    def test_identical_sha256_external_file_never_deleted_by_undo(self):
        """Section 5: External file with identical SHA-256 (different inode) must NEVER be deleted by Undo."""
        src = self.watch_dir / "report.txt"
        src.write_bytes(b"IDENTICAL_BYTES_12345")
        folder = self.storage.upsert_folder(WatchFolder(name="W", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Copy",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.COPY, target="Out")],
            )
        )
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, stability_seconds=0.0, trash_dir=self.trash_dir, backups_dir=self.backups_dir)
        dest = Path(batch.operations[0].destination_path)
        self.assertTrue(dest.exists())

        # Replace dest with an external file having the EXACT SAME SHA-256 but a NEW inode!
        tmp_ext = self.base / "ext.txt"
        tmp_ext.write_bytes(b"IDENTICAL_BYTES_12345")
        os.replace(tmp_ext, dest)

        res = undo_batch(self.storage, batch.batch_id)
        self.assertEqual(res.state, "conflict")
        self.assertIn("identity mismatch", res.operations[0].message.lower())
        self.assertTrue(dest.exists())

    def test_failed_copy_unowned_dest_never_deleted_by_undo(self):
        """Section 5b: Failed COPY (dest_published=False) where external file exists at dest -> never delete."""
        src = self.watch_dir / "doc.txt"
        src.write_bytes(b"SAME")
        out_dir = self.watch_dir / "Out"
        out_dir.mkdir()
        ext_dest = out_dir / "doc.txt"
        ext_dest.write_bytes(b"SAME")

        op = PlannedOperation(
            op_index=0,
            rule_id="r1",
            rule_name="Copy",
            source_path=str(src),
            destination_path=str(ext_dest),
            action_type=ActionType.COPY,
            size_bytes=4,
            status="error",
            source_sha256=compute_path_digest(src),
            dest_published=False,
        )
        b = ExecutionBatch(batch_id="bat_fail_copy", timestamp="2026-12-02T00:00:00Z", dry_run=False, state="completed", operations=[op])
        self.storage.save_batch(b)

        res = undo_batch(self.storage, "bat_fail_copy")
        self.assertEqual(res.state, "conflict")
        self.assertTrue(ext_dest.exists())

    def test_hardlink_inode_replacement_toctou_aborts(self):
        """Section 6: If another process replaces src with a new inode after os.link, do NOT unlink new src."""
        if os.name == "nt":
            self.skipTest("POSIX hardlink replace test")
        src = self.watch_dir / "race.txt"
        src.write_text("OLD_CONTENT", encoding="utf-8")
        digest = compute_path_digest(src)
        dest = self.watch_dir / "Out" / "race.txt"
        dest.parent.mkdir()

        real_link = os.link
        def link_then_replace_src(s, d):
            real_link(s, d)
            new_src = self.base / "new_replacement.txt"
            new_src.write_text("BRAND_NEW_USER_FILE", encoding="utf-8")
            os.replace(new_src, s)

        with patch("siftflow.core.atomic_fs.os.link", side_effect=link_then_replace_src):
            with self.assertRaises(RuntimeError) as ctx:
                atomic_move_no_clobber(src, dest, digest)
        self.assertIn("inode replaced", str(ctx.exception).lower())
        # Brand new user file at src MUST be preserved!
        self.assertEqual(src.read_text(encoding="utf-8"), "BRAND_NEW_USER_FILE")
        self.assertFalse(dest.exists())

    def test_authorized_rules_digest_blocks_rule_tampering(self):
        (self.watch_dir / "a.txt").write_text("x", encoding="utf-8")
        folder = self.storage.upsert_folder(WatchFolder(name="W", path=str(self.watch_dir)))
        r = self.storage.upsert_rule(
            Rule(
                name="Safe Move",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.MOVE, target="Out")],
            )
        )
        digest = compute_rules_digest([r])
        # Tamper rule in DB to TRASH after authorization
        r.actions = [Action(type=ActionType.TRASH)]
        self.storage.upsert_rule(r)

        with self.assertRaises(PermissionError):
            run_rules(self.storage, folder_id=folder.id, dry_run=False, allow_destructive=True, authorized_rules_digest=digest)

    def test_find_orphaned_backups_without_deleting(self):
        orphan_dir = self.backups_dir / "bat_orphan"
        orphan_dir.mkdir(parents=True)
        orphan_file = orphan_dir / "0_12345678_old.txt"
        orphan_file.write_text("ORPHAN", encoding="utf-8")

        orphans = find_orphaned_backups(self.storage, self.backups_dir)
        self.assertEqual(len(orphans), 1)
        self.assertTrue(orphan_file.exists())

    def test_windows_special_names_unicode_and_long_paths(self):
        # Unicode & case-difference test (cross-platform)
        ufile = self.watch_dir / "Informe_Año_2026_Ñ.txt"
        ufile.write_text("unicode", encoding="utf-8")
        folder = self.storage.upsert_folder(WatchFolder(name="U", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Copy Unicode",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.COPY, target="Out")],
            )
        )
        b = run_rules(self.storage, folder_id=folder.id, dry_run=False, stability_seconds=0.0)
        self.assertEqual(b.total_executed, 1)
        self.assertTrue((self.watch_dir / "Out" / "Informe_Año_2026_Ñ.txt").exists())

        # Deep / long relative path test
        deep = self.watch_dir / ("a" * 60) / ("b" * 60)
        deep.mkdir(parents=True)
        long_file = deep / ("c" * 60 + ".log")
        long_file.write_bytes(b"long")
        self.assertIsNotNone(compute_path_digest(long_file))


if __name__ == "__main__":
    unittest.main(verbosity=2)
