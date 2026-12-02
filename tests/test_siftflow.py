import os
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from siftflow.autostart import is_autostart_enabled, set_autostart
from siftflow.core.executor import recover_interrupted_batches, run_rules, undo_batch
from siftflow.core.i18n import t
from siftflow.core.models import (
    Action,
    ActionType,
    CollisionPolicy,
    Condition,
    ConditionType,
    ExecutionBatch,
    MatchMode,
    PlannedOperation,
    Rule,
    WatchFolder,
)
from siftflow.core.presets import build_rule_from_preset
from siftflow.core.storage import Storage
from siftflow.core.watcher import FolderWatcher
from siftflow.tray import create_tray_image
from siftflow.web.app import create_app


class TestSiftFlowProduction(unittest.TestCase):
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

    def test_sqlite_closes_handles_cleanly(self):
        """Ensure TemporaryDirectory cleanup never fails with WinError 32 due to unclosed SQLite handles."""
        with tempfile.TemporaryDirectory() as isolated_tmp:
            db = Path(isolated_tmp) / "win32_check.db"
            st = Storage(db)
            f = st.upsert_folder(WatchFolder(name="Tmp", path=str(self.watch_dir)))
            st.upsert_rule(build_rule_from_preset("preset_docs_by_year", f.id))
            st.list_rules()
            st.list_batches()
            # Explicit cleanup inside block must succeed cleanly
            db.unlink()

    def test_dry_run_parity_with_collisions(self):
        sub = self.watch_dir / "sub"
        sub.mkdir()
        f1 = self.watch_dir / "report.pdf"
        f2 = sub / "report.pdf"
        f1.write_bytes(b"first")
        f2.write_bytes(b"second")

        folder = self.storage.upsert_folder(
            WatchFolder(name="Downloads", path=str(self.watch_dir), recursive=True)
        )
        self.storage.upsert_rule(
            Rule(
                name="Collect PDFs",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="pdf")],
                actions=[Action(type=ActionType.MOVE, target="Out", collision=CollisionPolicy.RENAME_COUNTER)],
            )
        )

        dry = run_rules(
            self.storage, folder_id=folder.id, dry_run=True,
            trash_dir=self.trash_dir, backups_dir=self.backups_dir
        )
        dry_dests = sorted(op.destination_path for op in dry.operations)
        self.assertEqual(len(dry_dests), 2)
        self.assertTrue(any(d.endswith("report.pdf") for d in dry_dests))
        self.assertTrue(any(d.endswith("report (1).pdf") for d in dry_dests))
        # Files untouched
        self.assertTrue(f1.exists() and f2.exists())

        real = run_rules(
            self.storage, folder_id=folder.id, dry_run=False,
            trash_dir=self.trash_dir, backups_dir=self.backups_dir
        )
        real_dests = sorted(op.destination_path for op in real.operations)
        self.assertEqual(dry_dests, real_dests)

    def test_undo_overwrite_backup_and_chained_actions(self):
        out_dir = self.watch_dir / "Out"
        out_dir.mkdir()
        existing_dest = out_dir / "invoice.pdf"
        existing_dest.write_bytes(b"OLD_IMPORTANT_DATA")

        src = self.watch_dir / "invoice.pdf"
        src.write_bytes(b"NEW_INVOICE_DATA")

        folder = self.storage.upsert_folder(WatchFolder(name="Downloads", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Move & Overwrite",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="pdf")],
                actions=[
                    Action(type=ActionType.MOVE, target="Out", collision=CollisionPolicy.OVERWRITE),
                    Action(type=ActionType.RENAME, target="renamed_{stem}.{ext}", collision=CollisionPolicy.RENAME_COUNTER),
                ],
            )
        )

        batch = run_rules(
            self.storage, folder_id=folder.id, dry_run=False,
            trash_dir=self.trash_dir, backups_dir=self.backups_dir
        )
        self.assertEqual(batch.total_executed, 2)
        self.assertFalse(src.exists())
        self.assertTrue((out_dir / "renamed_invoice.pdf").exists())
        self.assertEqual((out_dir / "renamed_invoice.pdf").read_bytes(), b"NEW_INVOICE_DATA")

        # Undo in reverse order must restore BOTH src AND the overwritten existing_dest!
        reverted = undo_batch(self.storage, batch.batch_id)
        self.assertTrue(reverted.reverted)
        self.assertEqual(reverted.total_errors, 0)
        self.assertTrue(src.exists())
        self.assertEqual(src.read_bytes(), b"NEW_INVOICE_DATA")
        self.assertTrue(existing_dest.exists())
        self.assertEqual(existing_dest.read_bytes(), b"OLD_IMPORTANT_DATA")

    def test_undo_refuses_clobbering_occupied_source(self):
        src = self.watch_dir / "notes.txt"
        src.write_text("original", encoding="utf-8")
        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Move TXT",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.MOVE, target="Docs")],
            )
        )
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir)
        # Create a new file at original src
        src.write_text("do not overwrite me", encoding="utf-8")

        reverted = undo_batch(self.storage, batch.batch_id)
        self.assertGreater(reverted.total_errors, 0)
        self.assertEqual(src.read_text(encoding="utf-8"), "do not overwrite me")

    def test_crash_recovery_interrupted_batch(self):
        src = self.watch_dir / "draft.pdf"
        src.write_bytes(b"draft")
        dest_dir = self.watch_dir / "Archive"
        dest_dir.mkdir()
        dest = dest_dir / "draft.pdf"
        src.rename(dest)

        crashed = ExecutionBatch(
            batch_id="bat_crashed01",
            timestamp="2026-12-02T12:00:00Z",
            dry_run=False,
            state="in_progress",
            total_scanned=1,
            total_matched=1,
            total_executed=1,
            operations=[
                PlannedOperation(
                    op_index=0,
                    rule_id="rul_1",
                    rule_name="Test",
                    source_path=str(src),
                    destination_path=str(dest),
                    action_type=ActionType.MOVE,
                    size_bytes=5,
                    status="executed",
                )
            ],
        )
        self.storage.save_batch(crashed)

        recovered = recover_interrupted_batches(self.storage, auto_rollback=True)
        self.assertEqual(len(recovered), 1)
        self.assertTrue(recovered[0].reverted)
        self.assertTrue(src.exists())
        self.assertFalse(dest.exists())

    def test_anti_loop_and_recursive_exclusion(self):
        pdf = self.watch_dir / "manual.pdf"
        pdf.write_bytes(b"pdf")
        folder = self.storage.upsert_folder(
            WatchFolder(name="DL", path=str(self.watch_dir), recursive=True)
        )
        self.storage.upsert_rule(
            Rule(
                name="Sort PDF",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="pdf")],
                actions=[Action(type=ActionType.MOVE, target="Sorted")],
            )
        )
        b1 = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir)
        self.assertEqual(b1.total_executed, 1)
        self.assertTrue((self.watch_dir / "Sorted" / "manual.pdf").exists())

        # Second run must NOT move Sorted/manual.pdf into Sorted/Sorted/manual.pdf
        b2 = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir, backups_dir=self.backups_dir)
        self.assertEqual(b2.total_executed, 0)
        self.assertFalse((self.watch_dir / "Sorted" / "Sorted").exists())

    def test_api_security_and_endpoints(self):
        token = "test_secret_token_1234567890"
        app = create_app(db_path=self.db_path, api_token=token)
        client = TestClient(app)

        # Public health check works without token
        self.assertEqual(client.get("/api/health").status_code, 200)

        # Protected endpoints reject missing or wrong token
        self.assertEqual(client.get("/api/stats").status_code, 401)
        self.assertEqual(client.get("/api/stats", headers={"X-SiftFlow-Token": "wrong"}).status_code, 401)

        # Evil Host header blocked (DNS rebinding protection)
        self.assertEqual(
            client.get("/api/stats", headers={"Host": "evil.attacker.com", "X-SiftFlow-Token": token}).status_code,
            403,
        )

        # Valid token succeeds
        headers = {"X-SiftFlow-Token": token}
        f_res = client.post("/api/folders", json={"name": "Inbox", "path": str(self.watch_dir)}, headers=headers)
        self.assertEqual(f_res.status_code, 200)
        fid = f_res.json()["id"]

        p_res = client.post("/api/presets/install", json={"preset_id": "preset_docs_by_year", "folder_id": fid}, headers=headers)
        self.assertEqual(p_res.status_code, 200)

        (self.watch_dir / "doc.pdf").write_bytes(b"pdf")
        run_res = client.post("/api/execute", json={"folder_id": fid, "dry_run": False}, headers=headers)
        self.assertEqual(run_res.status_code, 200)
        self.assertEqual(run_res.json()["total_executed"], 1)

    def test_autostart_i18n_and_tray_icon(self):
        cfg_dir = self.base / "autostart_cfg"
        self.assertFalse(is_autostart_enabled(config_dir=cfg_dir))
        self.assertTrue(set_autostart(True, exec_cmd="/usr/bin/siftflow-gui", config_dir=cfg_dir))
        self.assertTrue(is_autostart_enabled(config_dir=cfg_dir))
        self.assertFalse(set_autostart(False, config_dir=cfg_dir))

        self.assertIn("SIMULACIÓN", t("dry_run", "es"))
        self.assertIn("DRY-RUN", t("dry_run", "en"))

        img = create_tray_image()
        self.assertEqual(img.size, (64, 64))


if __name__ == "__main__":
    unittest.main(verbosity=2)
