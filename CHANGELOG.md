# Changelog

All notable changes to SiftFlow will be documented in this file.

## [1.3.0-beta.1] - 2026-12-02 (Beta)
### Architecture & Integrity
- **Modular Core Split:** Separated `integrity.py`, `path_validator.py`, `authorization.py`, `backups.py`, `atomic_fs.py`, `migrations.py`, `planner.py`, and `recovery.py`.
- **P0-01 Versioned Hashes:** Added explicit `hash_version` (`v2:manifest`, `v1:raw_file`, `v1:legacy_dir`, `none`). Never upgrades or authorizes destructive Undo using ambiguous `v1:legacy_dir`.
- **P0-02 Conservative Missing-Hash & Bounded `force`:** Blocks destructive Undo on unverifiable records; `force` never bypasses empty paths, symlinks, system dirs, or unknown ZIPs.
- **P0-03 & P0-04 Atomic Filesystem Ops & Staged Overwrite:** Implemented `os.link` / `O_CREAT|O_EXCL` / `copytree(dirs_exist_ok=False)` no-clobber, verified cross-device moves, and random `uuid4` staging + `os.replace` on `OVERWRITE`.
- **P0-05 Destination Security:** Validated absolute and relative destinations against system paths, internal dirs, symlinks/junctions, self-containment, and `allowed_targets`.
- **P0-07 Transactional SQLite Migrations:** Added `schema_migrations`, verified pre-migration DB backups, row-count assertions, and `ON CONFLICT DO UPDATE`.
- **Phase 5, 8, 9:** Added Watchdog `recent_errors` isolation, `Origin`/`Referer` CSRF guard, explicit in-app destructive confirmation modal, and `AUDIT.md` / `THREAT_MODEL.md` / `RECOVERY_DESIGN.md` / `BENCHMARKS.md` / `TEST_REPORT.md` / `RELEASE_CHECKLIST.md`.
