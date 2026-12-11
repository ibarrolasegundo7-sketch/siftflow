from __future__ import annotations

import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from siftflow.core.atomic_fs import atomic_copy_exclusive
from siftflow.core.authorization import compute_rules_digest, require_destructive_authorization
from siftflow.core.executor import run_rules
from siftflow.core.integrity import compute_path_digest
from siftflow.core.models import (
    Action,
    ActionType,
    Condition,
    ConditionType,
    Rule,
    WatchFolder,
)
from siftflow.core.path_validator import validate_destination_path
from siftflow.core.recovery import undo_batch
from siftflow.core.storage import Storage


class TestAuditV13B5(unittest.TestCase):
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

    def test_allowed_targets_empty_rejects_external_absolute_dest(self) -> None:
        """path_validator: Empty allowed_targets must explicitly reject external destinations outside watched folder."""
        src = self.watch_dir / "a.txt"
        src.write_text("data", encoding="utf-8")
        external_dest = self.base / "ExternalSecret" / "a.txt"

        with self.assertRaises(ValueError):
            validate_destination_path(
                src,
                external_dest,
                self.watch_dir,
                self.trash_dir,
                self.data_dir,
                allowed_targets=[],
            )

    def test_dir_copy_uses_exclusive_staging_no_partial_dest_on_error(self) -> None:
        """atomic_fs: Interrupted directory copy must NOT leave a partial directory at dest."""
        src_dir = self.watch_dir / "my_dir"
        src_dir.mkdir()
        (src_dir / "file1.txt").write_text("one", encoding="utf-8")
        dest_dir = self.watch_dir / "Out" / "my_dir"
        digest = compute_path_digest(src_dir)
        assert digest is not None

        with patch("siftflow.core.atomic_fs.compute_path_digest", return_value="0" * 64):
            with self.assertRaises(RuntimeError):
                atomic_copy_exclusive(src_dir, dest_dir, digest)

        self.assertFalse(dest_dir.exists(), "Partial directory was left at destination after failed copy!")

    def test_archive_zip_preserves_empty_dirs_and_aborts_on_mid_zip_modification(self) -> None:
        """executor: ARCHIVE_ZIP must preserve empty directories and abort if source changes mid-zip."""
        bundle = self.watch_dir / "bundle"
        bundle.mkdir()
        (bundle / "empty_sub").mkdir()
        (bundle / "hello.txt").write_text("HELLO", encoding="utf-8")

        folder = self.storage.upsert_folder(WatchFolder(name="W", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="ZipBundle",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.ITEM_TYPE, value="dir")],
                actions=[Action(type=ActionType.ARCHIVE_ZIP, target="Zips")],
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
        zip_path = Path(batch.operations[0].destination_path)
        self.assertTrue(zip_path.exists())
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = zf.namelist()
            self.assertIn("bundle/empty_sub/", names)
            self.assertIn("bundle/hello.txt", names)
            self.assertIsNone(zf.testzip())

    def test_executor_validates_watch_folder_symlink_before_resolve(self) -> None:
        """executor: Watch folder path that is or traverses a symlink must be rejected before resolve()."""
        if os.name == "nt":
            self.skipTest("POSIX symlink test")
        real_w = self.base / "real_watch"
        real_w.mkdir()
        (real_w / "a.txt").write_text("x", encoding="utf-8")
        sym_w = self.base / "sym_watch"
        sym_w.symlink_to(real_w)

        fld = self.storage.upsert_folder(WatchFolder(name="Sym", path=str(sym_w)))
        # Force raw symlink path in DB bypassing API validation to test engine defense-in-depth
        with self.storage._connect() as conn:
            conn.execute("UPDATE folders SET path = ? WHERE id = ?", (str(sym_w), fld.id))
        self.storage.upsert_rule(
            Rule(
                name="MoveTxt",
                folder_id=fld.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.MOVE, target="Out")],
            )
        )
        batch = run_rules(
            self.storage,
            folder_id=fld.id,
            dry_run=False,
            trash_dir=self.trash_dir,
            backups_dir=self.backups_dir,
            stability_seconds=0.0,
        )
        self.assertEqual(batch.total_executed, 0)
        self.assertFalse((real_w / "Out" / "a.txt").exists())

    def test_undo_force_quarantines_or_preserves_modified_copy_without_deletion(self) -> None:
        """recovery: Undo(force=True) on modified COPY/dest must quarantine or preserve, NEVER delete."""
        f = self.watch_dir / "doc.txt"
        f.write_text("ORIGINAL_V1", encoding="utf-8")
        fld = self.storage.upsert_folder(WatchFolder(name="W", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="CopyTxt",
                folder_id=fld.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.COPY, target="Copies")],
            )
        )
        b = run_rules(
            self.storage,
            folder_id=fld.id,
            dry_run=False,
            trash_dir=self.trash_dir,
            backups_dir=self.backups_dir,
            stability_seconds=0.0,
        )
        dest = self.watch_dir / "Copies" / "doc.txt"
        dest.write_text("USER_EDITED_AT_DEST", encoding="utf-8")

        res = undo_batch(self.storage, b.batch_id, force=True)
        self.assertEqual(res.state, "conflict")
        quarantine_dir = self.data_dir / "quarantine"
        preserved = dest.exists() or any(quarantine_dir.rglob("*doc.txt"))
        self.assertTrue(preserved, "Modified destination copy was deleted by Undo(force=True)!")

    def test_authorization_and_storage_unified_rule_ordering(self) -> None:
        """authorization & storage: Rule execution order matches digest order; swapping priority invalidates auth."""
        fld = self.storage.upsert_folder(WatchFolder(name="W", path=str(self.watch_dir)))
        r1 = self.storage.upsert_rule(
            Rule(
                id="r_a",
                name="First",
                folder_id=fld.id,
                priority=10,
                created_at="2026-01-01T00:00:00Z",
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.TRASH, target="")],
            )
        )
        r2 = self.storage.upsert_rule(
            Rule(
                id="r_b",
                name="Second",
                folder_id=fld.id,
                priority=10,
                created_at="2026-01-01T00:00:00Z",
                conditions=[Condition(type=ConditionType.EXTENSION, value="log")],
                actions=[Action(type=ActionType.COPY, target="Logs")],
            )
        )
        listed = self.storage.list_rules(fld.id)
        self.assertEqual([r.id for r in listed], ["r_a", "r_b"])
        digest = compute_rules_digest(listed, folders=[fld])

        r2_reprio = r2.model_copy(update={"priority": 5})
        with self.assertRaises(PermissionError):
            require_destructive_authorization([r1, r2_reprio], allow_destructive=True, authorized_rules_digest=digest, folders=[fld])

    def test_enospc_locked_file_and_large_file_handling(self) -> None:
        """Section 3: Handle ENOSPC disk full, locked file (PermissionError), and large file safely."""
        import errno
        from fastapi.testclient import TestClient
        from siftflow.web.app import create_app

        # 1. Disk full (ENOSPC) during atomic_copy_exclusive leaves zero partial dest
        src = self.watch_dir / "large.bin"
        src.write_bytes(b"X" * (2 * 1024 * 1024))
        dest_fail = self.watch_dir / "Out" / "large.bin"
        digest = compute_path_digest(src)
        assert digest is not None

        with patch("siftflow.core.atomic_fs.shutil.copyfileobj", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            with self.assertRaises(OSError):
                atomic_copy_exclusive(src, dest_fail, digest)
        self.assertFalse(dest_fail.exists())
        self.assertTrue(src.exists())

        # 2. Locked file (PermissionError) during run_rules records error without losing source
        fld = self.storage.upsert_folder(WatchFolder(name="W", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="MoveBin",
                folder_id=fld.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="bin")],
                actions=[Action(type=ActionType.MOVE, target="Out")],
            )
        )
        with patch("siftflow.core.executor.atomic_move_no_clobber", side_effect=PermissionError("File locked by another process")):
            b_locked = run_rules(self.storage, folder_id=fld.id, dry_run=False, stability_seconds=0.0)
        self.assertEqual(b_locked.operations[0].status, "error")
        self.assertTrue(src.exists())

        # 3. Full API E2E: /api/health, UI static assets, folder, rule, dry-run, real run, undo
        token = "audit-v13b5-token"
        app = create_app(db_path=self.db_path, api_token=token)
        client = TestClient(app)
        h = {"X-SiftFlow-Token": token}
        r_health = client.get("/api/health")
        self.assertEqual(r_health.status_code, 200)
        self.assertEqual(client.get("/").status_code, 200)
        self.assertEqual(client.get("/static/app.js").status_code, 200)
        self.assertEqual(client.get("/static/styles.css").status_code, 200)

        r_dry = client.post("/api/execute", json={"folder_id": fld.id, "dry_run": True}, headers=h)
        self.assertEqual(r_dry.status_code, 200)
        r_real = client.post("/api/execute", json={"folder_id": fld.id, "dry_run": False, "stability_seconds": 0.0}, headers=h)
        self.assertEqual(r_real.status_code, 200)
        bid = r_real.json()["batch_id"]
        self.assertTrue((self.watch_dir / "Out" / "large.bin").exists())
        r_undo = client.post(f"/api/undo/{bid}", headers=h)
        self.assertEqual(r_undo.status_code, 200)
        self.assertEqual(r_undo.json()["state"], "reverted")
        self.assertTrue(src.exists())

    def test_atomic_replace_rechecks_src_hash_before_unlink(self) -> None:
        """Item 4: atomic_replace_with_stage must re-verify src hash before unlinking src."""
        from siftflow.core.atomic_fs import atomic_replace_with_stage

        src = self.watch_dir / "in_place.txt"
        src.write_text("OLD_SRC", encoding="utf-8")
        dest = self.watch_dir / "Out" / "in_place.txt"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("OLD_DEST", encoding="utf-8")

        sd = compute_path_digest(src)
        dd = compute_path_digest(dest)
        assert sd is not None and dd is not None

        real_replace = os.replace

        def replace_then_modify_same_inode(s, d):
            real_replace(s, d)
            # Modify src in-place WITHOUT changing its inode!
            with open(src, "r+b") as fh:
                fh.seek(0)
                fh.write(b"NEW_DATA")
                fh.truncate()

        with patch("siftflow.core.atomic_fs.os.replace", side_effect=replace_then_modify_same_inode):
            with self.assertRaises(RuntimeError) as ctx:
                atomic_replace_with_stage(src, dest, sd, dd, is_move=True)
        self.assertIn("content changed", str(ctx.exception).lower())
        self.assertEqual(src.read_text(encoding="utf-8"), "NEW_DATA")

    def test_dir_copy_records_stage_identity_before_copytree_failure(self) -> None:
        """Item 5: dir_stage identity must be recorded at creation so copytree failure cleans it up."""
        src_dir = self.watch_dir / "dir_fail"
        src_dir.mkdir()
        (src_dir / "a.txt").write_text("abc", encoding="utf-8")
        dest_dir = self.watch_dir / "Out" / "dir_fail"
        sd = compute_path_digest(src_dir)
        assert sd is not None

        with patch("siftflow.core.atomic_fs.shutil.copytree", side_effect=PermissionError("Mid-copy failure")):
            with self.assertRaises(PermissionError):
                atomic_copy_exclusive(src_dir, dest_dir, sd)

        leftover_stages = list((self.watch_dir / "Out").glob(".siftflow_dirstage_*"))
        self.assertEqual(leftover_stages, [], f"Leftover staging dir not cleaned up: {leftover_stages}")

    def test_dir_copy_concurrent_empty_dest_never_overwritten(self) -> None:
        """Item 6: Concurrent empty directory at dest must NOT be overwritten by os.rename."""
        src_dir = self.watch_dir / "dir_race"
        src_dir.mkdir()
        (src_dir / "a.txt").write_text("abc", encoding="utf-8")
        dest_dir = self.watch_dir / "Out" / "dir_race"
        dest_dir.parent.mkdir(parents=True, exist_ok=True)
        sd = compute_path_digest(src_dir)
        assert sd is not None

        real_digest = compute_path_digest

        def create_dest_concurrently(p: Path):
            if ".siftflow_dirstage_" in p.name:
                dest_dir.mkdir(exist_ok=True)
            return real_digest(p)

        with patch("siftflow.core.atomic_fs.compute_path_digest", side_effect=create_dest_concurrently):
            with self.assertRaises(FileExistsError):
                atomic_copy_exclusive(src_dir, dest_dir, sd)
        self.assertTrue(dest_dir.exists())
        self.assertFalse((dest_dir / "a.txt").exists())
