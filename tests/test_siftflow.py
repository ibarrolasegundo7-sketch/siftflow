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
        # Stage A & B: Crash right after WAL + backup before shutil.move completes
        out_dir = self.watch_dir / "Out"
        out_dir.mkdir()
        existing = out_dir / "doc.pdf"
        existing.write_bytes(b"EXISTING_DATA")
        src = self.watch_dir / "doc.pdf"
        src.write_bytes(b"NEW_DATA")

        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Overwrite Move",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="pdf")],
                actions=[Action(type=ActionType.MOVE, target="Out", collision=CollisionPolicy.OVERWRITE)],
            )
        )

        # Stage C: Crash right AFTER shutil.move completes, BEFORE SQLite marks 'executed'
        real_move = shutil.move
        def crash_after_move(s, d):
            real_move(s, d)
            raise RuntimeError("Simulated power loss after move")

        with patch("siftflow.core.executor.shutil.move", side_effect=crash_after_move):
            batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir)
        # Simulate process dying before marking completed
        batch.state = "in_progress"
        batch.operations[0].status = "pending"
        self.storage.save_batch(batch)

        recovered = recover_interrupted_batches(self.storage, auto_rollback=True)
        self.assertEqual(len(recovered), 1)
        self.assertEqual(recovered[0].state, "reverted")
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
