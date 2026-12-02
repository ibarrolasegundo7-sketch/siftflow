# SiftFlow Security & Integrity Audit Report (v1.3.0-beta.4)

**Status:** Beta (`1.3.0-beta.4` / `1.3.0b4`)
**Branch:** `stabilization/v1.3.0-beta.4`

> **Important Limitation Notice:** SiftFlow does **not** guarantee the absolute absence of data loss under all OS, hardware, filesystem, or concurrent external-process conditions. Residual user-space TOCTOU windows and platform constraints are documented in `THREAT_MODEL.md`.

---

## 1. Mandatory Fixes Verified in v1.3.0-beta.4

| # | Requirement | Fix Implemented | Regression Test |
|---|---|---|---|
| **1** | Independent Ruff, Bandit & `pip-audit` CI steps | Split `.github/workflows/ci.yml` into separate `ruff check siftflow/ tests/`, `bandit -r siftflow/ -ll` (`if: always()`), and `pip-audit -r requirements.txt` (`if: always()`), and scoped `coverage run --source=siftflow`. | Verified in `.github/workflows/ci.yml` (offline VM lacks `ruff`/`bandit`/`pip-audit`) |
| **2** | `planner.py` pre-resolve validation | `compute_validated_destination()` and `is_already_in_rule_target()` now validate raw un-resolved paths and all ancestors via `assert_no_symlink_or_junction_in_chain()` **before** `Path.resolve()`. | `test_req2_planner_validates_raw_target_before_resolve` |
| **3** | `atomic_copy_exclusive` directory symlinks | Added `_assert_dir_tree_has_no_symlinks()` (walking with `followlinks=False` before & after copy) + `shutil.copytree(..., symlinks=True)` so symlinks inside directories are **never** followed and are explicitly rejected. | `test_req3_atomic_copy_exclusive_never_follows_dir_symlinks` |
| **4 & 8** | Identity-checked partial/temp cleanup | `_safe_cleanup_owned_path()` checks `not is_symlink_or_junction(p)` and `(st_dev, st_ino)` identity immediately before unlinking partial copies, staging dirs, or `tmp_zip` files. | `test_req4_8_partial_copy_cleanup_verifies_identity_before_unlink` |
| **5** | `Undo(force=True)` sole-data guard | Removed `and not force` bypass on `COPY` and `ARCHIVE_ZIP` source-verification checks in `recovery.py`: `Undo(force=True)` never deletes the last surviving copy/archive when the original was modified or missing (marks `conflict` and preserves data). | `test_req5_undo_force_never_deletes_sole_surviving_copy_or_archive` |
| **6** | Full plan-bound destructive authorization | `compute_rules_digest(rules, folders=folders)` now binds `folders` (`id`, `path`, `recursive`, `enabled`, `allowed_targets`) and `rules` (`priority`, `stop_on_match`, `match_mode`, `conditions`, `actions`). | `test_req6_authorization_binds_folders_paths_priority_and_stop_on_match` |
| **7** | Recovery transitions before `dest_published` | Pending operations without `dest_published=True` or persistent inode proof mark `conflict` rather than assuming ownership; `staging_verified` persists stage `(dest_dev, dest_ino)` before `os.replace()`. | `test_p0_2_pending_move_never_deletes_external_identical_file`, `test_interruption_at_every_stage` |
| **9** | Legacy migration limits | Removed `dest_published=True` fabrication from `migrations.py` and `migrate_legacy_batches()` in `executor.py`. Content hash matches never fabricate historical ownership. | `test_req9_legacy_migration_never_fabricates_dest_published_from_content` |

---

## 2. Verification & Blocked Checks

- **Tests:** **68 / 68 PASS** (`python3 -m unittest discover -s tests -v`).
- **Production-only Coverage (`siftflow/`):** **58.1%** (`1022/1760`); `atomic_fs.py` **79.3%**, `recovery.py` **73.7%**, `planner.py` **79.5%**, `migrations.py` **88.8%**.
- **Blocked in Offline VM (`NO VERIFICADO` localmente):** `ruff`, `bandit`, `pip-audit`, 6-matrix GitHub Actions CI, Windows EXE & Linux AppImage compilation/execution, binary `/api/health` smoke tests, and binary `SHA256SUMS.txt`.
