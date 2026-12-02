# SiftFlow Test & Coverage Report (v1.3.0-beta.5 — Fase 1)

- **Version:** `1.3.0-beta.5` (`1.3.0b5`)
- **Branch:** `phase1/close-beta`
- **Test Runner:** `python3 -m unittest discover -s tests -v`
- **Result:** **79 / 79 tests passed** (`0` failures, `0` errors)

## Unified Coverage Methodology (`[tool.coverage]` in `pyproject.toml`)
Previously, CI (`70%`) and `TEST_REPORT.md` (`59.1%`) differed because CI measured all statements including module imports and subprocesses, while offline `trace` counted only in-process executable body lines in `siftflow/`.
Now `pyproject.toml` defines a single canonical methodology:
- `source = ["siftflow"]`, `branch = true`, `omit = ["tests/*", "packaging/*"]`, `fail_under = 60` (initial floor to raise gradually).

## Measured Production Coverage (in-process `trace`, `siftflow/` excluding `tests/`)
- **Total Production (`siftflow/`):** `1092 / 1807` (**60.4%**)
- `siftflow/core/migrations.py`: `87 / 98` (**88.8%**)
- `siftflow/core/atomic_fs.py`: `124 / 148` (**83.8%**)
- `siftflow/core/storage.py`: `71 / 85` (**83.5%**)
- `siftflow/core/backups.py`: `39 / 47` (**83.0%**)
- `siftflow/core/executor.py`: `232 / 292` (**79.5%**)
- `siftflow/core/planner.py`: `66 / 83` (**79.5%**)
- `siftflow/core/path_validator.py`: `61 / 80` (**76.2%**)
- `siftflow/core/recovery.py`: `155 / 208` (**74.5%**)

*Note: `ruff`, `coverage` (with branch mode), `bandit`, `pip-audit`, and binary compilation smoke tests are unavailable in this offline Linux container and must be verified in GitHub Actions CI.*
