"""Hardware-dependent scale benchmarks (Dry-Run AND Real Execution with 2,000 files)."""
import tempfile
import time
import unittest
from pathlib import Path

from siftflow.core.executor import run_rules
from siftflow.core.models import Action, ActionType, Condition, ConditionType, Rule, WatchFolder
from siftflow.core.storage import Storage


class BenchmarkSiftFlowScale(unittest.TestCase):
    def test_2000_files_dry_run_and_real_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            watch_dir = base / "Big"
            watch_dir.mkdir()
            for i in range(2000):
                (watch_dir / f"f_{i:04d}.log").write_bytes(b"1")

            st = Storage(base / "bench.db")
            folder = st.upsert_folder(WatchFolder(name="Big", path=str(watch_dir)))
            st.upsert_rule(
                Rule(
                    name="Move 2000 Logs",
                    folder_id=folder.id,
                    conditions=[Condition(type=ConditionType.EXTENSION, value="log")],
                    actions=[Action(type=ActionType.MOVE, target="Logs")],
                )
            )

            t0 = time.monotonic()
            dry = run_rules(st, folder_id=folder.id, dry_run=True)
            dry_elapsed = time.monotonic() - t0

            t1 = time.monotonic()
            real = run_rules(st, folder_id=folder.id, dry_run=False, stability_seconds=0.10)
            real_elapsed = time.monotonic() - t1

            print(f"\n[Benchmark] 2000-file Dry-Run: {dry_elapsed:.3f}s | Real Execution (with 0.10s grouped stability): {real_elapsed:.3f}s")
            self.assertEqual(dry.total_matched, 2000)
            self.assertEqual(real.total_executed, 2000)
            self.assertEqual(len(list((watch_dir / "Logs").glob("*.log"))), 2000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
