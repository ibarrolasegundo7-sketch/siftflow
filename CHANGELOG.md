# Changelog

All notable changes to SiftFlow will be documented in this file.

## [1.3.0-beta.2] - 2026-12-02 (Stabilization Beta)
### Critical Integrity, Ownership & Security Fixes
- **Windows CI Fix (`test_phase7_adversarial_randomized_invariants`):** Replaced `:` in cross-platform test filenames with Unicode/space names (`file i ñá.txt`) and added dedicated Unicode/long-path tests.
- **Restrictive File Creation & Metadata Preservation (`atomic_fs.py`, `backups.py`):** New files and backups are created with `0o600` (never `0o644`) before applying `shutil.copystat(follow_symlinks=False)` and best-effort POSIX `xattr` preservation.
- **Filesystem Object Identity & Ownership (`models.py`, `executor.py`, `recovery.py`):** Records `src_dev`, `src_ino`, `dest_dev`, `dest_ino`, `dest_ctime_ns`, and `dest_published`. Undo refuses to delete/move external files even if they share an identical SHA-256 hash.
- **Hardlink Inode Replacement TOCTOU Guard (`atomic_move_no_clobber`):** Verifies `(st_dev, st_ino)` match between `src` and `dest` before `src.unlink()`.
- **Authorization Snapshot Binding (`authorization.py`):** `compute_rules_digest()` binds authorized rules to execution so mid-flight rule tampering aborts with `PermissionError`.
- **Orphaned Backup Detection (`find_orphaned_backups`):** Lists orphaned backups without automatic deletion.
- **CI & Draft Release Workflows:** Added `ruff`, `bandit`, `pip-audit`, `coverage`, and smoke-tested `SiftFlow-Windows-x64.exe` / `SiftFlow-x86_64.AppImage` draft beta release workflow.
