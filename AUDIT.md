# SiftFlow Technical Audit (`v1.2.0-beta.3` -> `v1.3.0-beta.1`)

**Audited Baseline:** Branch `fix/v1.2.0-beta.3-integrity-perf` (`6e02be5`, corresponding to `v1.2.0-beta.3`)  
**Target Branch:** `engineering/v1.3-hardening`

## Component Map
| Module | Responsibility |
| :--- | :--- |
| `siftflow/core/models.py` | Pydantic schemas, explicit 17-state `OperationStatus` & `BatchState`, `hash_version` |
| `siftflow/core/integrity.py` | Versioned SHA-256 manifest (`v2:manifest`), legacy verification (read-only), TOCTOU checks |
| `siftflow/core/path_validator.py` | Centralized path, symlink, NTFS junction, system-dir, self-containment & root validation |
| `siftflow/core/authorization.py` | Engine-level destructive authorization (`TRASH`, `OVERWRITE`, `force` bounds) |
| `siftflow/core/backups.py` | Exclusive backup creation (`uuid4`), verification, and idempotent restoration |
| `siftflow/core/atomic_fs.py` | Platform-safe no-clobber (`os.link` / `O_CREAT|O_EXCL` / `copytree(dirs_exist_ok=False)`) & cross-device verified move |
| `siftflow/core/migrations.py` | Transactional versioned SQLite migrations with pre-migration DB backup & row-count checks |
| `siftflow/core/storage.py` | SQLite WAL persistence (`ON CONFLICT DO UPDATE`, strict connection closing) |
| `siftflow/core/planner.py` | Dry-Run & real operation planning with virtual metadata simulation |
| `siftflow/core/recovery.py` | Idempotent crash recovery & Undo state machine with post-condition checks |
| `siftflow/core/executor.py` | Orchestration of planning, authorization, backups, atomic execution, and WAL transitions |
| `siftflow/core/watcher.py` | Watchdog event-driven observer with dynamic sync, per-rule isolation & ordered shutdown |
| `siftflow/web/app.py` | Local FastAPI API with `X-SiftFlow-Token`, `Host`, `Origin`/`Referer` guards |

---

## Audit Findings

### [P0-01] Ambiguous Legacy Directory Hash (`_legacy_v11_dir_digest`) & Auto-Migration Risk
- **Severity:** P0 (Data Integrity)
- **Location:** `siftflow/core/executor.py` (`_legacy_v11_dir_digest`, `migrate_legacy_batches`)
- **Technical Description:** `_legacy_v11_dir_digest()` concatenates `D:rel\n` and `F:rel:...` without explicit length prefixes, allowing two distinct directory trees to produce the same digest. `migrate_legacy_batches()` upgraded that ambiguous hash into a trusted `source_sha256`.
- **Reproduction:** Create `dir1` with file `a:b` vs `dir2` with crafted boundary; legacy digest collides; `undo_batch` could accept a tampered directory.
- **Resolution:** Explicitly tag `hash_version` (`"v2:manifest"`, `"v1:raw_file"`, `"v1:legacy_dir"`, `"none"`). Never auto-upgrade `"v1:legacy_dir"` to `"v2:manifest"` and never authorize destructive deletion using `"v1:legacy_dir"`.
- **Status:** To be resolved in Phase 3-4.

### [P0-02] Undo Bypass When `source_sha256` Is `None` and Unbounded `force=True`
- **Severity:** P0 (Data Loss)
- **Location:** `siftflow/core/executor.py` (`_undo_batch_locked`)
- **Technical Description:** `if not force and op.source_sha256:` silently skips identity verification when `source_sha256` is `None`. `force=True` also bypassed all integrity checks indiscriminately.
- **Reproduction:** Historical batch with `source_sha256=None` on a `MOVE` or `COPY`; `undo_batch()` moves/deletes without verifying file identity.
- **Resolution:** Refuse destructive Undo on any operation lacking `source_sha256` (classify as `CONFLICTO`); bound `force=True` so it never deletes unknown ZIPs, symlinks, system paths, or empty paths.
- **Status:** To be resolved in Phase 3-4.

### [P0-03] Non-Atomic No-Clobber Race Condition in `shutil.move` / `copy2` / `copytree`
- **Severity:** P0 (Silent Overwrite)
- **Location:** `siftflow/core/executor.py` (`_resolve_collision` -> `shutil.move`/`copy2`)
- **Technical Description:** Checking `dest.exists()` before `shutil.move(src, dest)` has a TOCTOU window where an external process can create `dest`, causing `shutil.move`/`copy2` to silently overwrite it even under `RENAME_COUNTER` or `SKIP`.
- **Reproduction:** Concurrent process creates `dest` between `_resolve_collision` and `shutil.move`.
- **Resolution:** Implement `atomic_fs.py` using `os.link` + `unlink` (same-FS file move), `os.open(..., O_CREAT | O_EXCL)` (file copy / cross-device), and `shutil.copytree(..., dirs_exist_ok=False)` (dirs), plus cross-device source re-verification before unlinking `src`.
- **Status:** To be resolved in Phase 3-4.

### [P0-04] Pre-Deletion Before Atomic Replacement on `OVERWRITE` & Predictable Temp Names
- **Severity:** P0 (Data Loss Window)
- **Location:** `siftflow/core/executor.py` (`final_dest.unlink()` before `shutil.move`)
- **Technical Description:** Deleting `final_dest` before `shutil.move` creates a window where `final_dest` is absent; if `shutil.move` fails, `final_dest` relies solely on backup recovery.
- **Resolution:** Stage new file in random `uuid4` temp path on target filesystem, verify staging digest, then `os.replace(stage, final_dest)` atomically for files after backup verification.
- **Status:** To be resolved in Phase 3-4.

### [P0-05] Unbounded Absolute Targets & Self-Contained Directory Moves
- **Severity:** P0 (Arbitrary Path Modification)
- **Location:** `siftflow/core/executor.py` (`_compute_destination`)
- **Technical Description:** Absolute targets in `Action.target` were only checked via `.resolve()` without checking forbidden system directories or whether `dest` is inside `src` when `src` is a directory.
- **Reproduction:** Rule moving directory `dirA` to `dirA/sub/dirA` or an absolute system path.
- **Resolution:** Centralize `path_validator.py` to block system paths/subdirs, symlinks/junctions, and `dest` inside `src` for all relative and absolute targets.
- **Status:** To be resolved in Phase 3-4.

### [P0-06] Missing Pre-Migration SQLite Backup & `INSERT OR REPLACE` History Risk
- **Severity:** P1 (Database Integrity)
- **Location:** `siftflow/core/storage.py` (`_init_db`, `save_batch`, `save_operation`)
- **Technical Description:** Schema alterations lacked a pre-migration DB backup and version table, and `INSERT OR REPLACE` in `batches` rewrites rows destructively.
- **Resolution:** Create `migrations.py` with `schema_migrations`, verified pre-migration DB backup, row-count assertions, and `ON CONFLICT DO UPDATE`.
- **Status:** To be resolved in Phase 3-4.

### [P1-01] Missing `Origin` / `Referer` Validation on Local FastAPI Middleware
- **Severity:** P1 (Security / CSRF)
- **Location:** `siftflow/web/app.py` (`host_and_origin_guard`)
- **Technical Description:** Middleware checked `Host` header but not `Origin`/`Referer`, allowing cross-origin browser requests to attempt endpoints if token leaked.
- **Resolution:** Reject any non-localhost `Origin` or `Referer` header with `403 Forbidden`.
- **Status:** To be resolved in Phase 8.

### [P2-01] Watchdog Error Visibility & Active Worker Tracking
- **Severity:** P2 (Reliability)
- **Location:** `siftflow/core/watcher.py`
- **Technical Description:** Exceptions inside debounced worker threads were not surfaced in a structured error log and rule errors could lack visibility.
- **Resolution:** Add `watcher.recent_errors` structured log, per-folder/per-rule isolation, and ordered `stop()` join.
- **Status:** To be resolved in Phase 5.
