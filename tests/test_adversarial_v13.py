import json
import os
import random
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from siftflow.core.atomic_fs import atomic_move_no_clobber
from siftflow.core.executor import migrate_legacy_batches, recover_interrupted_batches, run_rules, undo_batch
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
from siftflow.core.storage import Storage
from siftflow.core.watcher import FolderWatcher
from siftflow.web.app import create_app


class TestAdversarialV13(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.watch_dir = self.base / "Watch"
        self.watch_dir.mkdir()
        self.db_path = self.base / "adv.db"
        self.trash_dir = self.base / "trash"
        self.backups_dir = self.base / "backups"
        self.storage = Storage(self.db_path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_p0_01_legacy_dir_hash_never_upgraded_or_used_for_destructive_undo(self):
        out_dir = self.watch_dir / "Out"
        moved_dir = out_dir / "pkg"
        moved_dir.mkdir(parents=True)
        (moved_dir / "data.txt").write_text("USER_DATA", encoding="utf-8")
        src_dir = self.watch_dir / "pkg"

        batch = ExecutionBatch(
            batch_id="bat_leg_dir",
            timestamp="2026-12-01T00:00:00Z",
            dry_run=False,
            state="completed",
            total_executed=1,
            operations=[
                PlannedOperation(
                    op_index=0,
                    rule_id="r1",
                    rule_name="LegDir",
                    source_path=str(src_dir),
                    destination_path=str(moved_dir),
                    action_type=ActionType.MOVE,
                    size_bytes=9,
                    status="executed",
                    hash_version="v1:legacy_dir",
                    source_sha256="deadbeef" * 8,
                )
            ],
        )
        self.storage.save_batch(batch)
        self.assertEqual(migrate_legacy_batches(self.storage), 0)

        res = undo_batch(self.storage, "bat_leg_dir")
        self.assertEqual(res.state, "conflict")
        self.assertTrue((moved_dir / "data.txt").exists())

    def test_p0_02_missing_hash_blocked_even_with_bounded_force(self):
        out_dir = self.watch_dir / "Zips"
        out_dir.mkdir()
        zfile = out_dir / "data.zip"
        zfile.write_bytes(b"SOLE_ZIP")
        src = self.watch_dir / "data.txt"
        src.write_bytes(b"SRC")

        batch = ExecutionBatch(
            batch_id="bat_no_hash",
            timestamp="2026-12-01T00:00:00Z",
            dry_run=False,
            state="completed",
            operations=[
                PlannedOperation(
                    op_index=0,
                    rule_id="r1",
                    rule_name="NoHash",
                    source_path=str(src),
                    destination_path=str(zfile),
                    action_type=ActionType.ARCHIVE_ZIP,
                    size_bytes=3,
                    status="executed",
                    hash_version="none",
                    source_sha256=None,
                    dest_sha256=None,
                )
            ],
        )
        self.storage.save_batch(batch)
        res = undo_batch(self.storage, "bat_no_hash", force=True)
        self.assertEqual(res.state, "conflict")
        self.assertTrue(zfile.exists())

    def test_p0_03_atomic_no_clobber_concurrent_destination(self):
        src = self.watch_dir / "item.txt"
        src.write_text("MY_NEW_FILE", encoding="utf-8")
        out_dir = self.watch_dir / "Out"
        out_dir.mkdir()
        target = out_dir / "item.txt"

        # Simulate external process creating 'target' concurrently right when atomic_move_no_clobber runs
        target.write_text("EXTERNAL_PROCESS_FILE", encoding="utf-8")
        digest = compute_path_digest(src)
        with self.assertRaises(FileExistsError):
            atomic_move_no_clobber(src, target, digest)
        # External file MUST NOT be overwritten, and src MUST remain intact!
        self.assertEqual(target.read_text(encoding="utf-8"), "EXTERNAL_PROCESS_FILE")
        self.assertEqual(src.read_text(encoding="utf-8"), "MY_NEW_FILE")

    def test_p0_05_destination_inside_source_and_unauthorized_roots(self):
        d = self.watch_dir / "project_dir"
        d.mkdir()
        (d / "a.txt").write_text("x", encoding="utf-8")

        folder = self.storage.upsert_folder(
            WatchFolder(
                name="DL",
                path=str(self.watch_dir),
                allowed_targets=[str(self.watch_dir / "AllowedOut")],
            )
        )
        # Rule 1: destination inside source directory
        self.storage.upsert_rule(
            Rule(
                name="Self-nested",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.ITEM_TYPE, value="dir")],
                actions=[Action(type=ActionType.MOVE, target="project_dir/nested")],
            )
        )
        b1 = run_rules(self.storage, folder_id=folder.id, dry_run=False, stability_seconds=0.0)
        self.assertEqual(b1.operations[0].status, "rejected")
        self.assertIn("inside source", b1.operations[0].message)

        # Rule 2: absolute target outside authorized roots
        outside = self.base / "UnauthorizedOutside"
        outside.mkdir()
        f_txt = self.watch_dir / "note.txt"
        f_txt.write_text("hi", encoding="utf-8")
        self.storage.upsert_rule(
            Rule(
                name="OutsideAbs",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.MOVE, target=str(outside))],
            )
        )
        b2 = run_rules(self.storage, folder_id=folder.id, dry_run=False, stability_seconds=0.0)
        rejected = [o for o in b2.operations if o.rule_name == "OutsideAbs"]
        self.assertEqual(rejected[0].status, "rejected")
        self.assertTrue(f_txt.exists())

    def test_p0_07_sqlite_v10_fixture_migration_with_backup_and_dups(self):
        v10_db = self.base / "legacy_v10.db"
        conn = sqlite3.connect(str(v10_db))
        conn.executescript(
            """
            CREATE TABLE folders (id TEXT PRIMARY KEY, name TEXT, path TEXT, recursive INTEGER, enabled INTEGER, created_at TEXT);
            CREATE TABLE rules (id TEXT PRIMARY KEY, name TEXT, description TEXT, enabled INTEGER, folder_id TEXT, match_mode TEXT, conditions_json TEXT, actions_json TEXT, priority INTEGER, stop_on_match INTEGER, created_at TEXT);
            CREATE TABLE batches (batch_id TEXT PRIMARY KEY, timestamp TEXT, dry_run INTEGER, folder_id TEXT, total_scanned INTEGER, total_matched INTEGER, total_executed INTEGER, total_errors INTEGER, reverted INTEGER, operations_json TEXT);
            """
        )
        legacy_ops = [
            {"rule_id": "r1", "rule_name": "Old", "source_path": "/tmp/a", "destination_path": "/tmp/b", "action_type": "move", "size_bytes": 5, "status": "executed"},
            {"op_index": 0, "rule_id": "r1", "rule_name": "Dup", "source_path": "/tmp/c", "destination_path": "/tmp/d", "action_type": "move", "size_bytes": 5, "status": "executed", "source_sha256": "abc"},
        ]
        conn.execute(
            "INSERT INTO batches VALUES ('bat_v10', '2026-01-01T00:00:00Z', 0, 'f1', 2, 2, 2, 0, 0, ?)",
            (json.dumps(legacy_ops),),
        )
        conn.commit()
        conn.close()

        st = Storage(v10_db)
        # Pre-migration backup must exist
        backups = list(self.base.glob("legacy_v10.db.bak.*"))
        self.assertEqual(len(backups), 1)
        b = st.get_batch("bat_v10")
        self.assertIsNotNone(b)
        self.assertEqual(len(b.operations), 2)
        self.assertEqual(len({o.op_index for o in b.operations}), 2)
        self.assertEqual(b.operations[0].hash_version, "none")
        self.assertEqual(b.operations[1].hash_version, "v1:raw_file")

    def test_phase7_real_sigkill_abrupt_termination_recovery(self):
        if os.name == "nt":
            self.skipTest("SIGKILL subprocess test is POSIX-specific")
        for i in range(5):
            (self.watch_dir / f"f{i}.txt").write_text(f"payload-{i}", encoding="utf-8")
        folder = self.storage.upsert_folder(WatchFolder(name="DL", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Move TXT",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.MOVE, target="Out")],
            )
        )
        env = os.environ.copy()
        env["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent)
        script = f"""
import os, signal, time
from pathlib import Path
from siftflow.core.storage import Storage
from siftflow.core.executor import run_rules
st = Storage({str(self.db_path)!r})
import shutil
orig = os.link
def kill_on_third(s, d):
    kill_on_third.n += 1
    orig(s, d)
    if kill_on_third.n == 2:
        os.kill(os.getpid(), signal.SIGKILL)
kill_on_third.n = 0
os.link = kill_on_third
run_rules(st, folder_id={folder.id!r}, dry_run=False, stability_seconds=0.0, trash_dir=Path({str(self.trash_dir)!r}), backups_dir=Path({str(self.backups_dir)!r}))
"""
        proc = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True)
        self.assertNotEqual(proc.returncode, 0)

        # Recover from real SIGKILL crash: all 5 original files must be back at watch_dir with exact contents!
        recovered = recover_interrupted_batches(self.storage, auto_rollback=True)
        self.assertEqual(len(recovered), 1)
        self.assertEqual(recovered[0].state, "reverted")
        for i in range(5):
            p = self.watch_dir / f"f{i}.txt"
            self.assertTrue(p.exists(), f"Missing {p}")
            self.assertEqual(p.read_text(encoding="utf-8"), f"payload-{i}")

    def test_phase7_adversarial_randomized_invariants(self):
        rng = random.Random(42)
        expected_contents: dict[str, bytes] = {}
        unrelated = self.watch_dir / "keep_unrelated.md"
        unrelated.write_bytes(b"UNRELATED_DATA")

        for i in range(25):
            name = f"file {i} a:b.txt" if i % 2 == 0 else f"doc_{i}.txt"
            data = os.urandom(rng.randint(10, 512))
            (self.watch_dir / name).write_bytes(data)
            expected_contents[name] = data

        folder = self.storage.upsert_folder(WatchFolder(name="Rnd", path=str(self.watch_dir)))
        self.storage.upsert_rule(
            Rule(
                name="Move TXT",
                folder_id=folder.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.MOVE, target="Out/{year}")],
            )
        )
        batch = run_rules(self.storage, folder_id=folder.id, dry_run=False, stability_seconds=0.0)
        self.assertEqual(batch.total_executed, 25)
        self.assertEqual(unrelated.read_bytes(), b"UNRELATED_DATA")

        res = undo_batch(self.storage, batch.batch_id)
        self.assertEqual(res.state, "reverted")
        # Independent ground-truth check of every single file's bytes
        for name, data in expected_contents.items():
            self.assertEqual((self.watch_dir / name).read_bytes(), data)
        self.assertEqual(unrelated.read_bytes(), b"UNRELATED_DATA")

    def test_phase8_origin_and_referer_csrf_guard(self):
        tok = "csrf_tok_1234567890"
        client = TestClient(create_app(db_path=self.db_path, api_token=tok))
        self.assertEqual(
            client.get("/api/stats", headers={"X-SiftFlow-Token": tok, "Origin": "https://evil.example"}).status_code,
            403,
        )
        self.assertEqual(
            client.get("/api/stats", headers={"X-SiftFlow-Token": tok, "Referer": "https://evil.example/x"}).status_code,
            403,
        )
        self.assertEqual(
            client.get("/api/stats", headers={"X-SiftFlow-Token": tok, "Origin": "http://127.0.0.1:8765"}).status_code,
            200,
        )

    def test_phase5_watcher_error_isolation_and_deleted_folder(self):
        missing_dir = self.base / "DeletedDir"
        f_ok = self.storage.upsert_folder(WatchFolder(name="OK", path=str(self.watch_dir)))
        f_gone = self.storage.upsert_folder(WatchFolder(name="Gone", path=str(missing_dir)))
        # Destructive rule on f_ok without allow_destructive -> records error in recent_errors without crashing watcher!
        self.storage.upsert_rule(
            Rule(
                name="Trash",
                folder_id=f_ok.id,
                conditions=[Condition(type=ConditionType.EXTENSION, value="txt")],
                actions=[Action(type=ActionType.TRASH)],
            )
        )
        (self.watch_dir / "a.txt").write_text("hi", encoding="utf-8")
        watcher = FolderWatcher(self.storage, stability_seconds=0.0, allow_destructive=False)
        watcher.poll_once()
        self.assertGreaterEqual(len(watcher.recent_errors), 1)
        self.assertIn("authorization", watcher.recent_errors[-1]["error"].lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)
