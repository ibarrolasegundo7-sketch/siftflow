## [1.2.0-beta.3] - 2026-12-02 (Draft Beta)
### Critical Integrity & Performance Fixes
- **Sole-Copy Protection (`COPY` & `ARCHIVE_ZIP` Undo):** `undo_batch()` refuses to delete a copy or ZIP archive if the original `source_path` is missing or fails `source_sha256` verification, preserving the sole surviving copy and marking `conflict`.
- **Grouped Batch Snapshot Stability:** Replaced per-file sequential `time.sleep(0.25)` with a single grouped snapshot wait per folder, cutting 2,000-file real execution from >8 min to **1.874s**.
- **O(1) WAL Operation Persistence:** Added `batch_operations` table in SQLite (`save_operation`) eliminating `O(N^2)` JSON re-serialization on large batches.
- **TOCTOU Pre-Mutation Verification:** Re-verifies source and destination integrity immediately before destructive operations (`move`/`unlink`/`rmtree`).
- **Centralized Destructive Authorization:** `run_rules(..., allow_destructive=False)` enforces explicit authorization uniformly across engine, API, CLI (`--yes`), Watchdog, and Web UI.
- **System Subdirectories, Nonexistent Paths, Legacy Dir Migration & Export Version:** Protected system subdirectories (`/etc/ssh`, `C:\Windows\...`), distinguished `FileNotFoundError` from symlinks, added `migrate_legacy_batches()` for v1.1 directory hashes, and fixed `export_config()` version.

## [1.2.0-beta.2] - 2026-12-02 (Draft Beta)
### Fixed
- **Internal data-dir watch guard (`security.py`):** Fixed `validate_watch_path()` catching its own `ValueError` when checking `~/.siftflow`.
- **Idempotent backup restoration (`_restore_backup_safely`):** Checks `dest` against `backup_sha256` before requiring `backup_path` to still exist.
- **Default file stability check:** `stability_seconds=0.25` enabled by default across engine, Watchdog, CLI (`--stability-seconds`), API, and Web UI.
- **Pre-overwrite backup verification:** Verifies `b_sha == orig_dest_sha` before deleting/overwriting `final_dest`.
- **Legacy SHA-256 compatibility:** `_matches_digest()` supports both v1.2 manifest digests and legacy v1.0/v1.1 raw single-file SHA-256 hashes.
- **Centralized validation & confirmations:** `validate_import_payload()` and `has_destructive_actions()` shared by API and CLI (`--yes`).
- **Benchmark separation & Dry-Run optimization:** Pre-resolved folder/item paths in `dry_run` (`0.341s` for 2,000 files) and moved scale benchmark to `tests/benchmark_scale.py`.
- **Draft Beta Release:** `.github/workflows/release.yml` configured with `draft: true` and `prerelease: true`.

# Changelog

All notable changes to SiftFlow will be documented in this file.

## [1.2.0-beta.1] - 2026-12-02 (Beta)
### Critical Data-Integrity & Security Fixes
- **Prevented accidental CWD deletion (`P0-1`):** Operations rejected before execution now use `status="rejected"` and are never processed by `undo_batch()`. Added `validate_safe_deletion_target()` rejecting empty paths, `.`, `..`, CWD, filesystem roots, symlinks, and system directories.
- **Eliminated false recoveries (`P0-2`):** `undo_batch()` enforces strict post-conditions (`src.exists()` + SHA-256 verification) and marks missing `src`+`dest` as `status="conflict"` rather than `"reverted"`.
- **Atomic ZIP staging & unknown-ZIP protection (`P0-3`):** Archives are written to a staging `.tmp.zip`, hashed (`dest_sha256`), logged to SQLite, and published via `os.replace()`. Undo refuses to delete `.zip` files lacking a verified `dest_sha256`.
- **Unambiguous Directory Integrity Manifest (`P0-4`):** `_compute_path_digest()` generates a length-prefixed manifest covering relative paths, types (`F`/`D`/`L`), sizes, individual file SHA-256, symlinks (without following), and empty directories.
- **Transactional State Machine & Idempotent Recovery (`P0-5`):** Distinct states (`rejected`, `backup_started`, `backup_verified`, `pending`, `executed`, `restore_started`, `reverted`, `conflict`, `error`) with idempotent recovery for crashes during execution or Undo.
- **Windows `siftflow.lock` Fix (`P1-1`), Clean Watchdog Shutdown (`P1-2`), File Stability Check (`P1-4`), Safe DOM UI (`P1-5`), Unified Path/Junction Security (`P1-6/7`), Destructive Import Confirmation (`P1-8`), & Reproducible Pinned Dependencies (`P3`).**
