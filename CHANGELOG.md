# Changelog

## [Sin publicar]

### Fixed
- **Plantillas (`core/planner.py`):** `expand_template()` reemplaza las variables en una sola pasada; un archivo llamado `{name}.txt` ya no provoca una segunda expansión.
- **Condición `extension` (`core/matcher.py`):** admite extensiones compuestas (`tar.gz`) y valores con punto inicial.
- **Validación (`core/models.py`):** se rechazan valores de condición vacíos (antes `name_contains` vacío coincidía con todo) y nombres vacíos de reglas y carpetas.
- **API (`web/app.py`):** la cabecera `Host: [::1]:puerto` ya no se rechaza; una ruta de carpeta que apunta a un archivo devuelve 400; `limit` del historial se acota a 1–500; editar una regla conserva su `created_at`.
- **CLI (`cli.py`):** `import` informa JSON inválido o esquema incorrecto sin traceback; `export` y `undo` manejan errores de E/S y permisos; color inválido en `siftflow ui`.
- **Interfaz:** la versión mostrada ya no estaba fija en `1.3.0-beta.2`; los errores al crear reglas o eliminar elementos ahora se muestran; reimportar el mismo archivo vuelve a funcionar.

### Changed
- **Interfaz web rediseñada:** editor de reglas con varias condiciones y acciones, negación, prioridad y «detener tras coincidir»; edición y activación en línea de reglas y carpetas; búsqueda de reglas; diálogos de confirmación para ejecutar, eliminar, deshacer e importar; notificaciones por tipo; traducción completa ES/EN; pasos de inicio; detalle de operaciones en el historial; simulación por carpeta; diseño adaptable a móvil.
- Pruebas de regresión nuevas en `tests/test_ux_fixes.py` y reemplazo de `.copy()` obsoleto de Pydantic en las pruebas.

## [1.3.0-beta.5] - 2026-12-02

### Fixed & Added (Distribution & Stabilization)
- **CI & Security Dependencies (`.github/workflows/ci.yml`, `siftflow/autostart.py`, `requirements.txt`):** Separated Ruff, Bandit (`if: always()`), and `pip-audit` (`if: always()`); fixed Bandit `B103` (`0o700` on `.desktop`); updated `Pillow>=11.1.0`, `fastapi>=0.115.8`, `starlette>=0.46.0`.
- **Exclusive Directory Staging (`core/atomic_fs.py`):** Directory copies now stage into `.siftflow_dirstage_*` and atomically `os.rename()` into `dest`, preventing partial directories on error.
- **Quarantine on `Undo(force=True)` (`core/recovery.py`):** Modified `COPY`/`ARCHIVE_ZIP` destinations are quarantined into `.siftflow/quarantine/<batch_id>/` or preserved in `conflict` rather than deleted.
- **Executor & ZIP Hardening (`core/executor.py`):** Pre-resolve `validate_watch_path()` on watched folders; `_build_verified_zip()` preserves empty directories, rejects symlinks, checks mid-zip source modification, and runs `testzip()`.
- **Strict `allowed_targets` & Unified Ordering (`core/path_validator.py`, `core/storage.py`, `core/authorization.py`):** Empty `allowed_targets` rejects external absolute paths; rule execution order unified to `(priority, created_at, id)`.
- **Multi-Format Packaging (`packaging/siftflow.iss`, `packaging/build_deb.sh`, `.github/workflows/release.yml`):** Added Inno Setup installer, `.deb`, `.tar.gz`, portable `.zip`, `.exe`, `.AppImage`, and `SHA256SUMS.txt` draft release workflow.

## [1.3.0-beta.4] - 2026-12-02

### Fixed
- **CI Independence (`.github/workflows/ci.yml`):** Separated `ruff check`, `bandit -r siftflow/ -ll` (`if: always()`), and `pip-audit -r requirements.txt` (`if: always()`), and scoped `coverage run --source=siftflow`.
- **Pre-Resolve Path Validation (`core/planner.py`):** Validated raw un-resolved paths and full ancestor chains via `assert_no_symlink_or_junction_in_chain()` before calling `Path.resolve()`.
- **Directory Symlink Rejection (`core/atomic_fs.py`):** `atomic_copy_exclusive` now walks directories with `followlinks=False` to reject embedded symlinks/junctions and passes `symlinks=True` to `copytree`.
- **Identity-Checked Error Cleanup (`core/atomic_fs.py`, `core/executor.py`):** Partial copies, staging dirs, and `tmp_zip` files are only removed after verifying non-symlink status and matching `(st_dev, st_ino)`.
- **`Undo(force=True)` Sole-Data Protection (`core/recovery.py`):** Removed `not force` bypass on `COPY` and `ARCHIVE_ZIP` source integrity checks so the last surviving data version is never deleted.
- **Full Plan Authorization Digest (`core/authorization.py`, `core/executor.py`):** Bound destructive authorization to folders, paths, `recursive`, `allowed_targets`, `priority`, `stop_on_match`, `conditions`, and `actions`.
- **Legacy Migration Limits (`core/migrations.py`, `core/executor.py`):** Removed `dest_published=True` fabrication from legacy migrations and content-hash matches.

## [1.3.0-beta.3] - 2026-12-02

### Fixed (P0 & P1 Stabilization)
- **P0-1 (Undo Retry Ownership Bypass):** Removed `pre_status` dependency from `_verify_dest_ownership()` so failed/conflicted operations with `dest_published=False` never delete or move external files on any retry.
- **P0-2 (Pending Recovery Ownership):** Pending `MOVE`/`RENAME`/`TRASH` recovery now requires persistent `(dest_dev, dest_ino)` ownership or verified same-inode kernel hardlink identity before removing an incomplete destination; matching SHA-256 alone marks `conflict` and preserves both files.
- **P0-3 (Recovery Invariants):** Enforced all five safety invariants across retries, conflict states, and ambiguous recoveries.
- **P1-1 (Immutable Rule Snapshot):** `executor.py` snapshots folders and enabled rules into immutable deep-copied tuples prior to `require_destructive_authorization()` and never re-queries rules mid-batch.
- **P1-2 (Collision Retry WAL Persistence):** Persists every alternative `attempt_dest` and `exec_prepared` state before attempting execution during `RENAME_COUNTER` retries.
- **P1-3 (Pre/Post-Resolve Symlink/Junction Validation):** Added `assert_no_symlink_or_junction_in_chain()` validating ancestor chains before and after `Path.resolve()`.
- **P1-4 (TOCTOU Hardening & Platform Limits):** Added `os.fstat` vs `lstat` inode checks in `atomic_copy_exclusive`, `staging_verified` stage-inode WAL persistence in `atomic_replace_with_stage`, and explicit cross-platform limit documentation.
- **P1-5 (Consistent SQLite Migration Backups):** Switched `_backup_database()` to `sqlite3.Connection.backup()` with `PRAGMA integrity_check` and per-operation migration verification.
- **P1-6 & P2:** Verified backup preservation on interrupted recovery, cleaned static lint findings, and measured 57.2% production-only coverage (`recovery.py` 73.2%, `atomic_fs.py` 71.2%) across 62/62 passing tests.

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
