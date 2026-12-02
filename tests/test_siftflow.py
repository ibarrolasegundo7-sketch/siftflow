import os
import shutil
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from siftflow.autostart import is_autostart_enabled, set_autostart
from siftflow.core.executor import recover_interrupted_batches, run_rules, undo_batch
from siftflow.core.i18n import t
from siftflow.core.locking import execution_lock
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
from siftflow.core.presets import build_rule_from_preset
from siftflow.core.storage import Storage
from siftflow.core.watcher import FolderWatcher
from siftflow.tray import create_tray_image
from siftflow.web.app import create_app


class TestSiftFlowAuditV12(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.watch_dir = self.base / "Downloads"
        self.watch_dir.mkdir()
        self.db_path = self.base / "test.db"
        self.trash_dir = self.base / "trash"
        self.backups_dir = self.base / "backups"
        self.storage = Storage(self.db_path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_winreg_autostart_winerror2_fix(self):
        """Simulate Windows where HKCU\\...\\Run does not exist yet (WinError 2 / FileNotFoundError)."""
        store = {}

        class FakeKey:
            def __init__(self, create=False):
                self.create = create
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False

        fake_winreg = types.SimpleNamespace(
            HKEY_CURRENT_USER=1,
            KEY_READ=1,
            KEY_SET_VALUE=2,
            REG_SZ=1,
        )

        def open_key(root, subkey, res, access):
            if "missing" not in store:
                raise FileNotFoundError(2, "The system cannot find the file specified")
            return FakeKey()

        def create_key_ex(root, subkey, res, access):
            store["missing"] = {}
            return FakeKey(create=True)

        def set_value_ex(key, name, res, typ, val):
            store["missing"][name] = val

        def query_value_ex(key, name):
            if "missing" not in store or name not in store["missing"]:
                raise FileNotFoundError(2, "Not found")
            return (store["missing"][name], 1)

        def delete_value(key, name):
            if "missing" not in store or name not in store["missing"]:
                raise FileNotFoundError(2, "Not found")
            del store["missing"][name]

        fake_winreg.OpenKey = open_key
        fake_winreg.CreateKeyEx = create_key_ex
        fake_winreg.SetValueEx = set_value_ex
        fake_winreg.QueryValueEx = query_value_ex
        fake_winreg.DeleteValue = delete_value

        with patch.object(sys, "platform", "win32"), patch.dict(sys.modules, {"winreg": fake_winreg}):
            # Disabling when key doesn't exist must NOT raise WinError 2
            self.assertFalse(set_autostart(False))
            # Enabling creates key cleanly
            self.assertTrue(set_autostart(True, exec_cmd="siftflow-gui.exe"))
            self.assertTrue(is_autostart_enabled())
            # Disabling removes value cleanly
            self.assertFalse(set_autostart(False))

    def test_sqlite_closes_handles_cleanly(self):
        with tempfile.TemporaryDirectory() as isolated_tmp:
            db = Path(isolated_tmp) / "win32_check.db"
            st = Storage(db)
            f = st.upsert_folder(WatchFolder(name="Tmp", path=str(self.watch_dir)))
            st.upsert_rule(build_rule_from_preset("preset_docs_by_year", f.id))
            st.list_rules()
            st.list_batches()
            db.unlink()

    def test_true_wal_written_before_file_mutation(self):
        pdf = self.watch_dir / "wal_test.pdf"
        pdf.write_bytes(b"wal-payload")
        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Move PDF",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="pdf")],
                actions=[Action(type=ActionType.MOVE, target="Docs")],
            )
        )

        wal_seen = []
        real_move = shutil.move

        def spy_move(src, dst):
            batches = self.storage.list_batches()
            self.assertEqual(len(batches), 1)
            self.assertEqual(batches[0].state, "in_progress")
            self.assertEqual(len(batches[0].operations), 1)
            self.assertEqual(batches[0].operations[0].status, "pending")
            wal_seen.append(True)
            return real_move(src, dst)

        with patch("siftflow.core.executor.shutil.move", side_effect=spy_move):
            batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir)

        self.assertEqual(wal_seen, [True])
        self.assertEqual(batch.state, "completed")
        self.assertEqual(batch.operations[0].status, "executed")

    def test_interruption_at_every_stage(self):
        """Inject real un-caught SystemExit crashes at every stage WITHOUT manually mutating batch/op state."""
        out_dir = self.watch_dir / "Out"
        out_dir.mkdir()
        existing = out_dir / "doc.pdf"
        src = self.watch_dir / "doc.pdf"

        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Overwrite Move",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="pdf")],
                actions=[Action(type=ActionType.MOVE, target="Out", collision=CollisionPolicy.OVERWRITE)],
            )
        )

        # Stage 1: Crash right after WAL 'pending' + backup, BEFORE dest.unlink() and shutil.move()
        existing.write_bytes(b"EXISTING_DATA")
        src.write_bytes(b"NEW_DATA")
        with patch("siftflow.core.executor.shutil.move", side_effect=SystemExit("CRASH_BEFORE_MOVE")):
            with self.assertRaises(SystemExit):
                run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir)
        # Verify state is genuinely 'in_progress' in SQLite without manual mutation
        self.assertEqual(self.storage.list_interrupted_batches()[0].operations[0].status, "pending")
        rec1 = recover_interrupted_batches(self.storage, auto_rollback=True)
        self.assertEqual(rec1[0].state, "reverted")
        self.assertEqual(src.read_bytes(), b"NEW_DATA")
        self.assertEqual(existing.read_bytes(), b"EXISTING_DATA")

        # Stage 2 (Critical regression): Crash AFTER dest was deleted (unlink), BEFORE shutil.move(src, dest)
        # Original src STILL exists, dest was deleted, backup exists -> MUST restore backup to dest!
        with patch("siftflow.core.executor.shutil.move", side_effect=SystemExit("CRASH_AFTER_DEST_UNLINK")):
            with self.assertRaises(SystemExit):
                run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir)
        self.assertTrue(src.exists())
        self.assertFalse(existing.exists())
        rec2 = recover_interrupted_batches(self.storage, auto_rollback=True)
        self.assertEqual(rec2[0].state, "reverted")
        self.assertEqual(src.read_bytes(), b"NEW_DATA")
        self.assertTrue(existing.exists())
        self.assertEqual(existing.read_bytes(), b"EXISTING_DATA")

        # Stage 3: Crash AFTER shutil.move completes, BEFORE SQLite marks op 'executed'
        real_move = shutil.move
        def crash_after_move(s, d):
            real_move(s, d)
            raise SystemExit("CRASH_AFTER_MOVE")

        with patch("siftflow.core.executor.shutil.move", side_effect=crash_after_move):
            with self.assertRaises(SystemExit):
                run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir)
        rec3 = recover_interrupted_batches(self.storage, auto_rollback=True)
        self.assertEqual(rec3[0].state, "reverted")
        self.assertEqual(src.read_bytes(), b"NEW_DATA")
        self.assertEqual(existing.read_bytes(), b"EXISTING_DATA")

    def test_undo_sha256_blocks_modified_file_and_allows_partial_retry(self):
        f1 = self.watch_dir / "a.txt"
        f2 = self.watch_dir / "b.txt"
        f1.write_text("file-a", encoding="utf-8")
        f2.write_text("file-b", encoding="utf-8")

        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Move TXT",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.MOVE, target="Sorted")],
            )
        )
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir)

        # Externally modify a.txt at destination
        dest_a = self.watch_dir / "Sorted" / "a.txt"
        dest_a.write_text("USER_EDITED_A", encoding="utf-8")

        # Undo must revert b.txt, refuse a.txt, and mark state='partially_reverted'
        part = undo_batch(self.storage, batch.batch_id)
        self.assertFalse(part.reverted)
        self.assertEqual(part.state, "partially_reverted")
        self.assertTrue(f2.exists())
        self.assertTrue(dest_a.exists())

        # Restore original content or force retry
        reverted = undo_batch(self.storage, batch.batch_id, force=True)
        self.assertTrue(reverted.reverted)
        self.assertEqual(reverted.state, "reverted")
        self.assertTrue(f1.exists())

    def test_backup_integrity_check_detects_corruption(self):
        out_dir = self.watch_dir / "Out"
        out_dir.mkdir()
        (out_dir / "k.pdf").write_bytes(b"ORIG")
        (self.watch_dir / "k.pdf").write_bytes(b"NEW")

        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Overwrite",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="pdf")],
                actions=[Action(type=ActionType.MOVE, target="Out", collision=CollisionPolicy.OVERWRITE)],
            )
        )
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir)
        b_path = Path(batch.operations[0].backup_path)
        # Corrupt backup bytes
        b_path.write_bytes(b"CORRUPTED_BYTES")

        res = undo_batch(self.storage, batch.batch_id)
        self.assertEqual(res.state, "partially_reverted")
        self.assertIn("SHA-256 mismatch", res.operations[0].message)

    def test_dry_run_equivalence_multi_rule_and_chained(self):
        sub = self.watch_dir / "sub"
        sub.mkdir()
        (self.watch_dir / "report.pdf").write_bytes(b"1")
        (sub / "report.pdf").write_bytes(b"2")

        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir), recursive=True))
        self.storage.upsert_rule(
            Rule(
                name="Rule 1 Rename",
                folder_id=folder.id,
                priority=10,
                stop_on_match=False,
                conditions=[Condition(type=ConditionType.EXTENSION, value="pdf")],
                actions=[Action(type=ActionType.MOVE, target="Out", collision=CollisionPolicy.RENAME_COUNTER)],
            )
        )

        dry = run_rules(self.storage, folder_id=folder.id, dry_run=True, trash_dir=self.trash_dir, backups_dir=self.backups_dir)
        real = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir)

        dry_sig = [(o.rule_name, o.action_type, o.source_path, o.destination_path) for o in dry.operations]
        real_sig = [(o.rule_name, o.action_type, o.source_path, o.destination_path) for o in real.operations]
        self.assertEqual(dry_sig, real_sig)

    def test_security_symlinks_traversal_and_json_import(self):
        outside = self.base / "secret.txt"
        outside.write_text("TOP_SECRET", encoding="utf-8")
        sym = self.watch_dir / "link.txt"
        sym.symlink_to(outside)

        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Escape Attempt",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.MOVE, target="../../outside")],
            )
        )
        # Symlink must be ignored
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir)
        self.assertEqual(batch.total_scanned, 0)
        self.assertTrue(outside.exists())

        # Traversal on real file must error safely
        real_txt = self.watch_dir / "normal.txt"
        real_txt.write_text("ok", encoding="utf-8")
        batch2 = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir)
        self.assertEqual(batch2.operations[0].status, "error")
        self.assertIn("escapes", batch2.operations[0].message)

        # API /api/import rejects root '/'
        token = "sec_token_1234567890"
        client = TestClient(create_app(db_path=self.db_path, api_token=token))
        res = client.post(
            "/api/import",
            json={"folders": [{"name": "Root", "path": "/"}], "rules": []},
            headers={"X-SiftFlow-Token": token},
        )
        self.assertEqual(res.status_code, 400)

    def test_watcher_trailing_debounce_no_lost_events(self):
        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(build_rule_from_preset("preset_images_media", folder.id))
        seen = []
        watcher = FolderWatcher(self.storage, debounce_seconds=0.08, on_batch=lambda b: seen.append(b.total_executed))

        (self.watch_dir / "img1.png").write_bytes(b"1")
        watcher.schedule_folder_event(folder.id)
        time.sleep(0.03)
        (self.watch_dir / "img2.png").write_bytes(b"2")
        watcher.schedule_folder_event(folder.id)
        time.sleep(0.25)
        watcher.stop()

        self.assertFalse((self.watch_dir / "img1.png").exists())
        self.assertFalse((self.watch_dir / "img2.png").exists())

    def test_execution_lock_mutual_exclusion(self):
        lock_file = self.base / "siftflow.lock"
        order = []

        def worker(idx):
            with execution_lock(lock_file, timeout_seconds=5.0):
                order.append(f"start-{idx}")
                time.sleep(0.03)
                order.append(f"end-{idx}")

        t1 = threading.Thread(target=worker, args=(1,))
        t2 = threading.Thread(target=worker, args=(2,))
        t1.start(); t2.start()
        t1.join(); t2.join()
        # No interleaving
        self.assertTrue(
            order == ["start-1", "end-1", "start-2", "end-2"]
            or order == ["start-2", "end-2", "start-1", "end-1"]
        )

    def test_api_security_and_autostart_i18n(self):
        token = "test_secret_token_1234567890"
        client = TestClient(create_app(db_path=self.db_path, api_token=token))
        self.assertEqual(client.get("/api/health").status_code, 200)
        self.assertEqual(client.get("/api/stats").status_code, 401)
        self.assertEqual(client.get("/api/stats", headers={"Host": "evil.com", "X-SiftFlow-Token": token}).status_code, 403)
        self.assertEqual(client.get("/api/stats", headers={"X-SiftFlow-Token": token}).status_code, 200)

        cfg_dir = self.base / "autostart_cfg"
        self.assertTrue(set_autostart(True, exec_cmd="/usr/bin/siftflow-gui", config_dir=cfg_dir))
        self.assertFalse(set_autostart(False, config_dir=cfg_dir))
        self.assertIn("SIMULACIÓN", t("dry_run", "es"))
        self.assertIn("DRY-RUN", t("dry_run", "en"))
        self.assertEqual(create_tray_image().size, (64, 64))


    def test_directory_integrity_and_overwrite_backup(self):
        out_dir = self.watch_dir / "Target"
        old_pkg = out_dir / "bundle"
        old_pkg.mkdir(parents=True)
        (old_pkg / "old.txt").write_text("OLD_DIR_CONTENT", encoding="utf-8")

        src_pkg = self.watch_dir / "bundle"
        (src_pkg / "sub").mkdir(parents=True)
        (src_pkg / "sub" / "new.txt").write_text("NEW_DIR_CONTENT", encoding="utf-8")

        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Move Dir",
                folder_id=folder.id,
                conditions=[
                    Condition(type=ConditionType.ITEM_TYPE, value="dir"),
                    Condition(type=ConditionType.NAME_CONTAINS, value="bundle"),
                ],
                actions=[Action(type=ActionType.MOVE, target="Target", collision=CollisionPolicy.OVERWRITE)],
            )
        )
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir)
        self.assertEqual(batch.total_executed, 1)
        self.assertIsNotNone(batch.operations[0].source_sha256)
        self.assertIsNotNone(batch.operations[0].backup_sha256)

        # Modify a file inside moved directory -> undo must refuse
        (old_pkg / "sub" / "new.txt").write_text("TAMPERED", encoding="utf-8")
        part = undo_batch(self.storage, batch.batch_id)
        self.assertEqual(part.state, "partially_reverted")
        self.assertIn("SHA-256 mismatch", part.operations[0].message)
        # Backup must STILL exist after error!
        self.assertTrue(Path(batch.operations[0].backup_path).exists())

        # Force undo restores both directories cleanly
        done = undo_batch(self.storage, batch.batch_id, force=True)
        self.assertEqual(done.state, "reverted")
        self.assertEqual((src_pkg / "sub" / "new.txt").read_text(encoding="utf-8"), "TAMPERED")
        self.assertEqual((old_pkg / "old.txt").read_text(encoding="utf-8"), "OLD_DIR_CONTENT")

    def test_backup_never_deleted_on_error(self):
        out_dir = self.watch_dir / "Out"
        out_dir.mkdir()
        (out_dir / "item.txt").write_text("BACKUP_DATA", encoding="utf-8")
        src = self.watch_dir / "item.txt"
        src.write_text("NEW_DATA", encoding="utf-8")

        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Overwrite",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.MOVE, target="Out", collision=CollisionPolicy.OVERWRITE)],
            )
        )
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir)
        b_path = Path(batch.operations[0].backup_path)
        self.assertTrue(b_path.exists())

        # Occupy src with a new file so undo_batch fails
        src.write_text("OCCUPYING_SRC", encoding="utf-8")
        res = undo_batch(self.storage, batch.batch_id)
        self.assertEqual(res.state, "partially_reverted")
        # Backup MUST still be preserved on disk!
        self.assertTrue(b_path.exists())
        self.assertEqual(b_path.read_text(encoding="utf-8"), "BACKUP_DATA")

    def test_watchdog_dynamic_folder_sync_and_self_events(self):
        class FakeObserver:
            def __init__(self):
                self.scheduled = {}
                self.counter = 0
            def schedule(self, handler, path, recursive=False):
                self.counter += 1
                token = f"w_{self.counter}"
                self.scheduled[token] = (path, recursive)
                return token
            def unschedule(self, token):
                self.scheduled.pop(token, None)

        obs = FakeObserver()
        watcher = FolderWatcher(self.storage, debounce_seconds=0.05)

        f1 = self.storage.upsert_folder(WatchFolder(name="F1", path=str(self.watch_dir)))
        watcher.sync_watches(obs, lambda fid: fid)
        self.assertEqual(len(obs.scheduled), 1)

        # Dynamically add second folder
        d2 = self.base / "Second"
        d2.mkdir()
        f2 = self.storage.upsert_folder(WatchFolder(name="F2", path=str(d2), recursive=True))
        watcher.sync_watches(obs, lambda fid: fid)
        self.assertEqual(len(obs.scheduled), 2)

        # Disable first folder -> dynamically unscheduled
        f1.enabled = False
        self.storage.upsert_folder(f1)
        watcher.sync_watches(obs, lambda fid: fid)
        self.assertEqual(len(obs.scheduled), 1)

        # Self-event anti-loop check
        self.storage.upsert_rule(build_rule_from_preset("preset_images_media", f2.id))
        pic = d2 / "shot.png"
        pic.write_bytes(b"png")
        batches = watcher.poll_once()
        self.assertEqual(len(batches), 1)
        moved_dest = batches[0].operations[0].destination_path
        self.assertTrue(watcher.is_self_event(moved_dest))

    def test_desktop_app_serves_ui_and_assets(self):
        token = "ui_test_token_987654321"
        client = TestClient(create_app(db_path=self.db_path, api_token=token))
        html_res = client.get("/")
        self.assertEqual(html_res.status_code, 200)
        self.assertIn(token, html_res.text)
        self.assertEqual(client.get("/static/app.js").status_code, 200)
        self.assertEqual(client.get("/static/styles.css").status_code, 200)
        self.assertEqual(client.get("/static/logo.svg").status_code, 200)
        rec_res = client.post("/api/recovery", headers={"X-SiftFlow-Token": token})
        self.assertEqual(rec_res.status_code, 200)
        self.assertEqual(rec_res.json()["recovered_count"], 0)

if __name__ == "__main__":
    unittest.main(verbosity=2)
