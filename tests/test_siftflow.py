import os
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from siftflow.core.executor import run_rules, undo_batch
from siftflow.core.models import (
    Action,
    ActionType,
    CollisionPolicy,
    Condition,
    ConditionType,
    MatchMode,
    Rule,
    WatchFolder,
)
from siftflow.core.presets import build_rule_from_preset
from siftflow.core.storage import Storage
from siftflow.core.watcher import FolderWatcher
from siftflow.web.app import create_app


class TestSiftFlowEngine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.watch_dir = self.base / "Downloads"
        self.watch_dir.mkdir()
        self.db_path = self.base / "test.db"
        self.trash_dir = self.base / "trash"
        self.storage = Storage(self.db_path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_dry_run_execute_and_undo(self):
        pdf = self.watch_dir / "factura_luz_2026.pdf"
        pdf.write_bytes(b"%PDF-1.4 sample invoice")
        img = self.watch_dir / "captura.png"
        img.write_bytes(b"PNGDATA")

        folder = self.storage.upsert_folder(WatchFolder(name="Downloads", path=str(self.watch_dir)))
        rule = self.storage.upsert_rule(
            Rule(
                name="Facturas PDF",
                folder_id=folder.id,
                match_mode=MatchMode.ALL,
                conditions=[
                    Condition(type=ConditionType.EXTENSION, value="pdf"),
                    Condition(type=ConditionType.NAME_CONTAINS, value="factura"),
                ],
                actions=[
                    Action(
                        type=ActionType.MOVE,
                        target="Finanzas/{year}",
                        collision=CollisionPolicy.RENAME_COUNTER,
                    )
                ],
            )
        )
        self.assertTrue(rule.id.startswith("rul_"))

        # Dry run must NOT move files
        dry = run_rules(self.storage, folder_id=folder.id, dry_run=True, trash_dir=self.trash_dir)
        self.assertEqual(dry.total_matched, 1)
        self.assertEqual(dry.total_executed, 0)
        self.assertTrue(pdf.exists())

        # Real execution moves PDF, leaves PNG untouched
        real = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir)
        self.assertEqual(real.total_executed, 1)
        self.assertFalse(pdf.exists())
        self.assertTrue(img.exists())
        dest_file = Path(real.operations[0].destination_path)
        self.assertTrue(dest_file.exists())

        # Undo restores PDF to original path
        reverted = undo_batch(self.storage, real.batch_id)
        self.assertTrue(reverted.reverted)
        self.assertTrue(pdf.exists())
        self.assertFalse(dest_file.exists())

    def test_collision_counter_and_archive_zip(self):
        folder = self.storage.upsert_folder(WatchFolder(name="Logs", path=str(self.watch_dir)))
        log1 = self.watch_dir / "app.log"
        log1.write_text("ERROR something happened\n" * 100, encoding="utf-8")

        self.storage.upsert_rule(
            Rule(
                name="Comprimir logs",
                folder_id=folder.id,
                conditions=[
                    Condition(type=ConditionType.EXTENSION, value="log"),
                    Condition(type=ConditionType.CONTENT_CONTAINS, value="ERROR"),
                ],
                actions=[Action(type=ActionType.ARCHIVE_ZIP, target="Archives")],
            )
        )
        b1 = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir)
        self.assertEqual(b1.total_executed, 1)
        self.assertTrue((self.watch_dir / "Archives" / "app.zip").exists())

        # Second run creates app (1).zip without overwriting
        b2 = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir)
        self.assertEqual(b2.total_executed, 1)
        self.assertTrue((self.watch_dir / "Archives" / "app (1).zip").exists())

    def test_age_filter_and_safe_trash(self):
        folder = self.storage.upsert_folder(WatchFolder(name="Installers", path=str(self.watch_dir)))
        old_deb = self.watch_dir / "old_app.deb"
        old_deb.write_bytes(b"deb")
        old_ts = time.time() - (45 * 86400)
        os.utime(old_deb, (old_ts, old_ts))

        rule = build_rule_from_preset("preset_old_installers", folder.id)
        self.storage.upsert_rule(rule)

        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, trash_dir=self.trash_dir)
        self.assertEqual(batch.total_executed, 1)
        self.assertFalse(old_deb.exists())
        self.assertTrue((self.trash_dir / "old_app.deb").exists())

        undo_batch(self.storage, batch.batch_id)
        self.assertTrue(old_deb.exists())

    def test_watcher_poll_once(self):
        folder = self.storage.upsert_folder(WatchFolder(name="Watch", path=str(self.watch_dir)))
        self.storage.upsert_rule(build_rule_from_preset("preset_images_media", folder.id))
        pic = self.watch_dir / "diagram.png"
        pic.write_bytes(b"png")

        watcher = FolderWatcher(self.storage, interval_seconds=0.1)
        batches = watcher.poll_once()
        self.assertEqual(len(batches), 1)
        self.assertFalse(pic.exists())

    def test_api_endpoints_and_export_import(self):
        app = create_app(db_path=self.db_path)
        client = TestClient(app)

        res = client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "ok")

        f_res = client.post("/api/folders", json={"name": "Inbox", "path": str(self.watch_dir)})
        self.assertEqual(f_res.status_code, 200)
        fid = f_res.json()["id"]

        p_res = client.post("/api/presets/install", json={"preset_id": "preset_docs_by_year", "folder_id": fid})
        self.assertEqual(p_res.status_code, 200)

        (self.watch_dir / "manual.pdf").write_bytes(b"pdf")
        run_res = client.post("/api/execute", json={"folder_id": fid, "dry_run": False})
        self.assertEqual(run_res.status_code, 200)
        self.assertEqual(run_res.json()["total_executed"], 1)

        exp = client.get("/api/export").json()
        self.assertEqual(len(exp["folders"]), 1)
        self.assertEqual(len(exp["rules"]), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
