# SiftFlow Test & Coverage Report (v1.3.0-beta.3)

- **Version:** `1.3.0-beta.3` (`1.3.0b3`)
- **Environment:** Linux `6.12.105+ (x86_64)`, Python `3.11.2`
- **Test Runner:** `python3 -m unittest discover -s tests -v`
- **Result:** **62 / 62 tests passed** (`0` failures, `0` errors)

## Test Suites Executed
- `tests/test_siftflow.py` — Core engine, CLI, API, Watchdog, SQLite handles, `SystemExit` stage interruptions, WinError 2 autostart simulation, legacy migration
- `tests/test_adversarial_v13.py` — Legacy dir hash blocking, missing hash blocking, concurrent `FileExistsError` no-clobber, real `SIGKILL` subprocess crash recovery, CSRF Origin/Referer guards
- `tests/test_stabilization_v13b2.py` — Restrictive `0o600` metadata preservation, inode ownership mismatch, hardlink inode-replacement TOCTOU, authorized rules digest tampering
- `tests/test_audit_v13b3.py` — 12-retry Undo ownership invariant (P0-1), pending MOVE identical-SHA256 external file conflict (P0-2), conflict non-destructive retry invariant (P0-3), immutable rule snapshot (P1-1), collision alternative path persistence before crash (P1-2), pre/post-resolve symlink chain check (P1-3), SQLite online backup & operation integrity check (P1-5), interrupted recovery backup preservation (P1-6), `COPY`/`ARCHIVE_ZIP`/`EXDEV` branch coverage (P2-3)

## Production-Only Coverage (`siftflow/` excluding `tests/`, stdlib `trace`)
- **Total Production (`siftflow/`):** `996 / 1740` (`57.2%`)
- `siftflow/core/recovery.py`: `142 / 194` (`73.2%`)
- `siftflow/core/atomic_fs.py`: `84 / 118` (`71.2%`)
- `siftflow/core/migrations.py`: `88 / 100` (`88.0%`)
- `siftflow/core/planner.py`: `65 / 82` (`79.3%`)
- `siftflow/core/backups.py`: `37 / 47` (`78.7%`)
- `siftflow/core/executor.py`: `210 / 272` (`77.2%`)
- `siftflow/core/path_validator.py`: `60 / 80` (`75.0%`)

*Note: `cli.py` and `desktop.py`/`web/app.py` subprocess invocations are not aggregated into the parent process `trace` counts; `coverage`, `ruff`, `bandit`, and `pip-audit` are unavailable in this offline VM and run in GitHub Actions CI.*
