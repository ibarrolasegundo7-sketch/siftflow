# SiftFlow Security & Integrity Audit Report (v1.3.0-beta.5)

**Status:** Beta (`1.3.0-beta.5` / `1.3.0b5`)
**Branch:** `stabilization/v1.3.0-beta.5`

> **Important Limitation Notice:** SiftFlow does **not** guarantee absolute absence of data loss under all OS, hardware, filesystem, or concurrent external-process conditions. Residual user-space TOCTOU windows and platform limits are documented in `THREAT_MODEL.md`.

---

## 1. Engine, Security & CI Fixes in v1.3.0-beta.5

| Area | Fix Implemented | Verification |
|---|---|---|
| **CI & Dependencies** | Split Ruff, Bandit, and `pip-audit` into independent CI steps (`if: always()`). Fixed Bandit `B103` in `autostart.py` (`0o700` instead of `0o755`). Updated `requirements.txt` (`Pillow>=11.1.0`, `fastapi>=0.115.8`, `starlette>=0.46.0`). | `.github/workflows/ci.yml`, `siftflow/autostart.py` (Ruff/Bandit/`pip-audit` blocked in offline VM) |
| **`atomic_fs.py`** | Added exclusive staging directory (`.siftflow_dirstage_*`) for directory copies + `os.rename()` so failed dir copies never leave partial dirs at `dest`. Added identity-checked cleanup and pre-unlink identity/digest checks. | `test_dir_copy_uses_exclusive_staging_no_partial_dest_on_error`, `test_enospc_locked_file_and_large_file_handling` |
| **`recovery.py`** | Replaced `force=True` deletion on modified `COPY`/`ARCHIVE_ZIP` with recoverable quarantine (`quarantine/<batch_id>/`) and conflict preservation; full post-condition verification before `reverted`. | `test_undo_force_quarantines_or_preserves_modified_copy_without_deletion`, `test_req5_undo_force_never_deletes_sole_surviving_copy_or_archive` |
| **`executor.py`** | Validated watch folder raw paths via `validate_watch_path()` before `Path.resolve()`. Added `_build_verified_zip()` preserving empty directories, rejecting symlinks/junctions, detecting mid-zip source changes, and verifying `testzip()`. | `test_executor_validates_watch_folder_symlink_before_resolve`, `test_archive_zip_preserves_empty_dirs_and_aborts_on_mid_zip_modification` |
| **`path_validator.py`** | Enforced explicit policy when `allowed_targets` is empty: external absolute destinations outside `base_resolved` (except `trash_dir`) are rejected symmetrically on Linux and Windows. | `test_allowed_targets_empty_rejects_external_absolute_dest` |
| **`authorization.py` & `storage.py`** | Unified rule ordering (`priority ASC, created_at ASC, id ASC`) between `storage.list_rules()` and `compute_rules_digest()`. | `test_authorization_and_storage_unified_rule_ordering` |

---

## 2. Verification & Blocked Checks

- **Tests:** **75 / 75 PASS** (`python3 -m unittest discover -s tests -v`).
- **Production-Only Coverage (`siftflow/`):** **59.1%** (`1068/1807`); `atomic_fs.py` **83.8%**, `migrations.py` **88.8%**, `executor.py` **79.5%**, `planner.py` **79.5%**, `path_validator.py` **75.0%**, `recovery.py` **71.6%**.
- **Blocked in Offline VM (`NO VERIFICADO` localmente):** `ruff`, `bandit`, `pip-audit`, 6-matrix GitHub Actions CI, PyInstaller/Inno Setup/`.AppImage`/`.deb` compilation, live desktop GUI/tray execution, and draft GitHub Release upload.
