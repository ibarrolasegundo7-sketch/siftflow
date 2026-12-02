from __future__ import annotations

import hashlib
import shutil
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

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


def _sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    h = hashlib.sha256()
    try:
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def _expand_template(template: str, src: Path) -> str:
    try:
        st = src.stat()
        mtime = datetime.fromtimestamp(st.st_mtime)
        size_kb = int(st.st_size / 1024) if src.is_file() else 0
    except OSError:
        mtime = datetime.now()
        size_kb = 0

    replacements = {
        "{year}": mtime.strftime("%Y"),
        "{month}": mtime.strftime("%m"),
        "{day}": mtime.strftime("%d"),
        "{stem}": src.stem,
        "{ext}": src.suffix.lstrip("."),
        "{name}": src.name,
        "{parent}": src.parent.name,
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
        safe_name = Path(expanded).name
        return src.with_name(safe_name)

    target_path = Path(expanded).expanduser()
    if not target_path.is_absolute():
        target_path = base_folder / target_path

    if action.type == ActionType.ARCHIVE_ZIP:
        if target_path.suffix.lower() != ".zip":
            target_path = target_path / f"{src.stem}.zip"
        return target_path

    if target_path.suffix and not target_path.is_dir():
        return target_path
    return target_path / src.name


def _is_already_in_rule_target(item: Path, rule: Rule, base_path: Path) -> bool:
    """Prevent recursive automation loops when destination is inside the watched folder."""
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
    if item.name.startswith("."):
        return True
    try:
        item.resolve().relative_to(data_dir.resolve())
        return True
    except ValueError:
        return False


def run_rules(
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
        if not base_path.exists() or not base_path.is_dir():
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

                    raw_dest = _compute_destination(current_src, action, base_path, trash_dir)

                    # Anti-loop: skip if source and destination are identical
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
                        # Update virtual filesystem state so consecutive ops & collisions match real execution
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

                    # Real execution with Write-Ahead Journal + Overwrite Backup
                    src_sha = _sha256_file(current_src)
                    backup_path_str: str | None = None
                    overwritten = False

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

                    try:
                        final_dest.parent.mkdir(parents=True, exist_ok=True)
                        if action.collision == CollisionPolicy.OVERWRITE and final_dest.exists():
                            b_dir = backups_dir / batch_id
                            b_dir.mkdir(parents=True, exist_ok=True)
                            b_file = b_dir / f"{op.op_index}_{final_dest.name}"
                            if final_dest.is_dir():
                                shutil.copytree(str(final_dest), str(b_file), dirs_exist_ok=True)
                                shutil.rmtree(str(final_dest))
                            else:
                                shutil.copy2(str(final_dest), str(b_file))
                            backup_path_str = str(b_file)
                            overwritten = True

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
                                        if sub.is_file():
                                            zf.write(sub, sub.relative_to(current_src.parent))
                                else:
                                    zf.write(current_src, current_src.name)

                        op.status = "executed"
                        op.message = "Completed"
                        op.backup_path = backup_path_str
                        op.overwritten_existing = overwritten
                        batch.total_executed += 1
                    except Exception as exc:
                        op.status = "error"
                        op.message = str(exc)
                        batch.total_errors += 1

                    batch.operations.append(op)
                    storage.save_batch(batch)

                if rule.stop_on_match:
                    break

    batch.state = "simulated" if dry_run else "completed"
    storage.save_batch(batch)
    return batch


def undo_batch(storage: Storage, batch_id: str) -> ExecutionBatch:
    batch = storage.get_batch(batch_id)
    if batch is None:
        raise ValueError(f"Batch '{batch_id}' not found")
    if batch.dry_run:
        raise ValueError("Cannot undo a dry-run batch")
    if batch.reverted:
        raise ValueError(f"Batch '{batch_id}' has already been reverted")

    for op in reversed(batch.operations):
        if op.status != "executed":
            continue
        src = Path(op.source_path)
        dest = Path(op.destination_path)
        try:
            if op.action_type in (ActionType.MOVE, ActionType.RENAME, ActionType.TRASH):
                if dest.exists():
                    if src.exists():
                        # Never silently overwrite an unrelated file created later at src
                        raise FileExistsError(f"Cannot restore '{src}': path is occupied by another file")
                    src.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(dest), str(src))
            elif op.action_type in (ActionType.COPY, ActionType.ARCHIVE_ZIP):
                if dest.exists():
                    if dest.is_dir():
                        shutil.rmtree(dest)
                    else:
                        dest.unlink()

            # Restore any file that had been overwritten at destination
            if op.overwritten_existing and op.backup_path:
                b_path = Path(op.backup_path)
                if b_path.exists():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(b_path), str(dest))

            op.status = "reverted"
            op.message = "Restored safely"
        except Exception as exc:
            op.status = "error"
            op.message = f"Undo failed: {exc}"
            batch.total_errors += 1

    batch.reverted = True
    batch.state = "reverted"
    storage.save_batch(batch)
    return batch


def recover_interrupted_batches(storage: Storage, auto_rollback: bool = True) -> list[ExecutionBatch]:
    """Detect batches left in 'in_progress' after a crash and optionally roll them back."""
    interrupted = storage.list_interrupted_batches()
    recovered: list[ExecutionBatch] = []
    for batch in interrupted:
        if auto_rollback and not batch.reverted and batch.operations:
            recovered.append(undo_batch(storage, batch.batch_id))
        else:
            batch.state = "interrupted"
            storage.save_batch(batch)
            recovered.append(batch)
    return recovered
