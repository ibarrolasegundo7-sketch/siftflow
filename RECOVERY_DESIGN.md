# SiftFlow Transactional & Recovery Design (`v1.3.0-beta.1`)

## Fundamental Constraint
SQLite and the filesystem do not share a two-phase atomic commit. SiftFlow bridges this gap using a Write-Ahead Execution Log (`batch_operations` + `batches`), exclusive backups, atomic filesystem primitives, and idempotent post-condition recovery.

## State Machine
- **Operation States:** `planned` -> `validated` -> `rejected` (never undone) | `backup_started` -> `backup_verified` -> `exec_prepared` -> `pending` -> `exec_applied` -> `executed` | `skipped` | `restore_started` -> `restore_applied` -> `reverted` | `conflict` | `error`.
- **Batch States:** `simulated`, `in_progress`, `completed`, `interrupted`, `restoring`, `partially_reverted`, `reverted`, `conflict`.

## Interruption Recovery Matrix
1. **Crash during `backup_started` / `backup_verified` / `pending` (before mutation):** `src` intact, `dest` untouched -> verified via SHA-256 and marked `reverted`.
2. **Crash after `os.link` / `atomic_copy_exclusive` before `src.unlink()` (`SIGKILL`):** Both `src` and `dest` exist and match `source_sha256` -> incomplete `dest` removed safely, `src` preserved, marked `reverted`.
3. **Crash during `OVERWRITE` before `os.replace(stage, dest)`:** `src` matches `source_sha256` and `dest` still matches `backup_sha256` -> marked `reverted` with zero data loss.
4. **Crash during `Undo` (`restoring` / `restore_started`):** Re-running `recover_interrupted_batches()` checks whether `src` and/or `backup` are already restored with matching digests and completes idempotently.
5. **Unverifiable / Missing Data (`none`, `v1:legacy_dir`, external modification, missing sole original):** Classified as `conflict`; all surviving copies and backups are preserved untouched.
