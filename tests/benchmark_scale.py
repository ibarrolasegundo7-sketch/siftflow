"""Hardware-dependent scale benchmark (separated from deterministic CI functional tests)."""
import tempfile
import time
import unittest
from pathlib import Path

from siftflow.core.executor import run_rules
from siftflow.core.models import Action, ActionType, Condition, ConditionType, Rule, WatchFolder
from siftflow.core.storage import Storage


class BenchmarkSiftFlowScale(unittest.TestCase):
    def test_dry_run_2000_files_benchmark(self):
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
                    name="Dry Scan 2000",
                    folder_id=folder.id,
                    conditions=[Condition(type=ConditionType.EXTENSION, value="log")],
                    actions=[Action(type=ActionType.MOVE, target="Logs")],
                )
            )
            t0 = time.monotonic()
            batch = run_rules(st, folder_id=folder.id, dry_run=True)
            elapsed = time.monotonic() - t0
            print(f"\n[Benchmark] 2000-file dry-run completed in {elapsed:.3f}s")
            self.assertEqual(batch.total_matched, 2000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
