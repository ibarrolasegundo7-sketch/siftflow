# SiftFlow Threat Model & Cross-Platform Guarantees (v1.3.0-beta.5)

## 1. Security & Integrity Controls
- **Path Validation (`core/path_validator.py`):** Validates watch folders, destinations, and deletion targets against system directories, internal `.siftflow` directories, self-nesting, and unauthorized roots. Symlinks and Windows NTFS directory junctions (`FILE_ATTRIBUTE_REPARSE_POINT`) are checked across the full ancestor chain both before and after `Path.resolve()`.
- **Ownership & Recovery Invariants (`core/recovery.py`):**
  1. Retries never weaken safety guarantees (`_verify_dest_ownership` does not depend on `op.status`).
  2. An operation with `dest_published=False` can never delete or move a destination.
  3. A matching SHA-256 hash alone never proves ownership; persistent `(dest_dev, dest_ino)` identity (or verified same-inode kernel hardlink during pending `MOVE`) is required.
  4. Ambiguous recoveries preserve all files and mark `status="conflict"`.
  5. Operations in `conflict` never automatically become destructive on retry.
- **Authorization (`core/authorization.py` & `core/executor.py`):** Execution snapshots enabled folders and rules into immutable deep-copied tuples prior to `require_destructive_authorization()` and never re-queries SQLite mid-batch.
- **API & Web UI (`web/app.py`, `web/static/app.js`):** Loopback-bound FastAPI server with per-session `X-SiftFlow-Token`, `Host`/`Origin`/`Referer` 403 CSRF guards, and safe DOM manipulation (`createElement`/`textContent`).

## 2. Explicit Cross-Platform Limits (What Cannot Be Guaranteed)
SiftFlow does **not** guarantee absolute absence of data loss. Known platform limits include:
1. **Irreducible User-Space TOCTOU Window:** Standard Python `os`/`pathlib` cannot perform POSIX `openat(O_NOFOLLOW)` directory-fd-anchored renames or `renameat2(RENAME_NOREPLACE)` universally across Linux and Windows. While SiftFlow checks `os.fstat` vs `lstat` inodes, re-verifies SHA-256 digests, and uses `O_CREAT|O_EXCL` and `os.link` no-clobber primitives, a hostile or concurrent process modifying files in the microsecond window between verification and `os.replace()`/`unlink()` cannot be prevented in user space.
2. **Windows Specifics:** Cross-volume moves cannot use `os.link`; `os.replace()` can fail with `PermissionError` if another application holds an open handle without `FILE_SHARE_DELETE`; NTFS ACLs, EFS encryption, and Alternate Data Streams (ADS) are not preserved by `shutil.copystat()`.
3. **Power Loss / Hardware Faults:** While SQLite `PRAGMA journal_mode=DELETE` + `BEGIN EXCLUSIVE` + online `sqlite3.Connection.backup()` protects database state, unbuffered OS disk caches or hardware failures can still corrupt uncommitted filesystem blocks.
4. **Offline Sandbox Scope:** `ruff`, `bandit`, `pip-audit`, Windows CI, and `.exe`/`.AppImage` compilation are verified in GitHub Actions rather than inside this offline Linux container.

5. **Directory Symlink Policy:** `atomic_copy_exclusive` explicitly scans directory trees (`os.walk(..., followlinks=False)`) and uses `shutil.copytree(..., symlinks=True)` to reject embedded symlinks/junctions rather than dereferencing external targets.
