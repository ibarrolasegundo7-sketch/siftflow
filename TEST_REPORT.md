# SiftFlow Test & Coverage Report (v1.3.0-beta.5)

- **Version:** `1.3.0-beta.5` (`1.3.0b5`)
- **Branch:** `stabilization/v1.3.0-beta.5`
- **Environment:** Linux `6.12.105+ (x86_64)`, Python `3.11.2`
- **Result:** **75 / 75 tests passed** (`0` failures, `0` errors)

## Coverage (`siftflow/` excluding `tests/`, stdlib `trace`)
- **Total Production (`siftflow/`):** `1068 / 1807` (**59.1%**)
- `siftflow/core/atomic_fs.py`: `124 / 148` (**83.8%**)
- `siftflow/core/migrations.py`: `87 / 98` (**88.8%**)
- `siftflow/core/executor.py`: `232 / 292` (**79.5%**)
- `siftflow/core/planner.py`: `66 / 83` (**79.5%**)
- `siftflow/core/path_validator.py`: `60 / 80` (**75.0%**)
- `siftflow/core/recovery.py`: `149 / 208` (**71.6%**)

*Note: `cli.py`, `desktop.py`, and compiled `.exe`/`.AppImage`/`.deb` binary smoke tests are not executed in this offline Linux container and are configured in `.github/workflows/ci.yml` and `.github/workflows/release.yml`.*
