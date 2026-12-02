from __future__ import annotations

import hashlib
import os
import shutil
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from .locking import execution_lock
from .matcher import matches_rule
from .models import (
    Action,
    ActionType,
    CollisionPolicy,
    ExecutionBatch,
    PlannedOperation,
    Rule,
)
from .security import is_symlink_or_junction, validate_safe_deletion_target
from .storage import Storage, get_default_data_dir

DEFAULT_STABILITY_SECONDS = 0.25


def _sha256_single_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _compute_path_digest(path: Path) -> str | None:
    """
    Unambiguous, length-prefixed integrity manifest SHA-256 for a file, symlink, or directory tree.
    """
    try:
        if is_symlink_or_junction(path):
            link_target = os.readlink(path).encode("utf-8", errors="surrogateescape")
            h = hashlib.sha256()
            h.update(f"L|0:|0|{len(link_target)}:".encode("utf-8") + link_target + b"\n")
            return h.hexdigest()

        if not path.exists():
            return None

        if path.is_file():
            st = path.stat()
            file_hash = _sha256_single_file(path).encode("ascii")
            h = hashlib.sha256()
            h.update(f"F|0:|{st.st_size}|{len(file_hash)}:".encode("utf-8") + file_hash + b"\n")
            return h.hexdigest()

        if path.is_dir():
            h = hashlib.sha256()
            entries = sorted(path.rglob("*"), key=lambda p: p.relative_to(path).as_posix())
            for entry in entries:
                rel_b = entry.relative_to(path).as_posix().encode("utf-8")
                if is_symlink_or_junction(entry):
                    lt = os.readlink(entry).encode("utf-8", errors="surrogateescape")
                    h.update(
                        f"L|{len(rel_b)}:".encode("utf-8")
                        + rel_b
                        + f"|0|{len(lt)}:".encode("utf-8")
                        + lt
                        + b"\n"
                    )
                elif entry.is_dir():
                    h.update(f"D|{len(rel_b)}:".encode("utf-8") + rel_b + b"|0|0:\n")
                elif entry.is_file():
                    st = entry.stat()
                    fh = _sha256_single_file(entry).encode("ascii")
                    h.update(
                        f"F|{len(rel_b)}:".encode("utf-8")
                        + rel_b
                        + f"|{st.st_size}|{len(fh)}:".encode("utf-8")
                        + fh
                        + b"\n"
                    )
                else:
                    return None
            return h.hexdigest()
    except OSError:
        return None
    return None


def _matches_digest(path: Path, expected_digest: str) -> bool:
    """
    Verify integrity against the v1.2 manifest digest, with safe backward compatibility
    for legacy v1.0/v1.1 raw single-file SHA-256 hex digests.
    """
    if _compute_path_digest(path) == expected_digest:
        return True
    if path.is_file() and not is_symlink_or_junction(path):
        try:
            return _sha256_single_file(path) == expected_digest
        except OSError:
            return False
    return False


def _is_file_stable(path: Path, stability_seconds: float) -> bool:
    if stability_seconds <= 0 or not path.is_file():
        return True
    try:
        st1 = path.stat()
        time.sleep(stability_seconds)
        st2 = path.stat()
        return (st1.st_size == st2.st_size) and (st1.st_mtime_ns == st2.st_mtime_ns)
    except OSError:
        return False


def _expand_template(template: str, src: Path, virtual_meta: tuple[int, float] | None = None) -> str:
    if virtual_meta is not None:
        size_kb = int(virtual_meta[0] / 1024)
        mtime = datetime.fromtimestamp(virtual_meta[1])
    else:
        try:
            st = src.stat()
            mtime = datetime.fromtimestamp(st.st_mtime)
            size_kb = int(st.st_size / 1024) if src.is_file() else 0
        except OSError:
            mtime = datetime.now()
            size_kb = 0

    safe_stem = src.stem.replace("..", "_").replace("/", "_").replace("\\", "_")
    safe_name = src.name.replace("..", "_").replace("/", "_").replace("\\", "_")
    safe_parent = src.parent.name.replace("..", "_").replace("/", "_").replace("\\", "_")

    replacements = {
        "{year}": mtime.strftime("%Y"),
        "{month}": mtime.strftime("%m"),
        "{day}": mtime.strftime("%d"),
        "{stem}": safe_stem,
        "{ext}": src.suffix.lstrip("."),
        "{name}": safe_name,
        "{parent}": safe_parent,
        "{size_kb}": str(size_kb),
    }
    out = template
    for k, v in replacements.items():
        out = out.replace(k, v)
    return out


def _resolve_collision(
    dest: Path,
    policy: CollisionPolicy,
    virtual_occupied: set[Path] | None = None,
    virtual_removed: set[Path] | None = None,
) -> Path | None:
    def _exists(p: Path) -> bool:
        if virtual_occupied is not None:
            if p in virtual_occupied:
                return True
            if virtual_removed is not None and p in virtual_removed:
                return False
        return p.exists()

    if not _exists(dest):
        return dest
    if policy == CollisionPolicy.SKIP:
        return None
    if policy == CollisionPolicy.OVERWRITE:
        return dest

    counter = 1
    while True:
        candidate = dest.with_name(f"{dest.stem} ({counter}){dest.suffix}")
        if not _exists(candidate):
            return candidate
        counter += 1


def _compute_destination(
    src: Path,
    action: Action,
    base_resolved: Path,
    trash_dir: Path,
    virtual_meta: tuple[int, float] | None = None,
) -> Path:
    if action.type == ActionType.TRASH:
        return trash_dir / src.name

    if not action.target or not action.target.strip():
        raise ValueError("Action target cannot be empty")

    expanded = _expand_template(action.target, src, virtual_meta=virtual_meta)
    if action.type == ActionType.RENAME:
        if "/" in expanded or "\\" in expanded or ".." in expanded or not expanded.strip():
            raise ValueError(f"Unsafe rename target: {expanded}")
        return src.with_name(Path(expanded).name)

    raw_target = Path(expanded).expanduser()
    if not raw_target.is_absolute():
        resolved_target = (base_resolved / raw_target).resolve()
        try:
            resolved_target.relative_to(base_resolved)
        except ValueError as exc:
            raise ValueError(f"Relative target '{action.target}' escapes watched folder") from exc
        target_path = resolved_target
    else:
        target_path = raw_target.resolve()

    if action.type == ActionType.ARCHIVE_ZIP:
        if target_path.suffix.lower() != ".zip":
            target_path = target_path / f"{src.stem}.zip"
        return target_path

    if target_path.suffix and not target_path.is_dir():
        return target_path
    return target_path / src.name


def _is_already_in_rule_target(item_resolved: Path, rule: Rule, base_resolved: Path) -> bool:
    for act in rule.actions:
        if act.type in (ActionType.MOVE, ActionType.COPY, ActionType.ARCHIVE_ZIP) and act.target:
            static_prefix = act.target.split("{", 1)[0].rstrip("/\\")
            if not static_prefix:
                continue
            prefix_path = Path(static_prefix).expanduser()
            if not prefix_path.is_absolute():
                prefix_path = (base_resolved / prefix_path).resolve()
            else:
                prefix_path = prefix_path.resolve()
            try:
                item_resolved.relative_to(prefix_path)
                return True
            except ValueError:
                continue
    return False


def _is_internal_path(item: Path, data_dir_resolved: Path) -> bool:
    if item.name.startswith(".") or is_symlink_or_junction(item):
        return True
    try:
        item.resolve().relative_to(data_dir_resolved)
        return True
    except ValueError:
        return False


def _lock_path_for(storage: Storage) -> Path:
    return storage.db_path.parent / "siftflow.lock"


def _restore_backup_safely(op: PlannedOperation, dest: Path, force: bool = False) -> None:
    """
    Restore an overwrite backup to dest idempotently:
    1. Check dest FIRST: if dest already exists and matches backup_sha256, it was already restored!
    2. Otherwise verify backup exists and matches backup_sha256 before moving it to dest.
    """
    if not (op.overwritten_existing and op.backup_path):
        return

    if dest.exists():
        if op.backup_sha256 and _matches_digest(dest, op.backup_sha256):
            return
        raise FileExistsError(f"Cannot restore backup to '{dest}': destination already exists with different content")

    b_path = Path(op.backup_path)
    if not b_path.exists():
        raise FileNotFoundError(f"Backup missing at '{b_path}'")
    if not force and op.backup_sha256:
        if not _matches_digest(b_path, op.backup_sha256):
            raise ValueError(f"Backup integrity check failed for '{b_path}' (SHA-256 mismatch)")

    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(b_path), str(dest))


def run_rules(
    storage: Storage,
    folder_id: str | None = None,
    dry_run: bool = True,
    trash_dir: Path | None = None,
    backups_dir: Path | None = None,
    stability_seconds: float = DEFAULT_STABILITY_SECONDS,
) -> ExecutionBatch:
    with execution_lock(_lock_path_for(storage)):
        return _run_rules_locked(
            storage,
            folder_id=folder_id,
            dry_run=dry_run,
            trash_dir=trash_dir,
            backups_dir=backups_dir,
            stability_seconds=stability_seconds,
        )


def _run_rules_locked(
    storage: Storage,
    folder_id: str | None = None,
    dry_run: bool = True,
    trash_dir: Path | None = None,
    backups_dir: Path | None = None,
    stability_seconds: float = DEFAULT_STABILITY_SECONDS,
) -> ExecutionBatch:
    data_dir_resolved = get_default_data_dir().resolve()
    if trash_dir is None:
        trash_dir = data_dir_resolved / "trash"
    if backups_dir is None:
        backups_dir = data_dir_resolved / "backups"

    folders = (
        [f for f in [storage.get_folder(folder_id)] if f is not None]
        if folder_id
        else storage.list_folders()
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
        base_resolved = Path(folder.path).expanduser().resolve()
        if not base_resolved.exists() or not base_resolved.is_dir() or is_symlink_or_junction(base_resolved):
            continue

        rules = [r for r in storage.list_rules(folder.id) if r.enabled]
        if not rules:
            continue

        items = sorted(base_resolved.rglob("*") if folder.recursive else base_resolved.iterdir())
        for item in items:
            if _is_internal_path(item, data_dir_resolved):
                continue
            if not item.exists():
                continue
            if not dry_run and not _is_file_stable(item, stability_seconds):
                continue

            item_resolved = item.resolve()
            batch.total_scanned += 1
            for rule in rules:
                if folder.recursive and _is_already_in_rule_target(item_resolved, rule, base_resolved):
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
                        raw_dest = _compute_destination(current_src, action, base_resolved, trash_dir, virtual_meta=vmeta)
                    except ValueError as exc:
                        batch.operations.append(
                            PlannedOperation(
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
                        )
                        batch.total_errors += 1
                        op_index += 1
                        if not dry_run:
                            storage.save_batch(batch)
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

                    final_dest = _resolve_collision(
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

                    # --- TRANSACTIONAL EXECUTION WITH STRICT WAL & BACKUP HASH VERIFICATION ---
                    src_sha = _compute_path_digest(current_src)
                    if src_sha is None:
                        batch.operations.append(
                            PlannedOperation(
                                op_index=op_index,
                                rule_id=rule.id,
                                rule_name=rule.name,
                                source_path=str(current_src),
                                destination_path=str(final_dest),
                                action_type=action.type,
                                size_bytes=size_bytes,
                                status="rejected",
                                message="Cannot verify source integrity",
                            )
                        )
                        batch.total_errors += 1
                        op_index += 1
                        storage.save_batch(batch)
                        continue

                    op = PlannedOperation(
                        op_index=op_index,
                        rule_id=rule.id,
                        rule_name=rule.name,
                        source_path=str(current_src),
                        destination_path=str(final_dest),
                        action_type=action.type,
                        size_bytes=size_bytes,
                        status="pending",
                        source_sha256=src_sha,
                    )
                    op_index += 1
                    batch.operations.append(op)

                    try:
                        if action.collision == CollisionPolicy.OVERWRITE and final_dest.exists():
                            orig_dest_sha = _compute_path_digest(final_dest)
                            if orig_dest_sha is None:
                                raise RuntimeError("Cannot verify original destination integrity before overwrite")

                            op.status = "backup_started"
                            storage.save_batch(batch)

                            b_dir = backups_dir / batch_id
                            b_dir.mkdir(parents=True, exist_ok=True)
                            b_file = b_dir / f"{op.op_index}_{final_dest.name}"
                            if final_dest.is_dir():
                                shutil.copytree(str(final_dest), str(b_file), dirs_exist_ok=True)
                            else:
                                shutil.copy2(str(final_dest), str(b_file))
                            b_sha = _compute_path_digest(b_file)
                            if b_sha is None or b_sha != orig_dest_sha:
                                raise RuntimeError("Backup verification failed: hash mismatch with original destination")
                            op.backup_path = str(b_file)
                            op.backup_sha256 = b_sha
                            op.overwritten_existing = True
                            op.status = "backup_verified"
                            storage.save_batch(batch)

                        op.status = "pending"
                        storage.save_batch(batch)

                        final_dest.parent.mkdir(parents=True, exist_ok=True)
                        if op.overwritten_existing and final_dest.exists():
                            validate_safe_deletion_target(final_dest)
                            if final_dest.is_dir():
                                shutil.rmtree(str(final_dest))
                            else:
                                final_dest.unlink()

                        if action.type in (ActionType.MOVE, ActionType.RENAME, ActionType.TRASH):
                            shutil.move(str(current_src), str(final_dest))
                            current_src = final_dest
                            current_src_resolved = final_dest
                        elif action.type == ActionType.COPY:
                            if current_src.is_dir():
                                shutil.copytree(str(current_src), str(final_dest), dirs_exist_ok=True)
                            else:
                                shutil.copy2(str(current_src), str(final_dest))
                        elif action.type == ActionType.ARCHIVE_ZIP:
                            tmp_zip = final_dest.with_name(f".{final_dest.name}.{op.op_index}.tmp.zip")
                            try:
                                with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                                    if current_src.is_dir():
                                        for sub in current_src.rglob("*"):
                                            if sub.is_file() and not is_symlink_or_junction(sub):
                                                zf.write(sub, sub.relative_to(current_src.parent))
                                    else:
                                        zf.write(current_src, current_src.name)
                                op.dest_sha256 = _compute_path_digest(tmp_zip)
                                storage.save_batch(batch)
                                os.replace(tmp_zip, final_dest)
                            finally:
                                if tmp_zip.exists():
                                    tmp_zip.unlink()

                        op.status = "executed"
                        op.message = "Completed"
                        batch.total_executed += 1
                    except Exception as exc:
                        op.status = "error"
                        op.message = str(exc)
                        batch.total_errors += 1

                    storage.save_batch(batch)

                if rule.stop_on_match:
                    break

    batch.state = "simulated" if dry_run else "completed"
    storage.save_batch(batch)
    return batch


def undo_batch(storage: Storage, batch_id: str, force: bool = False) -> ExecutionBatch:
    with execution_lock(_lock_path_for(storage)):
        return _undo_batch_locked(storage, batch_id, force=force)


def _undo_batch_locked(storage: Storage, batch_id: str, force: bool = False) -> ExecutionBatch:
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
        if op.status in ("reverted", "skipped", "planned", "rejected"):
            continue
        if op.status not in ("executed", "pending", "backup_started", "backup_verified", "restore_started", "error", "conflict"):
            continue

        if not op.source_path.strip() or not op.destination_path.strip():
            op.status = "conflict"
            op.message = "Refused undo: empty source or destination path"
            conflicts += 1
            storage.save_batch(batch)
            continue

        src = Path(op.source_path)
        dest = Path(op.destination_path)
        pre_status = op.status

        op.status = "restore_started"
        storage.save_batch(batch)

        try:
            if pre_status in ("backup_started", "backup_verified", "pending", "restore_started") and src.exists() and not dest.exists():
                if op.overwritten_existing and op.backup_path:
                    _restore_backup_safely(op, dest, force=force)
                if not src.exists():
                    raise RuntimeError("Post-condition failed: source missing after pending recovery")
                op.status = "reverted"
                op.message = "Recovered safely (source intact, backup restored if any)"
                storage.save_batch(batch)
                continue

            if op.action_type in (ActionType.MOVE, ActionType.RENAME, ActionType.TRASH):
                if not dest.exists() or (
                    pre_status == "restore_started"
                    and src.exists()
                    and op.source_sha256
                    and _matches_digest(src, op.source_sha256)
                ):
                    if src.exists() and (not op.source_sha256 or _matches_digest(src, op.source_sha256)):
                        _restore_backup_safely(op, dest, force=force)
                        op.status = "reverted"
                        op.message = "Source already restored"
                        storage.save_batch(batch)
                        continue
                    raise FileNotFoundError(f"Conflict: neither source '{src}' nor destination '{dest}' exists")

                if not force and op.source_sha256:
                    if not _matches_digest(dest, op.source_sha256):
                        raise ValueError(f"Aborted undo for '{dest}': content modified externally (SHA-256 mismatch)")

                if src.exists():
                    raise FileExistsError(f"Cannot restore '{src}': path is occupied by another file")

                src.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(dest), str(src))

                if not src.exists():
                    raise RuntimeError("Post-condition failed: source not present after move")
                if not force and op.source_sha256 and not _matches_digest(src, op.source_sha256):
                    raise RuntimeError("Post-condition failed: restored source digest mismatch")

            elif op.action_type == ActionType.COPY:
                if dest.exists():
                    validate_safe_deletion_target(dest)
                    if not force and op.source_sha256:
                        if not _matches_digest(dest, op.source_sha256):
                            raise ValueError(f"Aborted undo for '{dest}': copy modified externally (SHA-256 mismatch)")
                    if dest.is_dir():
                        shutil.rmtree(dest)
                    else:
                        dest.unlink()
                elif not src.exists():
                    raise FileNotFoundError(f"Conflict: neither original '{src}' nor copy '{dest}' exists")

            elif op.action_type == ActionType.ARCHIVE_ZIP:
                if dest.exists():
                    validate_safe_deletion_target(dest)
                    if not op.dest_sha256:
                        raise ValueError(f"Refused deletion of '{dest}': unknown ZIP identity (missing dest_sha256)")
                    if not force and not _matches_digest(dest, op.dest_sha256):
                        raise ValueError(f"Aborted undo for '{dest}': archive modified externally (SHA-256 mismatch)")
                    dest.unlink()
                elif not src.exists():
                    raise FileNotFoundError(f"Conflict: neither original '{src}' nor archive '{dest}' exists")

            _restore_backup_safely(op, dest, force=force)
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

        storage.save_batch(batch)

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
                recovered.append(_undo_batch_locked(storage, batch.batch_id))
            else:
                batch.state = "interrupted"
                storage.save_batch(batch)
                recovered.append(batch)
        return recovered
