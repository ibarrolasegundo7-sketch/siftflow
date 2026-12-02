# SiftFlow Test & Coverage Report (`v1.3.0-beta.1`)

- **Test Suite:** `46/46 OK` (`7.945s` under `trace`) across `tests/test_siftflow.py` and `tests/test_adversarial_v13.py`
- **Scale Benchmark (`tests/benchmark_scale.py`):** 2,000 files Dry-Run `0.570s`, Real `2.407s` (`831 ops/s`), Undo `2.111s`; 10,000 files Real `12.058s` (`829 ops/s`).
- **Measured Line Coverage (`python3 -m trace`, non-blank/comment lines):** `1189/2913` (`40.8%` in-process; `cli.py` executes in subprocesses and `desktop.py`/`tray.py` require a GUI display):
  - `siftflow/core/planner.py`: `63.8%`
  - `siftflow/core/executor.py`: `58.0%`
  - `siftflow/core/storage.py`: `55.2%`
  - `siftflow/core/recovery.py`: `55.1%`
  - `siftflow/core/migrations.py`: `49.3%`
  - `siftflow/core/path_validator.py`: `48.8%`
  - `siftflow/core/integrity.py`: `48.1%`
  - `siftflow/core/backups.py`: `47.6%`
  - `siftflow/core/locking.py`: `47.5%`
  - `siftflow/core/watcher.py`: `45.4%`
  - `siftflow/core/atomic_fs.py`: `45.3%`
  - `siftflow/autostart.py`: `70.3%`
