from __future__ import annotations

import shutil
from pathlib import Path

from .atomic_fs import atomic_move_no_clobber, read_fs_identity
from .backups import restore_backup_idempotent
from .integrity import compute_path_digest, verify_path_identity
from .locking import execution_lock
from .models import ActionType, ExecutionBatch, PlannedOperation
from .path_validator import is_symlink_or_junction, validate_safe_deletion_target
from .storage import Storage


def _verify_dest_ownership(op: PlannedOperation, dest: Path) -> None:
    """
    Ensure dest was actually published by this operation and matches its recorded (st_dev, st_ino).
    Ownership NEVER depends on current op.status so retries cannot weaken safety invariants.
    """
    if not op.dest_published:
        raise ValueError(
            f"Refused undo for '{dest}': operation did not publish destination (external file preserved)"
        )
    if dest.exists():
        if op.dest_dev is None or op.dest_ino is None:
            if op.hash_version == "v1:raw_file" and op.action_type in (
                ActionType.MOVE,
                ActionType.RENAME,
                ActionType.TRASH,
            ):
                return
            raise ValueError(
                f"Refused undo for '{dest}': missing persistent filesystem identity (dest_dev/dest_ino)"
            )
        cur_dev, cur_ino, _ = read_fs_identity(dest)
        if (cur_dev, cur_ino) != (op.dest_dev, op.dest_ino):
            raise ValueError(
                f"External file identity mismatch on '{dest}' (expected inode {op.dest_ino}, found {cur_ino}); preserving file"
            )


def _has_pending_dest_ownership(op: PlannedOperation, src: Path, dest: Path) -> bool:
    """
    Verify persistent ownership of dest during pending recovery when both src and dest exist.
    A matching SHA-256 alone NEVER proves ownership.
    """
    if op.dest_published and op.dest_dev is not None and op.dest_ino is not None:
        try:
            cur_d = read_fs_identity(dest)
            return (cur_d[0], cur_d[1]) == (op.dest_dev, op.dest_ino)
        except OSError:
            return False

    # Same-filesystem hardlink move interrupted before dest_published was saved:
    # src and dest literally share the exact same kernel (st_dev, st_ino).
    try:
        if (
            op.action_type in (ActionType.MOVE, ActionType.RENAME, ActionType.TRASH)
            and src.is_file()
            and dest.is_file()
            and not is_symlink_or_junction(src)
            and not is_symlink_or_junction(dest)
        ):
            s_id = read_fs_identity(src)
            d_id = read_fs_identity(dest)
            if (s_id[0], s_id[1]) == (d_id[0], d_id[1]):
                if op.src_dev is None or op.src_ino is None or (s_id[0], s_id[1]) == (op.src_dev, op.src_ino):
                    return True
    except OSError:
        return False

    return False


def _lock_path_for(storage: Storage) -> Path:
    return storage.db_path.parent / "siftflow.lock"


def undo_batch(storage: Storage, batch_id: str, force: bool = False) -> ExecutionBatch:
    with execution_lock(_lock_path_for(storage)):
        return undo_batch_locked(storage, batch_id, force=force)


def undo_batch_locked(storage: Storage, batch_id: str, force: bool = False) -> ExecutionBatch:
    batch = storage.get_batch(batch_id)
    if batch is None:
        raise ValueError(f"Batch '{batch_id}' not found")
    if batch.dry_run:
        raise ValueError("Cannot undo a dry-run batch")
    if batch.reverted or batch.state == "reverted":
        raise ValueError(f"Batch '{batch_id}' has already been reverted")

    batch.state = "restoring"
    storage.save_batch(batch)

    undo_errors = 0
    conflicts = 0

    for op in reversed(batch.operations):
        if op.status in ("reverted", "skipped", "planned", "rejected", "validated"):
            continue
        if op.status not in (
            "executed",
            "pending",
            "staging_verified",
            "exec_prepared",
            "exec_applied",
            "backup_started",
            "backup_verified",
            "restore_started",
            "restore_applied",
            "error",
            "conflict",
        ):
            continue

        if not op.source_path.strip() or not op.destination_path.strip():
            op.status = "conflict"
            op.message = "Refused undo: empty source or destination path"
            conflicts += 1
            storage.save_operation(batch, op)
            continue

        src = Path(op.source_path)
        dest = Path(op.destination_path)
        pre_status = op.status
        hver = op.hash_version

        op.status = "restore_started"
        storage.save_operation(batch, op)

        try:
            # Conservative rule: refuse destructive Undo when hash is missing or ambiguous legacy_dir
            if hver in ("none", "v1:legacy_dir") or not op.source_sha256:
                raise ValueError(
                    f"Unverifiable record (hash_version={hver}); preserving files and refusing destructive Undo"
                )

            # 1a. Interrupted during pending MOVE/RENAME/TRASH when BOTH src and dest exist
            if (
                pre_status in ("backup_started", "backup_verified", "staging_verified", "pending", "exec_prepared", "restore_started")
                and op.action_type in (ActionType.MOVE, ActionType.RENAME, ActionType.TRASH)
                and src.exists()
                and dest.exists()
            ):
                ok_s, _ = verify_path_identity(src, op.source_sha256, hash_version=hver)
                # Case i: OVERWRITE crashed BEFORE os.replace -> dest still matches backup_sha256
                if ok_s and op.overwritten_existing and op.backup_sha256:
                    ok_b_dest, _ = verify_path_identity(
                        dest, op.backup_sha256, hash_version="v2:manifest", allow_legacy_raw_file=True
                    )
                    if ok_b_dest:
                        op.status = "reverted"
                        op.message = "Recovered pending overwrite (source & original dest both intact)"
                        storage.save_operation(batch, op)
                        continue
                # Case ii: link/copy finished BEFORE src.unlink() -> requires persistent dest ownership!
                ok_d, _ = verify_path_identity(dest, op.source_sha256, hash_version=hver)
                if ok_s and ok_d:
                    if not _has_pending_dest_ownership(op, src, dest):
                        raise ValueError(
                            f"Conflict: cannot verify persistent ownership of '{dest}' during pending recovery; preserving both files"
                        )
                    validate_safe_deletion_target(dest)
                    if dest.is_dir():
                        shutil.rmtree(dest)
                    else:
                        dest.unlink()
                    restore_backup_idempotent(op, dest, force=force)
                    op.status = "reverted"
                    op.message = "Recovered pending hardlink/copy (removed incomplete dest, kept verified src)"
                    storage.save_operation(batch, op)
                    continue
                raise ValueError(
                    f"Conflict: ambiguous pending state with both '{src}' and '{dest}' present; preserving files"
                )

            # 1b. Interrupted before file mutation completed (source intact & dest absent)
            if (
                pre_status in ("backup_started", "backup_verified", "staging_verified", "exec_prepared", "pending", "restore_started")
                and src.exists()
                and not dest.exists()
            ):
                ok_src, msg_src = verify_path_identity(src, op.source_sha256, hash_version=hver)
                if not ok_src and not force:
                    raise ValueError(f"Conflict: source '{src}' failed integrity verification ({msg_src})")
                if op.overwritten_existing and op.backup_path:
                    restore_backup_idempotent(op, dest, force=force)
                    if not dest.exists():
                        raise RuntimeError("Post-condition failed: overwritten backup not restored")
                op.status = "reverted"
                op.message = "Recovered safely (source verified, backup restored if any)"
                storage.save_operation(batch, op)
                continue

            if op.action_type in (ActionType.MOVE, ActionType.RENAME, ActionType.TRASH):
                # Idempotent check if prior restore already moved dest -> src
                if not dest.exists() or (
                    pre_status == "restore_applied"
                    and src.exists()
                    and verify_path_identity(src, op.source_sha256, hash_version=hver)[0]
                ):
                    if src.exists():
                        ok_s, msg_s = verify_path_identity(src, op.source_sha256, hash_version=hver)
                        if ok_s or force:
                            restore_backup_idempotent(op, dest, force=force)
                            op.status = "reverted"
                            op.message = "Source already restored and verified"
                            storage.save_operation(batch, op)
                            continue
                        raise ValueError(f"Conflict: source '{src}' failed verification: {msg_s}")
                    raise FileNotFoundError(f"Conflict: neither source '{src}' nor destination '{dest}' exists")

                _verify_dest_ownership(op, dest)
                if not force:
                    ok_d, msg_d = verify_path_identity(dest, op.source_sha256, hash_version=hver)
                    if not ok_d:
                        raise ValueError(f"Aborted undo for '{dest}': {msg_d}")

                if src.exists():
                    raise FileExistsError(f"Cannot restore '{src}': path is occupied by another file")

                d_digest = compute_path_digest(dest)
                if d_digest is None:
                    raise RuntimeError(f"Cannot hash '{dest}' before restoring")
                atomic_move_no_clobber(dest, src, d_digest)

                op.status = "restore_applied"
                storage.save_operation(batch, op)

                if not src.exists():
                    raise RuntimeError("Post-condition failed: source not present after restore")
                if not force:
                    ok_post, msg_post = verify_path_identity(src, op.source_sha256, hash_version=hver)
                    if not ok_post:
                        raise RuntimeError(f"Post-condition failed: {msg_post}")

            elif op.action_type == ActionType.COPY:
                if dest.exists():
                    _verify_dest_ownership(op, dest)
                    validate_safe_deletion_target(dest)
                    # Bounded force: NEVER delete COPY if original src is missing or modified without explicit verification
                    if not src.exists():
                        raise FileNotFoundError(
                            f"Aborted undo: original '{src}' missing; keeping copy '{dest}' as sole surviving data"
                        )
                    ok_s, msg_s = verify_path_identity(src, op.source_sha256, hash_version=hver)
                    if not ok_s:
                        raise ValueError(f"Aborted undo (even with force): original '{src}' modified ({msg_s}); keeping sole surviving copy '{dest}'")
                    ok_d, msg_d = verify_path_identity(dest, op.source_sha256, hash_version=hver)
                    if not ok_d:
                        if force:
                            q_dir = storage.db_path.parent / "quarantine" / batch.batch_id
                            q_dir.mkdir(parents=True, exist_ok=True)
                            q_dest = q_dir / f"{op.op_index}_{dest.name}"
                            d_cur = compute_path_digest(dest)
                            if d_cur is not None and not q_dest.exists():
                                atomic_move_no_clobber(dest, q_dest, d_cur)
                                raise ValueError(
                                    f"Modified copy quarantined at '{q_dest}' (not deleted under force=True): {msg_d}"
                                )
                        raise ValueError(f"Aborted undo for '{dest}': {msg_d}")

                    if dest.is_dir():
                        shutil.rmtree(dest)
                    else:
                        dest.unlink()
                elif not src.exists():
                    raise FileNotFoundError(f"Conflict: neither original '{src}' nor copy '{dest}' exists")

            elif op.action_type == ActionType.ARCHIVE_ZIP:
                if dest.exists():
                    _verify_dest_ownership(op, dest)
                    validate_safe_deletion_target(dest)
                    # Bounded force: NEVER delete an unknown ZIP lacking dest_sha256!
                    if not op.dest_sha256:
                        raise ValueError(f"Refused deletion of '{dest}': unknown ZIP identity (missing dest_sha256)")
                    if not src.exists():
                        raise FileNotFoundError(
                            f"Aborted undo: original '{src}' missing; keeping archive '{dest}' as sole surviving data"
                        )
                    ok_s, msg_s = verify_path_identity(src, op.source_sha256, hash_version=hver)
                    if not ok_s:
                        raise ValueError(f"Aborted undo (even with force): original '{src}' modified ({msg_s}); keeping sole surviving archive '{dest}'")
                    ok_z, msg_z = verify_path_identity(dest, op.dest_sha256, hash_version="v2:manifest")
                    if not ok_z:
                        if force:
                            q_dir = storage.db_path.parent / "quarantine" / batch.batch_id
                            q_dir.mkdir(parents=True, exist_ok=True)
                            q_dest = q_dir / f"{op.op_index}_{dest.name}"
                            z_cur = compute_path_digest(dest)
                            if z_cur is not None and not q_dest.exists():
                                atomic_move_no_clobber(dest, q_dest, z_cur)
                                raise ValueError(
                                    f"Modified archive quarantined at '{q_dest}' (not deleted under force=True): {msg_z}"
                                )
                        raise ValueError(f"Aborted undo for '{dest}': {msg_z}")
                    dest.unlink()
                elif not src.exists():
                    raise FileNotFoundError(f"Conflict: neither original '{src}' nor archive '{dest}' exists")

            restore_backup_idempotent(op, dest, force=force)
            if op.overwritten_existing and op.backup_path and not dest.exists():
                raise RuntimeError("Post-condition failed: overwritten destination backup was not restored")

            op.status = "reverted"
            op.message = "Restored safely"
        except (FileNotFoundError, FileExistsError, ValueError) as exc:
            op.status = "conflict"
            op.message = f"Conflict: {exc}"
            batch.total_errors += 1
            conflicts += 1
        except Exception as exc:
            op.status = "error"
            op.message = f"Undo failed: {exc}"
            batch.total_errors += 1
            undo_errors += 1

        storage.save_operation(batch, op)

    if undo_errors == 0 and conflicts == 0:
        batch.reverted = True
        batch.state = "reverted"
    elif conflicts > 0 and undo_errors == 0:
        batch.reverted = False
        batch.state = "conflict"
    else:
        batch.reverted = False
        batch.state = "partially_reverted"
    storage.save_batch(batch)
    return batch


def recover_interrupted_batches(storage: Storage, auto_rollback: bool = True) -> list[ExecutionBatch]:
    with execution_lock(_lock_path_for(storage)):
        interrupted = storage.list_interrupted_batches()
        recovered: list[ExecutionBatch] = []
        for batch in interrupted:
            if auto_rollback and not batch.reverted and batch.operations:
                recovered.append(undo_batch_locked(storage, batch.batch_id))
            else:
                batch.state = "interrupted"
                storage.save_batch(batch)
                recovered.append(batch)
        return recovered
