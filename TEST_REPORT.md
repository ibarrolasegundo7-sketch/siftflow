# SiftFlow Test & Coverage Report (v1.3.0-beta.4)

- **Version:** `1.3.0-beta.4` (`1.3.0b4`)
- **Branch:** `stabilization/v1.3.0-beta.4`
- **Environment:** Linux `6.12.105+ (x86_64)`, Python `3.11.2`
- **Test Runner:** `python3 -m unittest discover -s tests -v`
- **Result:** **68 / 68 tests passed** (`0` failures, `0` errors)

## Test Suites
- `tests/test_siftflow.py` (37 tests)
- `tests/test_adversarial_v13.py` (9 tests, including real `SIGKILL` recovery)
- `tests/test_stabilization_v13b2.py` (7 tests)
- `tests/test_audit_v13b3.py` (9 tests)
- `tests/test_audit_v13b4.py` (6 tests: pre-resolve planner validation, directory symlink rejection, identity-checked partial copy cleanup, `Undo(force=True)` sole-data protection, full plan-bound authorization digest, legacy migration non-fabrication)

## Production-Only Coverage (`siftflow/` excluding `tests/`, stdlib `trace`)
- **Total Production (`siftflow/`):** `1022 / 1760` (**58.1%**)
- `siftflow/core/atomic_fs.py`: `111 / 140` (**79.3%**)
- `siftflow/core/recovery.py`: `143 / 194` (**73.7%**)
- `siftflow/core/planner.py`: `66 / 83` (**79.5%**)
- `siftflow/core/migrations.py`: `87 / 98` (**88.8%**)
- `siftflow/core/executor.py`: `205 / 267` (**76.8%**)
- `siftflow/core/authorization.py`: `13 / 21` (**61.9%**)

*Note: `coverage`, `ruff`, `bandit`, and `pip-audit` are unavailable in this offline container and are configured as independent steps in `.github/workflows/ci.yml`.*
