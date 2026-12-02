from __future__ import annotations

import os
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from .atomic_fs import _safe_cleanup_owned_path, atomic_copy_exclusive, atomic_move_no_clobber, atomic_replace_with_stage, read_fs_identity
from .authorization import require_destructive_authorization
from .backups import create_exclusive_backup, restore_backup_idempotent
from .integrity import compute_path_digest, sha256_single_file
from .locking import execution_lock
from .matcher import matches_rule
from .models import (
    ActionType,
    CollisionPolicy,
    ExecutionBatch,
    PlannedOperation,
    Rule,
)
from .path_validator import get_default_data_dir, is_symlink_or_junction, validate_watch_path
from .planner import (
    compute_validated_destination,
    is_already_in_rule_target,
    is_internal_or_unsafe_item,
    resolve_collision,
)
from .recovery import recover_interrupted_batches, undo_batch
from .storage import Storage

DEFAULT_STABILITY_SECONDS = 0.25

# Backward-compatible aliases for tests & external callers
_compute_path_digest = compute_path_digest
_sha256_single_file = sha256_single_file
_restore_backup_safely = restore_backup_idempotent

__all__ = [
    "DEFAULT_STABILITY_SECONDS",
    "_compute_path_digest",
    "_restore_backup_safely",
    "_sha256_single_file",
    "migrate_legacy_batches",
    "recover_interrupted_batches",
    "run_rules",
    "undo_batch",
]


def migrate_legacy_batches(storage: Storage) -> int:
    """
    Conservative migration:
    - Upgrades verifiable single-file v1:raw_file hashes to v2:manifest.
    - Marks unverified or ambiguous v1:legacy_dir records explicitly as 'v1:legacy_dir' or 'none'
      WITHOUT converting them into trusted v2:manifest hashes.
    """
    migrated = 0
    for batch in storage.list_batches(limit=1000):
        changed = False
        for op in batch.operations:
            if op.status == "executed" and op.source_sha256 and op.hash_version in ("v1:raw_file", "v2:manifest"):
                target = (
                    Path(op.destination_path)
                    if op.action_type in (ActionType.MOVE, ActionType.RENAME, ActionType.TRASH)
                    else Path(op.source_path)
                )
                if target.exists() and target.is_file() and not is_symlink_or_junction(target):
                    if sha256_single_file(target) == op.source_sha256:
                        new_digest = compute_path_digest(target)
                        if new_digest and op.source_sha256 != new_digest:
                            op.source_sha256 = new_digest
                            op.hash_version = "v2:manifest"
                            changed = True

                elif target.exists() and target.is_dir() and op.hash_version != "v1:legacy_dir":
                    if compute_path_digest(target) != op.source_sha256:
                        op.hash_version = "v1:legacy_dir"
                        changed = True
        if changed:
            storage.save_batch(batch)
            migrated += 1
    return migrated


def _build_verified_zip(current_src: Path, tmp_zip: Path, expected_src_sha: str) -> None:
    """Create a ZIP archive preserving empty directories, rejecting symlinks, and verifying integrity."""
    if is_symlink_or_junction(current_src):
        raise RuntimeError(f"Refusing symlink/junction ZIP source: '{current_src}'")
    expected_entries = 0
    with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        if current_src.is_dir():
            root_arc = current_src.name
            zf.writestr(root_arc + "/", b"")
            expected_entries += 1
            for dirpath, dirnames, filenames in os.walk(str(current_src), followlinks=False):
                dp = Path(dirpath)
                rel_dir = dp.relative_to(current_src.parent).as_posix()
                for d in sorted(dirnames):
                    sub = dp / d
                    if is_symlink_or_junction(sub):
                        raise RuntimeError(f"Refusing symlink/junction inside ZIP source: '{sub}'")
                    zf.writestr(f"{rel_dir}/{d}/", b"")
                    expected_entries += 1
                for f in sorted(filenames):
                    sub = dp / f
                    if is_symlink_or_junction(sub) or not sub.is_file():
                        raise RuntimeError(f"Refusing unsafe/non-regular entry in ZIP source: '{sub}'")
                    zf.write(sub, f"{rel_dir}/{f}")
                    expected_entries += 1
        elif current_src.is_file():
            zf.write(current_src, current_src.name)
            expected_entries += 1
        else:
            raise RuntimeError(f"Refusing non-regular ZIP source: '{current_src}'")

    if compute_path_digest(current_src) != expected_src_sha:
        raise RuntimeError("TOCTOU: source modified during ZIP creation")
    with zipfile.ZipFile(tmp_zip, "r") as zf_check:
        bad = zf_check.testzip()
        if bad is not None:
            raise RuntimeError(f"ZIP integrity check failed on entry '{bad}'")
        if len(zf_check.namelist()) != expected_entries:
            raise RuntimeError("ZIP entry count verification failed")

def _lock_path_for(storage: Storage) -> Path:
    return storage.db_path.parent / "siftflow.lock"


def run_rules(
    storage: Storage,
    folder_id: str | None = None,
    dry_run: bool = True,
    trash_dir: Path | None = None,
    backups_dir: Path | None = None,
    stability_seconds: float = DEFAULT_STABILITY_SECONDS,
    allow_destructive: bool = False,
    authorized_rules_digest: str | None = None,
) -> ExecutionBatch:
    with execution_lock(_lock_path_for(storage)):
        return _run_rules_locked(
            storage,
            folder_id=folder_id,
            dry_run=dry_run,
            trash_dir=trash_dir,
            backups_dir=backups_dir,
            stability_seconds=stability_seconds,
            allow_destructive=allow_destructive,
            authorized_rules_digest=authorized_rules_digest,
        )


def _run_rules_locked(
    storage: Storage,
    folder_id: str | None = None,
    dry_run: bool = True,
    trash_dir: Path | None = None,
    backups_dir: Path | None = None,
    stability_seconds: float = DEFAULT_STABILITY_SECONDS,
    allow_destructive: bool = False,
    authorized_rules_digest: str | None = None,
) -> ExecutionBatch:
    data_dir_resolved = get_default_data_dir().resolve()
    if trash_dir is None:
        trash_dir = data_dir_resolved / "trash"
    if backups_dir is None:
        backups_dir = data_dir_resolved / "backups"

    raw_folders = (
        [f for f in [storage.get_folder(folder_id)] if f is not None]
        if folder_id
        else storage.list_folders()
    )
    folders = tuple(
        fld.model_copy(deep=True) if hasattr(fld, "model_copy") else fld.copy(deep=True)
        for fld in raw_folders
    )
    rules_by_folder: dict[str, tuple[Rule, ...]] = {}
    for fld in folders:
        if fld.enabled:
            rules_by_folder[fld.id] = tuple(
                (r.model_copy(deep=True) if hasattr(r, "model_copy") else r.copy(deep=True))
                for r in storage.list_rules(fld.id)
                if r.enabled
            )

    if not dry_run:
        active_rules = [r for fld in folders if fld.enabled for r in rules_by_folder.get(fld.id, ())]
        require_destructive_authorization(
            active_rules,
            allow_destructive=allow_destructive,
            authorized_rules_digest=authorized_rules_digest,
            folders=folders,
        )

    batch_id = f"bat_{uuid.uuid4().hex[:10]}"
    timestamp = datetime.now(timezone.utc).isoformat()
    batch = ExecutionBatch(
        batch_id=batch_id,
        timestamp=timestamp,
        dry_run=dry_run,
        folder_id=folder_id,
        state="simulated" if dry_run else "in_progress",
    )
    if not dry_run:
        storage.save_batch(batch)

    virtual_occupied: set[Path] = set()
    virtual_removed: set[Path] = set()
    virtual_meta: dict[Path, tuple[int, float]] = {}
    op_index = 0

    for folder in folders:
        if not folder.enabled:
            continue
        try:
            base_resolved = validate_watch_path(folder.path, data_dir=data_dir_resolved)
            if not base_resolved.exists() or not base_resolved.is_dir() or is_symlink_or_junction(base_resolved):
                continue
        except (OSError, ValueError):
            continue

        rules = rules_by_folder.get(folder.id, ())
        if not rules:
            continue

        items = sorted(base_resolved.rglob("*") if folder.recursive else base_resolved.iterdir())

        # Grouped Batch Snapshot Stability
        snap1: dict[Path, tuple[int, int]] = {}
        if not dry_run and stability_seconds > 0:
            for it in items:
                if not is_internal_or_unsafe_item(it, data_dir_resolved) and it.is_file():
                    try:
                        st = it.stat()
                        snap1[it] = (st.st_size, st.st_mtime_ns)
                    except OSError:
                        pass
            if snap1:
                time.sleep(stability_seconds)

        for item in items:
            if is_internal_or_unsafe_item(item, data_dir_resolved):
                continue
            if not item.exists():
                continue

            if not dry_run and stability_seconds > 0 and item.is_file():
                try:
                    st2 = item.stat()
                    prev_sig = snap1.get(item)
                    if prev_sig is None or (st2.st_size, st2.st_mtime_ns) != prev_sig:
                        continue
                except OSError:
                    continue

            item_resolved = item.resolve()
            batch.total_scanned += 1
            for rule in rules:
                if folder.recursive and is_already_in_rule_target(item_resolved, rule, base_resolved):
                    continue
                if not matches_rule(item, rule):
                    continue

                batch.total_matched += 1
                current_src = item
                current_src_resolved = item_resolved

                for action in rule.actions:
                    if not dry_run and not current_src.exists():
                        break
                    if dry_run and current_src_resolved in virtual_removed:
                        break

                    vmeta = virtual_meta.get(current_src_resolved) if dry_run else None
                    if vmeta is not None:
                        size_bytes = vmeta[0]
                    else:
                        try:
                            st = current_src.stat()
                            size_bytes = st.st_size if current_src.is_file() else 0
                            if dry_run:
                                vmeta = (size_bytes, st.st_mtime)
                        except OSError:
                            size_bytes = 0

                    try:
                        raw_dest = compute_validated_destination(
                            current_src,
                            action,
                            base_resolved,
                            trash_dir,
                            data_dir_resolved,
                            allowed_targets=folder.allowed_targets,
                            virtual_meta=vmeta,
                        )
                    except ValueError as exc:
                        op = PlannedOperation(
                            op_index=op_index,
                            rule_id=rule.id,
                            rule_name=rule.name,
                            source_path=str(current_src),
                            destination_path="",
                            action_type=action.type,
                            size_bytes=size_bytes,
                            status="rejected",
                            message=str(exc),
                        )
                        batch.operations.append(op)
                        batch.total_errors += 1
                        op_index += 1
                        if not dry_run:
                            storage.save_operation(batch, op)
                        continue

                    if raw_dest == current_src_resolved:
                        batch.operations.append(
                            PlannedOperation(
                                op_index=op_index,
                                rule_id=rule.id,
                                rule_name=rule.name,
                                source_path=str(current_src),
                                destination_path=str(raw_dest),
                                action_type=action.type,
                                size_bytes=size_bytes,
                                status="skipped",
                                message="Already at destination (anti-loop)",
                            )
                        )
                        op_index += 1
                        continue

                    final_dest = resolve_collision(
                        raw_dest,
                        action.collision,
                        virtual_occupied=virtual_occupied if dry_run else None,
                        virtual_removed=virtual_removed if dry_run else None,
                    )

                    if final_dest is None:
                        batch.operations.append(
                            PlannedOperation(
                                op_index=op_index,
                                rule_id=rule.id,
                                rule_name=rule.name,
                                source_path=str(current_src),
                                destination_path=str(raw_dest),
                                action_type=action.type,
                                size_bytes=size_bytes,
                                status="skipped",
                                message="Skipped due to collision policy",
                            )
                        )
                        op_index += 1
                        continue

                    if dry_run:
                        virtual_occupied.add(final_dest)
                        if vmeta is not None:
                            virtual_meta[final_dest] = vmeta
                        if action.type in (ActionType.MOVE, ActionType.RENAME, ActionType.TRASH):
                            virtual_removed.add(current_src_resolved)
                            virtual_occupied.discard(current_src_resolved)
                        batch.operations.append(
                            PlannedOperation(
                                op_index=op_index,
                                rule_id=rule.id,
                                rule_name=rule.name,
                                source_path=str(current_src),
                                destination_path=str(final_dest),
                                action_type=action.type,
                                size_bytes=size_bytes,
                                status="planned",
                                message="Dry-run simulation",
                            )
                        )
                        if action.type in (ActionType.MOVE, ActionType.RENAME, ActionType.TRASH):
                            current_src = final_dest
                            current_src_resolved = final_dest
                        op_index += 1
                        continue

                    # --- TRANSACTIONAL EXECUTION WITH ATOMIC NO-CLOBBER & STAGING ---
                    src_sha = compute_path_digest(current_src)
                    if src_sha is None:
                        op = PlannedOperation(
                            op_index=op_index,
                            rule_id=rule.id,
                            rule_name=rule.name,
                            source_path=str(current_src),
                            destination_path=str(final_dest),
                            action_type=action.type,
                            size_bytes=size_bytes,
                            status="rejected",
                            hash_version="none",
                            message="Cannot verify source integrity",
                        )
                        batch.operations.append(op)
                        batch.total_errors += 1
                        op_index += 1
                        storage.save_operation(batch, op)
                        continue

                    try:
                        s_dev, s_ino, _ = read_fs_identity(current_src)
                    except OSError:
                        s_dev, s_ino = None, None

                    op = PlannedOperation(
                        op_index=op_index,
                        rule_id=rule.id,
                        rule_name=rule.name,
                        source_path=str(current_src),
                        destination_path=str(final_dest),
                        action_type=action.type,
                        size_bytes=size_bytes,
                        status="pending",
                        hash_version="v2:manifest",
                        source_sha256=src_sha,
                        src_dev=s_dev,
                        src_ino=s_ino,
                        dest_published=False,
                    )
                    op_index += 1
                    batch.operations.append(op)

                    try:
                        orig_dest_sha: str | None = None
                        if action.collision == CollisionPolicy.OVERWRITE and final_dest.exists():
                            op.status = "backup_started"
                            storage.save_operation(batch, op)

                            b_path_str, b_sha, orig_dest_sha = create_exclusive_backup(
                                final_dest, backups_dir, batch_id, op.op_index
                            )
                            op.backup_path = b_path_str
                            op.backup_sha256 = b_sha
                            op.overwritten_existing = True
                            op.status = "backup_verified"
                            storage.save_operation(batch, op)

                        op.status = "pending"
                        storage.save_operation(batch, op)

                        # TOCTOU check on source before execution
                        if compute_path_digest(current_src) != src_sha:
                            op.status = "conflict"
                            op.message = "Aborted: source modified externally before execution (TOCTOU)"
                            batch.total_errors += 1
                            storage.save_operation(batch, op)
                            continue

                        if op.overwritten_existing:
                            assert orig_dest_sha is not None
                            is_mv = action.type in (ActionType.MOVE, ActionType.RENAME, ActionType.TRASH)
                            if action.type == ActionType.ARCHIVE_ZIP:
                                tmp_zip = final_dest.with_name(f".siftflow_zip_{uuid.uuid4().hex}.tmp.zip")
                                tmp_zip_dev_ino: tuple[int, int] | None = None
                                try:
                                    _build_verified_zip(current_src, tmp_zip, src_sha)
                                    tmp_zip_dev_ino = read_fs_identity(tmp_zip)[:2]
                                    op.dest_sha256 = compute_path_digest(tmp_zip)
                                    storage.save_operation(batch, op)
                                    if final_dest.exists() and compute_path_digest(final_dest) != orig_dest_sha:
                                        raise RuntimeError("TOCTOU: destination modified before ZIP replace")
                                    os.replace(str(tmp_zip), str(final_dest))
                                    op.dest_dev, op.dest_ino, op.dest_ctime_ns = read_fs_identity(final_dest)
                                    op.dest_published = True
                                finally:
                                    _safe_cleanup_owned_path(tmp_zip, tmp_zip_dev_ino)
                            else:
                                def _record_stage(ident: tuple[int, int, int]) -> None:
                                    op.dest_dev, op.dest_ino, op.dest_ctime_ns = ident
                                    op.dest_published = True
                                    op.status = "staging_verified"
                                    storage.save_operation(batch, op)

                                op.dest_dev, op.dest_ino, op.dest_ctime_ns = atomic_replace_with_stage(
                                    current_src,
                                    final_dest,
                                    src_sha,
                                    orig_dest_sha,
                                    is_move=is_mv,
                                    on_stage_ready=_record_stage,
                                )
                                op.dest_published = True
                                if is_mv:
                                    current_src = final_dest
                                    current_src_resolved = final_dest
                        else:
                            # No-clobber atomic execution (retry RENAME_COUNTER on concurrent FileExistsError)
                            attempt_dest = final_dest
                            for _retry in range(16):
                                if _retry > 0:
                                    op.destination_path = str(attempt_dest)
                                    op.status = "exec_prepared"
                                    storage.save_operation(batch, op)
                                try:
                                    if action.type in (ActionType.MOVE, ActionType.RENAME, ActionType.TRASH):
                                        op.dest_dev, op.dest_ino, op.dest_ctime_ns = atomic_move_no_clobber(current_src, attempt_dest, src_sha)
                                        op.dest_published = True
                                        op.destination_path = str(attempt_dest)
                                        current_src = attempt_dest
                                        current_src_resolved = attempt_dest
                                    elif action.type == ActionType.COPY:
                                        op.dest_dev, op.dest_ino, op.dest_ctime_ns = atomic_copy_exclusive(current_src, attempt_dest, src_sha)
                                        op.dest_published = True
                                        op.destination_path = str(attempt_dest)
                                    elif action.type == ActionType.ARCHIVE_ZIP:
                                        tmp_zip = attempt_dest.with_name(f".siftflow_zip_{uuid.uuid4().hex}.tmp.zip")
                                        tmp_zip_dev_ino2: tuple[int, int] | None = None
                                        try:
                                            attempt_dest.parent.mkdir(parents=True, exist_ok=True)
                                            _build_verified_zip(current_src, tmp_zip, src_sha)
                                            tmp_zip_dev_ino2 = read_fs_identity(tmp_zip)[:2]
                                            op.dest_sha256 = compute_path_digest(tmp_zip)
                                            storage.save_operation(batch, op)
                                            # Atomic link/no-clobber publish for ZIP
                                            os.link(str(tmp_zip), str(attempt_dest))
                                            op.dest_dev, op.dest_ino, op.dest_ctime_ns = read_fs_identity(attempt_dest)
                                            op.dest_published = True
                                            op.destination_path = str(attempt_dest)
                                        finally:
                                            _safe_cleanup_owned_path(tmp_zip, tmp_zip_dev_ino2)
                                    break
                                except FileExistsError:
                                    if action.collision == CollisionPolicy.SKIP:
                                        op.status = "skipped"
                                        op.message = "Skipped: destination created concurrently"
                                        storage.save_operation(batch, op)
                                        attempt_dest = None
                                        break
                                    elif action.collision == CollisionPolicy.RENAME_COUNTER:
                                        attempt_dest = resolve_collision(raw_dest, CollisionPolicy.RENAME_COUNTER)
                                        continue
                                    raise
                            else:
                                raise FileExistsError(f"Exhausted collision retries for '{raw_dest}'")

                            if attempt_dest is None:
                                continue

                        op.status = "executed"
                        op.message = "Completed"
                        batch.total_executed += 1
                    except Exception as exc:
                        op.status = "error"
                        op.message = str(exc)
                        batch.total_errors += 1

                    storage.save_operation(batch, op)

                if rule.stop_on_match:
                    break

    batch.state = "simulated" if dry_run else "completed"
    storage.save_batch(batch)
    return batch
