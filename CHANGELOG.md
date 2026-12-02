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
