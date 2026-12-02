import os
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
import errno
import multiprocessing
from siftflow import __version__
from siftflow.core.executor import DEFAULT_STABILITY_SECONDS, _compute_path_digest, _restore_backup_safely, _sha256_single_file, migrate_legacy_batches, recover_interrupted_batches, run_rules, undo_batch
from siftflow.core.security import validate_watch_path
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



def _mp_worker(db_path_str: str, folder_id: str, trash_str: str, backups_str: str, q):
    try:
        st = Storage(db_path_str)
        b = run_rules(st, folder_id=folder_id, dry_run=False, trash_dir=Path(trash_str), backups_dir=Path(backups_str))
        q.put(("ok", b.total_executed, b.total_errors))
    except Exception as exc:
        q.put(("err", str(exc)))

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
        real_link = os.link

        def spy_move(src, dst):
            batches = self.storage.list_batches()
            self.assertEqual(len(batches), 1)
            self.assertEqual(batches[0].state, "in_progress")
            self.assertEqual(len(batches[0].operations), 1)
            self.assertEqual(batches[0].operations[0].status, "pending")
            wal_seen.append(True)
            return real_link(src, dst)

        with patch("siftflow.core.atomic_fs.os.link", side_effect=spy_move):
            batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir, allow_destructive=True)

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
        with patch("siftflow.core.atomic_fs.atomic_copy_exclusive", side_effect=SystemExit("CRASH_BEFORE_MOVE")):
            with self.assertRaises(SystemExit):
                run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir, allow_destructive=True)
        # Verify state is genuinely 'in_progress' in SQLite without manual mutation
        self.assertEqual(self.storage.list_interrupted_batches()[0].operations[0].status, "pending")
        rec1 = recover_interrupted_batches(self.storage, auto_rollback=True)
        self.assertEqual(rec1[0].state, "reverted")
        self.assertEqual(src.read_bytes(), b"NEW_DATA")
        self.assertEqual(existing.read_bytes(), b"EXISTING_DATA")

        # Stage 2: Crash AFTER stage copy & unlink, BEFORE os.replace completes
        with patch("siftflow.core.atomic_fs.os.replace", side_effect=SystemExit("CRASH_BEFORE_REPLACE")):
            with self.assertRaises(SystemExit):
                run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir, allow_destructive=True)
        self.assertTrue(src.exists())
        self.assertTrue(existing.exists())
        rec2 = recover_interrupted_batches(self.storage, auto_rollback=True)
        self.assertEqual(rec2[0].state, "reverted")
        self.assertEqual(src.read_bytes(), b"NEW_DATA")
        self.assertTrue(existing.exists())
        self.assertEqual(existing.read_bytes(), b"EXISTING_DATA")

        # Stage 3: Crash AFTER shutil.move completes, BEFORE SQLite marks op 'executed'
        real_replace = os.replace
        def crash_after_move(s, d):
            real_replace(s, d)
            raise SystemExit("CRASH_AFTER_MOVE")

        with patch("siftflow.core.atomic_fs.os.replace", side_effect=crash_after_move):
            with self.assertRaises(SystemExit):
                run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir, allow_destructive=True)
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
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir, allow_destructive=True)

        # Externally modify a.txt at destination
        dest_a = self.watch_dir / "Sorted" / "a.txt"
        dest_a.write_text("USER_EDITED_A", encoding="utf-8")

        # Undo must revert b.txt, refuse a.txt, and mark state='partially_reverted'
        part = undo_batch(self.storage, batch.batch_id)
        self.assertFalse(part.reverted)
        self.assertEqual(part.state, "conflict")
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
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir, allow_destructive=True)
        b_path = Path(batch.operations[0].backup_path)
        # Corrupt backup bytes
        b_path.write_bytes(b"CORRUPTED_BYTES")

        res = undo_batch(self.storage, batch.batch_id)
        self.assertEqual(res.state, "conflict")
        self.assertIn("mismatch", res.operations[0].message)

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
        real = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir, allow_destructive=True)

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
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir, allow_destructive=True)
        self.assertEqual(batch.total_scanned, 0)
        self.assertTrue(outside.exists())

        # Traversal on real file must error safely
        real_txt = self.watch_dir / "normal.txt"
        real_txt.write_text("ok", encoding="utf-8")
        batch2 = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir, allow_destructive=True)
        self.assertEqual(batch2.operations[0].status, "rejected")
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
        watcher = FolderWatcher(self.storage, debounce_seconds=0.08, stability_seconds=0.0, on_batch=lambda b: seen.append(b.total_executed))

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
        t1.start()
        t2.start()
        t1.join()
        t2.join()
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
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir, allow_destructive=True)
        self.assertEqual(batch.total_executed, 1)
        self.assertIsNotNone(batch.operations[0].source_sha256)
        self.assertIsNotNone(batch.operations[0].backup_sha256)

        # Modify a file inside moved directory -> undo must refuse
        (old_pkg / "sub" / "new.txt").write_text("TAMPERED", encoding="utf-8")
        part = undo_batch(self.storage, batch.batch_id)
        self.assertEqual(part.state, "conflict")
        self.assertIn("mismatch", part.operations[0].message)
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
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir, allow_destructive=True)
        b_path = Path(batch.operations[0].backup_path)
        self.assertTrue(b_path.exists())

        # Occupy src with a new file so undo_batch fails
        src.write_text("OCCUPYING_SRC", encoding="utf-8")
        res = undo_batch(self.storage, batch.batch_id)
        self.assertEqual(res.state, "conflict")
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

    def test_p0_1_empty_destination_never_deletes_cwd(self):
        """Regression: rejected COPY with destination_path='' must NEVER run rmtree on CWD."""
        cwd_dir = self.base / "safe_cwd"
        cwd_dir.mkdir()
        keep_file = cwd_dir / "precious_user_file.txt"
        keep_file.write_text("DO_NOT_DELETE", encoding="utf-8")

        src_dir = self.watch_dir / "my_folder"
        src_dir.mkdir()
        (src_dir / "a.txt").write_text("a", encoding="utf-8")

        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Invalid Copy",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.ITEM_TYPE, value="dir")],
                actions=[Action(type=ActionType.COPY, target="../../outside")],
            )
        )
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir, allow_destructive=True)
        self.assertEqual(batch.operations[0].status, "rejected")
        self.assertEqual(batch.operations[0].destination_path, "")

        old_cwd = os.getcwd()
        try:
            os.chdir(cwd_dir)
            undo_batch(self.storage, batch.batch_id)
        finally:
            os.chdir(old_cwd)

        self.assertTrue(keep_file.exists())
        self.assertEqual(keep_file.read_text(encoding="utf-8"), "DO_NOT_DELETE")

    def test_p0_2_false_recovery_both_missing_reports_conflict(self):
        src = self.watch_dir / "ghost.txt"
        src.write_text("ghost", encoding="utf-8")
        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Move Ghost",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.MOVE, target="Out")],
            )
        )
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir, allow_destructive=True)
        # Externally delete destination so BOTH src and dest are missing
        Path(batch.operations[0].destination_path).unlink()
        self.assertFalse(src.exists())

        res = undo_batch(self.storage, batch.batch_id)
        self.assertFalse(res.reverted)
        self.assertEqual(res.state, "conflict")
        self.assertEqual(res.operations[0].status, "conflict")

    def test_p0_3_unknown_zip_never_deleted(self):
        out_dir = self.watch_dir / "Zips"
        out_dir.mkdir()
        unknown_zip = out_dir / "important.zip"
        unknown_zip.write_bytes(b"PREEXISTING_UNKNOWN_ZIP")

        pending_batch = ExecutionBatch(
            batch_id="bat_unknown_zip",
            timestamp="2026-12-02T12:00:00Z",
            dry_run=False,
            state="in_progress",
            operations=[
                PlannedOperation(
                    op_index=0,
                    rule_id="r1",
                    rule_name="Zip",
                    source_path=str(self.watch_dir / "important.txt"),
                    destination_path=str(unknown_zip),
                    action_type=ActionType.ARCHIVE_ZIP,
                    size_bytes=10,
                    status="pending",
                    dest_sha256=None,
                )
            ],
        )
        self.storage.save_batch(pending_batch)
        res = recover_interrupted_batches(self.storage, auto_rollback=True)
        self.assertEqual(res[0].state, "conflict")
        self.assertTrue(unknown_zip.exists())
        self.assertEqual(unknown_zip.read_bytes(), b"PREEXISTING_UNKNOWN_ZIP")

    def test_p0_4_directory_manifest_unambiguous(self):
        d1 = self.base / "tree1"
        d2 = self.base / "tree2"
        d3 = self.base / "tree3_empty_sub"
        d1.mkdir()
        d2.mkdir()
        d3.mkdir()

        # Ambiguous boundary test: file 'a_b' vs dir 'a' / file 'b'
        (d1 / "a_b").write_bytes(b"hello")
        (d2 / "a").mkdir()
        (d2 / "a" / "b").write_bytes(b"hello")
        (d3 / "empty_dir").mkdir()

        h1 = _compute_path_digest(d1)
        h2 = _compute_path_digest(d2)
        h3 = _compute_path_digest(d3)
        self.assertIsNotNone(h1)
        self.assertNotEqual(h1, h2)
        self.assertNotEqual(h1, h3)
        self.assertNotEqual(h2, h3)

        # Symlink target difference inside directories
        s1 = self.base / "sym1"
        s1.mkdir()
        s2 = self.base / "sym2"
        s2.mkdir()
        (s1 / "lnk").symlink_to("/tmp/target_one")
        (s2 / "lnk").symlink_to("/tmp/target_two")
        self.assertNotEqual(_compute_path_digest(s1), _compute_path_digest(s2))

    def test_p0_5_interruption_during_undo_idempotent(self):
        src = self.watch_dir / "undo_crash.txt"
        src.write_text("RECOVER_ME", encoding="utf-8")
        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Move",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.MOVE, target="Out")],
            )
        )
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir, allow_destructive=True)

        real_link = os.link
        def crash_during_undo(s, d):
            real_link(s, d)
            raise SystemExit("CRASH_MID_UNDO")

        with patch("siftflow.core.atomic_fs.os.link", side_effect=crash_during_undo):
            with self.assertRaises(SystemExit):
                undo_batch(self.storage, batch.batch_id)

        # State in SQLite is genuinely 'restoring' with op 'restore_started'
        rec = recover_interrupted_batches(self.storage, auto_rollback=True)
        self.assertEqual(rec[0].state, "reverted")
        self.assertTrue(rec[0].reverted)
        self.assertTrue(src.exists())
        self.assertEqual(src.read_text(encoding="utf-8"), "RECOVER_ME")

    def test_p1_4_file_stability_skips_actively_written_file(self):
        f = self.watch_dir / "downloading.part"
        f.write_bytes(b"chunk1")
        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Move Part",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="part")],
                actions=[Action(type=ActionType.MOVE, target="Done")],
            )
        )
        stop_w = threading.Event()
        def writer():
            while not stop_w.is_set():
                with open(f, "ab") as fh:
                    fh.write(b"x")
                time.sleep(0.02)

        t_w = threading.Thread(target=writer, daemon=True)
        t_w.start()
        time.sleep(0.03)
        b_active = run_rules(self.storage, folder_id=folder.id, dry_run=False, stability_seconds=0.08, trash_dir=self.trash_dir, backups_dir=self.backups_dir)
        stop_w.set()
        t_w.join(timeout=2)
        self.assertEqual(b_active.total_executed, 0)
        self.assertTrue(f.exists())

        # Once writer stops, file is stable and moves cleanly
        b_done = run_rules(self.storage, folder_id=folder.id, dry_run=False, stability_seconds=0.05, trash_dir=self.trash_dir, backups_dir=self.backups_dir)
        self.assertEqual(b_done.total_executed, 1)

    def test_p1_8_destructive_import_requires_confirmation(self):
        token = "imp_tok_1234567890"
        client = TestClient(create_app(db_path=self.db_path, api_token=token))
        payload = {
            "folders": [{"id": "f1", "name": "DL", "path": str(self.watch_dir)}],
            "rules": [{
                "name": "Trash Old",
                "folder_id": "f1",
                "conditions": [{"type": "extension", "value": "tmp"}],
                "actions": [{"type": "trash", "target": ""}],
            }],
        }
        r1 = client.post("/api/import", json=payload, headers={"X-SiftFlow-Token": token})
        self.assertEqual(r1.status_code, 400)
        payload["confirm_destructive"] = True
        r2 = client.post("/api/import", json=payload, headers={"X-SiftFlow-Token": token})
        self.assertEqual(r2.status_code, 200)

    def test_p1_10_multiprocess_concurrency(self):
        for i in range(6):
            (self.watch_dir / f"item_{i}.txt").write_text(f"data-{i}", encoding="utf-8")
        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Move TXT",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.MOVE, target="Out")],
            )
        )
        ctx = multiprocessing.get_context("spawn")
        q = ctx.Queue()
        p1 = ctx.Process(target=_mp_worker, args=(str(self.db_path), folder.id, str(self.trash_dir), str(self.backups_dir), q))
        p2 = ctx.Process(target=_mp_worker, args=(str(self.db_path), folder.id, str(self.trash_dir), str(self.backups_dir), q))
        p1.start()
        p2.start()
        p1.join(timeout=10)
        p2.join(timeout=10)
        res = [q.get(timeout=5), q.get(timeout=5)]
        self.assertTrue(all(r[0] == "ok" for r in res))
        self.assertEqual(sum(r[1] for r in res), 6)
        self.assertEqual(len(list((self.watch_dir / "Out").glob("*.txt"))), 6)

    def test_p2_disk_full_permission_error_and_watcher_shutdown(self):
        (self.watch_dir / "a.txt").write_text("hello", encoding="utf-8")
        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Move",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.MOVE, target="Out")],
            )
        )
        with patch("siftflow.core.atomic_fs.os.link", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            b_enospc = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir, allow_destructive=True)
        self.assertEqual(b_enospc.total_errors, 1)
        self.assertTrue((self.watch_dir / "a.txt").exists())

        with patch("siftflow.core.atomic_fs.os.link", side_effect=PermissionError(errno.EACCES, "Permission denied")):
            b_perm = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir, allow_destructive=True)
        self.assertEqual(b_perm.total_errors, 1)

        # Ordered watcher shutdown during active run
        watcher = FolderWatcher(self.storage, debounce_seconds=0.02)
        watcher.schedule_folder_event(folder.id)
        watcher.stop(timeout=2.0)



    def test_reg_1_validate_watch_path_rejects_internal_data_dir(self):
        internal = self.base / "siftflow_internal"
        internal.mkdir()
        sub = internal / "backups"
        sub.mkdir()
        with self.assertRaises(ValueError):
            validate_watch_path(str(internal), data_dir=internal)
        with self.assertRaises(ValueError):
            validate_watch_path(str(sub), data_dir=internal)

    def test_reg_2_restore_backup_idempotent_when_dest_already_restored(self):
        dest = self.watch_dir / "Out" / "doc.txt"
        dest.parent.mkdir(parents=True)
        dest.write_text("RESTORED_BACKUP_CONTENT", encoding="utf-8")
        b_sha = _compute_path_digest(dest)
        op = PlannedOperation(
            op_index=0,
            rule_id="r1",
            rule_name="Overwrite",
            source_path=str(self.watch_dir / "doc.txt"),
            destination_path=str(dest),
            action_type=ActionType.MOVE,
            size_bytes=10,
            status="restore_started",
            backup_path=str(self.backups_dir / "nonexistent_already_moved"),
            backup_sha256=b_sha,
            overwritten_existing=True,
        )
        # Must succeed idempotently without raising FileNotFoundError!
        _restore_backup_safely(op, dest)
        self.assertEqual(dest.read_text(encoding="utf-8"), "RESTORED_BACKUP_CONTENT")

    def test_reg_3_stability_enabled_by_default(self):
        self.assertGreater(DEFAULT_STABILITY_SECONDS, 0.0)
        w = FolderWatcher(self.storage)
        self.assertGreater(w.stability_seconds, 0.0)

    def test_reg_4_backup_hash_mismatch_aborts_before_deleting_dest(self):
        out_dir = self.watch_dir / "Out"
        out_dir.mkdir()
        existing = out_dir / "precious.txt"
        existing.write_text("KEEP_ME_SAFE", encoding="utf-8")
        src = self.watch_dir / "precious.txt"
        src.write_text("NEW_CONTENT", encoding="utf-8")

        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Overwrite",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.MOVE, target="Out", collision=CollisionPolicy.OVERWRITE)],
            )
        )
        real_digest = _compute_path_digest
        def corrupt_backup_digest(p):
            if "backups" in str(p):
                return "0" * 64
            return real_digest(p)

        with patch("siftflow.core.backups.compute_path_digest", side_effect=corrupt_backup_digest):
            batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, stability_seconds=0.0, trash_dir=self.trash_dir, backups_dir=self.backups_dir, allow_destructive=True)
        self.assertEqual(batch.operations[0].status, "error")
        self.assertIn("Backup verification failed", batch.operations[0].message)
        # Original destination MUST NOT have been deleted!
        self.assertTrue(existing.exists())
        self.assertEqual(existing.read_text(encoding="utf-8"), "KEEP_ME_SAFE")

    def test_reg_5_legacy_raw_sha256_undo_compatibility(self):
        out_dir = self.watch_dir / "Out"
        out_dir.mkdir()
        src = self.watch_dir / "legacy.txt"
        dest = out_dir / "legacy.txt"
        dest.write_text("LEGACY_V1_DATA", encoding="utf-8")
        raw_sha = _sha256_single_file(dest)

        legacy_batch = ExecutionBatch(
            batch_id="bat_legacy_v11",
            timestamp="2026-12-01T10:00:00Z",
            dry_run=False,
            state="completed",
            total_executed=1,
            operations=[
                PlannedOperation(
                    op_index=0,
                    rule_id="r1",
                    rule_name="Legacy",
                    source_path=str(src),
                    destination_path=str(dest),
                    action_type=ActionType.MOVE,
                    size_bytes=14,
                    status="executed",
                    hash_version="v1:raw_file",
                    source_sha256=raw_sha,
                    dest_published=True,
                )
            ],
        )
        self.storage.save_batch(legacy_batch)
        res = undo_batch(self.storage, "bat_legacy_v11")
        self.assertEqual(res.state, "reverted")
        self.assertTrue(src.exists())
        self.assertEqual(src.read_text(encoding="utf-8"), "LEGACY_V1_DATA")

    def test_reg_6_cli_centralized_import_validation(self):
        import json
        import subprocess
        cfg = self.base / "bad_import.json"
        cfg.write_text(json.dumps({
            "folders": [{"id": "f1", "name": "DL", "path": str(self.watch_dir)}],
            "rules": [{"name": "Trash", "folder_id": "f1", "conditions": [{"type": "extension", "value": "tmp"}], "actions": [{"type": "trash", "target": ""}]}],
        }), encoding="utf-8")
        r_fail = subprocess.run(
            [sys.executable, "-m", "siftflow.cli", "--db", str(self.db_path), "import", str(cfg)],
            cwd=str(Path(__file__).resolve().parent.parent),
            capture_output=True, text=True
        )
        self.assertNotEqual(r_fail.returncode, 0)
        r_ok = subprocess.run(
            [sys.executable, "-m", "siftflow.cli", "--db", str(self.db_path), "import", str(cfg), "--yes"],
            cwd=str(Path(__file__).resolve().parent.parent),
            capture_output=True, text=True
        )
        self.assertEqual(r_ok.returncode, 0)

    def test_reg_8_interruption_during_restore_of_overwritten_file(self):
        out_dir = self.watch_dir / "Out"
        out_dir.mkdir()
        existing = out_dir / "over.txt"
        existing.write_text("OLD_BACKUP", encoding="utf-8")
        src = self.watch_dir / "over.txt"
        src.write_text("NEW_FILE", encoding="utf-8")

        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Overwrite",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.MOVE, target="Out", collision=CollisionPolicy.OVERWRITE)],
            )
        )
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, stability_seconds=0.0, trash_dir=self.trash_dir, backups_dir=self.backups_dir, allow_destructive=True)

        real_link = os.link
        calls = {"n": 0}
        def crash_after_backup_restore(s, d):
            calls["n"] += 1
            real_link(s, d)
            if calls["n"] == 2:
                raise SystemExit("CRASH_AFTER_BACKUP_RESTORED_BEFORE_SQLITE")

        with patch("siftflow.core.atomic_fs.os.link", side_effect=crash_after_backup_restore):
            with self.assertRaises(SystemExit):
                undo_batch(self.storage, batch.batch_id)

        # Now recover idempotently: both src and existing are already on disk!
        rec = recover_interrupted_batches(self.storage, auto_rollback=True)
        self.assertEqual(rec[0].state, "reverted")
        self.assertTrue(rec[0].reverted)
        self.assertEqual(src.read_text(encoding="utf-8"), "NEW_FILE")
        self.assertEqual(existing.read_text(encoding="utf-8"), "OLD_BACKUP")

    def test_crit_1_copy_and_zip_undo_preserves_sole_surviving_copy(self):
        src_copy = self.watch_dir / "sole_copy.txt"
        src_copy.write_text("IMPORTANT_DATA", encoding="utf-8")
        src_zip = self.watch_dir / "sole_zip.txt"
        src_zip.write_text("ZIP_DATA", encoding="utf-8")

        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Copy TXT",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.NAME_CONTAINS, value="sole_copy")],
                actions=[Action(type=ActionType.COPY, target="Copies")],
            )
        )
        self.storage.upsert_rule(
            Rule(
                name="Zip TXT",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.NAME_CONTAINS, value="sole_zip")],
                actions=[Action(type=ActionType.ARCHIVE_ZIP, target="Zips")],
            )
        )
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, stability_seconds=0.0, trash_dir=self.trash_dir, backups_dir=self.backups_dir)
        copy_dest = self.watch_dir / "Copies" / "sole_copy.txt"
        zip_dest = self.watch_dir / "Zips" / "sole_zip.zip"
        self.assertTrue(copy_dest.exists() and zip_dest.exists())

        # Case A: Original copy source deleted, original zip source modified
        src_copy.unlink()
        src_zip.write_text("MODIFIED_ORIGINAL", encoding="utf-8")

        res = undo_batch(self.storage, batch.batch_id)
        self.assertEqual(res.state, "conflict")
        self.assertFalse(res.reverted)
        # BOTH sole surviving copies MUST remain intact!
        self.assertTrue(copy_dest.exists())
        self.assertEqual(copy_dest.read_text(encoding="utf-8"), "IMPORTANT_DATA")
        self.assertTrue(zip_dest.exists())

    def test_crit_4_centralized_destructive_authorization(self):
        (self.watch_dir / "old.tmp").write_text("x", encoding="utf-8")
        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Trash TMP",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="tmp")],
                actions=[Action(type=ActionType.TRASH)],
            )
        )
        # Engine blocks destructive execution without allow_destructive=True
        with self.assertRaises(PermissionError):
            run_rules(self.storage, folder_id=folder.id, dry_run=False, stability_seconds=0.0, allow_destructive=False)

        # API blocks without allow_destructive=true
        tok = "auth_tok_1234567890"
        client = TestClient(create_app(db_path=self.db_path, api_token=tok))
        r = client.post("/api/execute", json={"folder_id": folder.id, "dry_run": False, "stability_seconds": 0.0, "allow_destructive": False}, headers={"X-SiftFlow-Token": tok})
        self.assertEqual(r.status_code, 400)

        # CLI blocks without --yes
        import subprocess
        cli_res = subprocess.run(
            [sys.executable, "-m", "siftflow.cli", "--db", str(self.db_path), "run", "--stability-seconds", "0"],
            cwd=str(Path(__file__).resolve().parent.parent),
            capture_output=True, text=True,
        )
        self.assertNotEqual(cli_res.returncode, 0)

    def test_crit_5_toctou_external_change_before_destructive_op(self):
        out_dir = self.watch_dir / "Out"
        out_dir.mkdir()
        existing = out_dir / "race.txt"
        existing.write_text("ORIG_DEST", encoding="utf-8")
        src = self.watch_dir / "race.txt"
        src.write_text("SRC_DATA", encoding="utf-8")

        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Overwrite",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.MOVE, target="Out", collision=CollisionPolicy.OVERWRITE)],
            )
        )
        # Simulate external modification of 'src' during backup creation (right before TOCTOU check)
        from siftflow.core.atomic_fs import atomic_copy_exclusive as real_ace
        def tamper_src(s, d, exp):
            res = real_ace(s, d, exp)
            src.write_text("TAMPERED_MID_FLIGHT", encoding="utf-8")
            return res

        with patch("siftflow.core.backups.atomic_copy_exclusive", side_effect=tamper_src):
            run_rules(self.storage, folder_id=folder.id, dry_run=False, stability_seconds=0.0, allow_destructive=True, trash_dir=self.trash_dir, backups_dir=self.backups_dir)

        # Destination was NOT overwritten with tampered file; original dest remains!
        self.assertTrue(existing.exists())
        self.assertEqual(existing.read_text(encoding="utf-8"), "ORIG_DEST")

    def test_high_1_cli_undo_conflict_exits_nonzero(self):
        import subprocess
        src = self.watch_dir / "cli_conf.txt"
        src.write_text("DATA", encoding="utf-8")
        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Copy",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.COPY, target="Copies")],
            )
        )
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, stability_seconds=0.0)
        src.unlink()
        res = subprocess.run(
            [sys.executable, "-m", "siftflow.cli", "--db", str(self.db_path), "undo", batch.batch_id],
            cwd=str(Path(__file__).resolve().parent.parent),
            capture_output=True, text=True,
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("conflict", res.stdout.lower())

    def test_high_2_3_system_subdirs_and_nonexistent_folder_creation(self):
        if os.name != "nt":
            with self.assertRaises(ValueError):
                validate_watch_path("/etc/ssh")
        new_valid = self.base / "brand_new_watch_folder"
        resolved = validate_watch_path(str(new_valid))
        self.assertEqual(resolved, new_valid.resolve())

    def test_high_4_5_legacy_dir_migration_and_export_version(self):
        out_dir = self.watch_dir / "Out"
        out_dir.mkdir(parents=True)
        moved_file = out_dir / "legacy_file.txt"
        moved_file.write_text("LEGACY_FILE", encoding="utf-8")
        raw_hash = _sha256_single_file(moved_file)
        src_file = self.watch_dir / "legacy_file.txt"

        legacy_batch = ExecutionBatch(
            batch_id="bat_legacy_file_v11",
            timestamp="2026-12-01T10:00:00Z",
            dry_run=False,
            state="completed",
            total_executed=1,
            operations=[
                PlannedOperation(
                    op_index=0,
                    rule_id="r1",
                    rule_name="Legacy File",
                    source_path=str(src_file),
                    destination_path=str(moved_file),
                    action_type=ActionType.MOVE,
                    size_bytes=11,
                    status="executed",
                    hash_version="v1:raw_file",
                    source_sha256=raw_hash,
                )
            ],
        )
        self.storage.save_batch(legacy_batch)
        migrated_count = migrate_legacy_batches(self.storage)
        self.assertEqual(migrated_count, 1)
        upgraded = self.storage.get_batch("bat_legacy_file_v11")
        self.assertEqual(upgraded.operations[0].hash_version, "v2:manifest")
        self.assertEqual(upgraded.operations[0].source_sha256, _compute_path_digest(moved_file))

        res = undo_batch(self.storage, "bat_legacy_file_v11")
        # Req 9: Legacy migration never fabricates dest_published=True from content match, so Undo preserves moved_file as conflict
        self.assertEqual(res.state, "conflict")
        self.assertTrue(moved_file.exists())

        exported = self.storage.export_config()
        self.assertEqual(exported["version"], __version__)

if __name__ == "__main__":
    unittest.main(verbosity=2)
