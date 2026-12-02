# SiftFlow Security & Integrity Audit Report (v1.3.0-beta.3)

**Status:** Beta (`1.3.0-beta.3` / `1.3.0b3`)
**Branch:** `stabilization/v1.3.0-beta.3`

> **Important Limitation Notice:** SiftFlow does **not** guarantee the absolute absence of data loss under all possible OS, hardware, filesystem, or concurrent external-process conditions. User-space filesystem operations in Python have inherent platform limits documented in `THREAT_MODEL.md` and `RECOVERY_DESIGN.md`.

---

## 1. P0 Critical Fixes Verified in v1.3.0-beta.3

| ID | Vulnerability | Fix Implemented | Regression Test |
|---|---|---|---|
| **P0-1** | `_verify_dest_ownership()` checked `dest_published=False` only when `pre_status == "error"`, allowing a second Undo retry (`conflict`) to bypass ownership and delete an external file with matching SHA-256. | Removed `pre_status` from `_verify_dest_ownership(op, dest)`. Ownership now depends strictly on `op.dest_published` and persistent `(dest_dev, dest_ino)` identity, never on `op.status`. | `test_p0_1_retry_undo_never_bypasses_ownership_10_attempts` (12 retries, including `force=True`) |
| **P0-2** | Pending `MOVE`/`RENAME`/`TRASH` recovery deleted `dest` when both `src` and `dest` existed and matched `source_sha256`, without verifying persistent ownership. | Added `_has_pending_dest_ownership(op, src, dest)` requiring either `dest_published=True` + `(dest_dev, dest_ino)` match OR verified same-inode kernel hardlink `(src_dev, src_ino) == (dest_dev, dest_ino)`. Ambiguous cases mark `conflict` and preserve both files. | `test_p0_2_pending_move_never_deletes_external_identical_file` |
| **P0-3** | Recovery invariants on retries & conflicts. | Enforced 5 invariants in `recovery.py`: retries never weaken checks; unpublished destinations are never deleted; matching hashes do not prove ownership; ambiguous states preserve all files; `conflict` never auto-becomes destructive. | `test_p0_3_conflict_never_becomes_destructive_on_retry` |

---

## 2. P1 Stability & Concurrency Fixes Verified in v1.3.0-beta.3

| ID | Issue | Fix Implemented | Regression Test |
|---|---|---|---|
| **P1-1** | `executor.py` re-queried `storage.list_rules()` per folder after checking `require_destructive_authorization`. | Snapshots folders and enabled rules once into immutable `tuple` deep copies before authorization check and executes strictly from that snapshot. | `test_p1_1_immutable_rules_snapshot_after_authorization` |
| **P1-2** | `RENAME_COUNTER` collision retries updated `destination_path` only after filesystem execution succeeded. | Persists each alternative `attempt_dest` and `status="exec_prepared"` to SQLite WAL before attempting execution. | `test_p1_2_collision_retry_persists_alternative_dest_before_crash` |
| **P1-3** | Symlink/junction ancestor checks only ran partially before or after `resolve()`. | Added `assert_no_symlink_or_junction_in_chain()` validating `(path, *path.parents)` both before and after `resolve()` across watch, destination, and deletion validators. | `test_p1_3_symlink_ancestor_validated_before_and_after_resolve` |
| **P1-4** | Residual TOCTOU windows & cross-platform limits. | Added `os.fstat` vs `lstat` `(st_dev, st_ino)` guard in `atomic_copy_exclusive`, pre-unlink inode & symlink checks in `atomic_move_no_clobber` and `atomic_replace_with_stage`, and `staging_verified` stage-inode persistence. Explicitly documented irreducible user-space TOCTOU limits. | `test_hardlink_inode_replacement_toctou_aborts`, `test_crit_5_toctou_external_change_before_destructive_op` |
| **P1-5** | SQLite migration backup used `shutil.copy2` and only checked batch row count. | Switched `_backup_database()` to `sqlite3.Connection.backup()` + `PRAGMA integrity_check`; added per-operation field/count verification and final `PRAGMA integrity_check` in `run_migrations()`. | `test_p1_5_sqlite_migration_online_backup_and_op_integrity` |
| **P1-6** | Backup preservation on interrupted recovery. | Verified `restore_backup_idempotent()` preserves backup files on `SystemExit` interruption and completes cleanly on retry. | `test_p1_6_backup_preserved_when_recovery_interrupted` |

---

## 3. P2 Verification & Environment Status

- **Automated Unit & Adversarial Suite:** **62 / 62 PASS** (`python3 -m unittest discover -s tests -v`).
- **Production-Only Coverage (`siftflow/` excluding `tests/` via `trace`):** **57.2%** (`996/1740` executable body lines); **`recovery.py`: 73.2% (`142/194`)**, **`atomic_fs.py`: 71.2% (`84/118`)**.
- **Ruff / Bandit / `pip-audit`:** `ruff`, `bandit`, and `pip-audit` are **not installed** in this offline sandbox VM (`NO VERIFICADO` locally; must be run in GitHub Actions CI). AST-level lint checks for `E401`, `E402`, `E722`, and unused imports/variables (`F401`/`F841`) were fixed and verified clean (`0` findings).
- **Windows EXE / Linux AppImage:** Not built or executed in this offline Linux container (`NO VERIFICADO` locally; requires GitHub Actions `release.yml`).
