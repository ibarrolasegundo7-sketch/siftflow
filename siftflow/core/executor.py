from __future__ import annotations

import hashlib
import shutil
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
from .storage import Storage, get_default_data_dir


def _compute_path_digest(path: Path) -> str | None:
    """Compute SHA-256 digest for a file OR an entire directory tree (deterministic)."""
    if not path.exists() or path.is_symlink():
        return None
    h = hashlib.sha256()
    if path.is_file():
        try:
            with path.open("rb") as f:
                for chunk in iter(lambda: f.read(65536), b""):
                    h.update(chunk)
            return h.hexdigest()
        except OSError:
            return None
    if path.is_dir():
        try:
            entries = sorted(
                (p for p in path.rglob("*") if not p.is_symlink()),
                key=lambda p: p.relative_to(path).as_posix(),
            )
            for entry in entries:
                rel = entry.relative_to(path).as_posix().encode("utf-8")
                if entry.is_dir():
                    h.update(b"D:" + rel + b"\n")
                elif entry.is_file():
                    h.update(b"F:" + rel + b":")
                    with entry.open("rb") as f:
                        for chunk in iter(lambda: f.read(65536), b""):
                            h.update(chunk)
                    h.update(b"\n")
            return h.hexdigest()
        except OSError:
            return None
    return None


def _expand_template(template: str, src: Path) -> str:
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
        res = p.resolve()
        if virtual_occupied is not None and res in virtual_occupied:
            return True
        if p.exists():
            if virtual_removed is not None and res in virtual_removed:
                return False
            return True
        return False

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


def _compute_destination(src: Path, action: Action, base_folder: Path, trash_dir: Path) -> Path:
    if action.type == ActionType.TRASH:
        return trash_dir / src.name

    expanded = _expand_template(action.target, src)
    if action.type == ActionType.RENAME:
        if "/" in expanded or "\\" in expanded or ".." in expanded:
            raise ValueError(f"Unsafe rename target: {expanded}")
        return src.with_name(Path(expanded).name)

    raw_target = Path(expanded).expanduser()
    if not raw_target.is_absolute():
        resolved_target = (base_folder / raw_target).resolve()
        try:
            resolved_target.relative_to(base_folder.resolve())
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


def _is_already_in_rule_target(item: Path, rule: Rule, base_path: Path) -> bool:
    item_res = item.resolve()
    for act in rule.actions:
        if act.type in (ActionType.MOVE, ActionType.COPY, ActionType.ARCHIVE_ZIP) and act.target:
            static_prefix = act.target.split("{", 1)[0].rstrip("/\\")
            if not static_prefix:
                continue
            prefix_path = Path(static_prefix).expanduser()
            if not prefix_path.is_absolute():
                prefix_path = (base_path / prefix_path).resolve()
            else:
                prefix_path = prefix_path.resolve()
            try:
                item_res.relative_to(prefix_path)
                return True
            except ValueError:
                continue
    return False


def _is_internal_path(item: Path, data_dir: Path) -> bool:
    if item.name.startswith(".") or item.is_symlink():
        return True
    try:
        item.resolve().relative_to(data_dir.resolve())
        return True
    except ValueError:
        return False


def _lock_path_for(storage: Storage) -> Path:
    return storage.db_path.parent / "siftflow.lock"


def _restore_backup_safely(op: PlannedOperation, dest: Path, force: bool = False) -> None:
    """Restore an overwrite backup to dest without ever deleting the backup on error."""
    if not (op.overwritten_existing and op.backup_path):
        return
    b_path = Path(op.backup_path)
    if not b_path.exists():
        raise FileNotFoundError(f"Backup missing at '{b_path}'")
    if not force and op.backup_sha256:
        actual_b_sha = _compute_path_digest(b_path)
        if actual_b_sha != op.backup_sha256:
            raise ValueError(f"Backup integrity check failed for '{b_path}' (SHA-256 mismatch)")
    if dest.exists():
        raise FileExistsError(f"Cannot restore backup to '{dest}': destination already exists")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(b_path), str(dest))


def run_rules(
    storage: Storage,
    folder_id: str | None = None,
    dry_run: bool = True,
    trash_dir: Path | None = None,
    backups_dir: Path | None = None,
) -> ExecutionBatch:
    with execution_lock(_lock_path_for(storage)):
        return _run_rules_locked(
            storage,
            folder_id=folder_id,
            dry_run=dry_run,
            trash_dir=trash_dir,
            backups_dir=backups_dir,
        )


def _run_rules_locked(
    storage: Storage,
    folder_id: str | None = None,
    dry_run: bool = True,
    trash_dir: Path | None = None,
    backups_dir: Path | None = None,
) -> ExecutionBatch:
    data_dir = get_default_data_dir()
    if trash_dir is None:
        trash_dir = data_dir / "trash"
    if backups_dir is None:
        backups_dir = data_dir / "backups"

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
    op_index = 0

    for folder in folders:
        if not folder.enabled:
            continue
        base_path = Path(folder.path).expanduser().resolve()
        if not base_path.exists() or not base_path.is_dir() or base_path.is_symlink():
            continue

        rules = [r for r in storage.list_rules(folder.id) if r.enabled]
        if not rules:
            continue

        items = sorted(base_path.rglob("*") if folder.recursive else base_path.iterdir())
        for item in items:
            if _is_internal_path(item, data_dir):
                continue
            if not item.exists():
                continue

            batch.total_scanned += 1
            for rule in rules:
                if folder.recursive and _is_already_in_rule_target(item, rule, base_path):
                    continue
                if not matches_rule(item, rule):
                    continue

                batch.total_matched += 1
                current_src = item

                for action in rule.actions:
                    if not dry_run and not current_src.exists():
                        break
                    if dry_run and current_src.resolve() in virtual_removed:
                        break

                    try:
                        size_bytes = current_src.stat().st_size if current_src.is_file() else 0
                    except OSError:
                        size_bytes = 0

                    try:
                        raw_dest = _compute_destination(current_src, action, base_path, trash_dir)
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
                                status="error",
                                message=str(exc),
                            )
                        )
                        batch.total_errors += 1
                        op_index += 1
                        continue

                    if raw_dest.resolve() == current_src.resolve():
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
                        final_res = final_dest.resolve()
                        src_res = current_src.resolve()
                        virtual_occupied.add(final_res)
                        if action.type in (ActionType.MOVE, ActionType.RENAME, ActionType.TRASH):
                            virtual_removed.add(src_res)
                            virtual_occupied.discard(src_res)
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
                        op_index += 1
                        continue

                    # --- TRUE WRITE-AHEAD JOURNAL (WAL) BEFORE ANY MUTATION ---
                    src_sha = _compute_path_digest(current_src)
                    backup_path_str: str | None = None
                    backup_sha: str | None = None
                    overwritten = False

                    if action.collision == CollisionPolicy.OVERWRITE and final_dest.exists():
                        b_dir = backups_dir / batch_id
                        b_dir.mkdir(parents=True, exist_ok=True)
                        b_file = b_dir / f"{op_index}_{final_dest.name}"
                        if final_dest.is_dir():
                            shutil.copytree(str(final_dest), str(b_file), dirs_exist_ok=True)
                        else:
                            shutil.copy2(str(final_dest), str(b_file))
                        backup_sha = _compute_path_digest(b_file)
                        backup_path_str = str(b_file)
                        overwritten = True

                    op = PlannedOperation(
                        op_index=op_index,
                        rule_id=rule.id,
                        rule_name=rule.name,
                        source_path=str(current_src),
                        destination_path=str(final_dest),
                        action_type=action.type,
                        size_bytes=size_bytes,
                        status="pending",
                        backup_path=backup_path_str,
                        backup_sha256=backup_sha,
                        overwritten_existing=overwritten,
                        source_sha256=src_sha,
                    )
                    op_index += 1
                    batch.operations.append(op)
                    storage.save_batch(batch)

                    try:
                        final_dest.parent.mkdir(parents=True, exist_ok=True)
                        if overwritten and final_dest.exists():
                            if final_dest.is_dir():
                                shutil.rmtree(str(final_dest))
                            else:
                                final_dest.unlink()

                        if action.type in (ActionType.MOVE, ActionType.RENAME, ActionType.TRASH):
                            shutil.move(str(current_src), str(final_dest))
                            current_src = final_dest
                        elif action.type == ActionType.COPY:
                            if current_src.is_dir():
                                shutil.copytree(str(current_src), str(final_dest), dirs_exist_ok=True)
                            else:
                                shutil.copy2(str(current_src), str(final_dest))
                        elif action.type == ActionType.ARCHIVE_ZIP:
                            with zipfile.ZipFile(final_dest, "w", zipfile.ZIP_DEFLATED) as zf:
                                if current_src.is_dir():
                                    for sub in current_src.rglob("*"):
                                        if sub.is_file() and not sub.is_symlink():
                                            zf.write(sub, sub.relative_to(current_src.parent))
                                else:
                                    zf.write(current_src, current_src.name)
                            op.dest_sha256 = _compute_path_digest(final_dest)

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

    undo_errors = 0
    for op in reversed(batch.operations):
        if op.status in ("reverted", "skipped", "planned"):
            continue
        if op.status not in ("executed", "pending", "error"):
            continue

        src = Path(op.source_path)
        dest = Path(op.destination_path)

        try:
            if op.status == "pending" and src.exists() and not dest.exists():
                # Crash happened after backup/unlink and before move completed:
                # NEVER delete backup; restore backup back to dest if overwritten!
                _restore_backup_safely(op, dest, force=force)
                op.status = "reverted"
                op.message = "Recovered pending operation (source intact, backup restored if any)"
                continue

            if op.action_type in (ActionType.MOVE, ActionType.RENAME, ActionType.TRASH):
                if dest.exists():
                    if not force and op.source_sha256:
                        current_digest = _compute_path_digest(dest)
                        if current_digest != op.source_sha256:
                            raise ValueError(
                                f"Aborted undo for '{dest}': content modified externally (SHA-256 mismatch)"
                            )
                    if src.exists():
                        raise FileExistsError(f"Cannot restore '{src}': path is occupied by another file")
                    src.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(dest), str(src))
            elif op.action_type == ActionType.COPY:
                if dest.exists():
                    if not force and op.source_sha256:
                        if _compute_path_digest(dest) != op.source_sha256:
                            raise ValueError(
                                f"Aborted undo for '{dest}': copy modified externally (SHA-256 mismatch)"
                            )
                    if dest.is_dir():
                        shutil.rmtree(dest)
                    else:
                        dest.unlink()
            elif op.action_type == ActionType.ARCHIVE_ZIP:
                if dest.exists():
                    if not force and op.dest_sha256:
                        if _compute_path_digest(dest) != op.dest_sha256:
                            raise ValueError(
                                f"Aborted undo for '{dest}': archive modified externally (SHA-256 mismatch)"
                            )
                    dest.unlink()

            _restore_backup_safely(op, dest, force=force)
            op.status = "reverted"
            op.message = "Restored safely"
        except Exception as exc:
            op.status = "error"
            op.message = f"Undo failed: {exc}"
            batch.total_errors += 1
            undo_errors += 1

    if undo_errors == 0:
        batch.reverted = True
        batch.state = "reverted"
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
