from __future__ import annotations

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
    WatchFolder,
)
from .storage import Storage, get_default_data_dir


def _expand_template(template: str, src: Path) -> str:
    try:
        mtime = datetime.fromtimestamp(src.stat().st_mtime)
    except OSError:
        mtime = datetime.now()
    size_kb = int(src.stat().st_size / 1024) if src.is_file() else 0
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


def _resolve_collision(dest: Path, policy: CollisionPolicy) -> Path | None:
    if not dest.exists():
        return dest
    if policy == CollisionPolicy.SKIP:
        return None
    if policy == CollisionPolicy.OVERWRITE:
        return dest
    # rename_counter
    counter = 1
    while True:
        candidate = dest.with_name(f"{dest.stem} ({counter}){dest.suffix}")
        if not candidate.exists():
            return candidate
        counter += 1


def _compute_destination(src: Path, action: Action, base_folder: Path, trash_dir: Path) -> Path:
    if action.type == ActionType.TRASH:
        return trash_dir / src.name

    expanded = _expand_template(action.target, src)
    if action.type == ActionType.RENAME:
        return src.with_name(expanded)

    target_path = Path(expanded).expanduser()
    if not target_path.is_absolute():
        target_path = base_folder / target_path

    if action.type == ActionType.ARCHIVE_ZIP:
        if target_path.suffix.lower() != ".zip":
            target_path = target_path / f"{src.stem}.zip"
        return target_path

    # MOVE or COPY
    if target_path.suffix and not target_path.is_dir():
        return target_path
    return target_path / src.name


def run_rules(
    storage: Storage,
    folder_id: str | None = None,
    dry_run: bool = True,
    trash_dir: Path | None = None,
) -> ExecutionBatch:
    if trash_dir is None:
        trash_dir = get_default_data_dir() / "trash"

    folders = (
        [f for f in [storage.get_folder(folder_id)] if f is not None]
        if folder_id
        else storage.list_folders()
    )
    batch_id = f"bat_{uuid.uuid4().hex[:10]}"
    timestamp = datetime.now(timezone.utc).isoformat()
    operations: list[PlannedOperation] = []
    total_scanned = 0
    total_matched = 0
    total_executed = 0
    total_errors = 0

    for folder in folders:
        if not folder.enabled:
            continue
        base_path = Path(folder.path).expanduser()
        if not base_path.exists() or not base_path.is_dir():
            continue

        rules = [r for r in storage.list_rules(folder.id) if r.enabled]
        if not rules:
            continue

        items = list(base_path.rglob("*") if folder.recursive else base_path.iterdir())
        for item in items:
            if item.name.startswith("."):
                continue
            total_scanned += 1
            for rule in rules:
                if not matches_rule(item, rule):
                    continue
                total_matched += 1
                current_src = item
                for action in rule.actions:
                    if not current_src.exists():
                        break
                    try:
                        size_bytes = current_src.stat().st_size if current_src.is_file() else 0
                    except OSError:
                        size_bytes = 0

                    raw_dest = _compute_destination(current_src, action, base_path, trash_dir)
                    final_dest = _resolve_collision(raw_dest, action.collision)

                    if final_dest is None:
                        operations.append(
                            PlannedOperation(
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
                        continue

                    if dry_run:
                        operations.append(
                            PlannedOperation(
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
                        continue

                    # Execute real operation
                    try:
                        final_dest.parent.mkdir(parents=True, exist_ok=True)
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

                        total_executed += 1
                        operations.append(
                            PlannedOperation(
                                rule_id=rule.id,
                                rule_name=rule.name,
                                source_path=str(item),
                                destination_path=str(final_dest),
                                action_type=action.type,
                                size_bytes=size_bytes,
                                status="executed",
                                message="Completed",
                            )
                        )
                    except Exception as exc:
                        total_errors += 1
                        operations.append(
                            PlannedOperation(
                                rule_id=rule.id,
                                rule_name=rule.name,
                                source_path=str(current_src),
                                destination_path=str(final_dest),
                                action_type=action.type,
                                size_bytes=size_bytes,
                                status="error",
                                message=str(exc),
                            )
                        )

                if rule.stop_on_match:
                    break

    batch = ExecutionBatch(
        batch_id=batch_id,
        timestamp=timestamp,
        dry_run=dry_run,
        folder_id=folder_id,
        total_scanned=total_scanned,
        total_matched=total_matched,
        total_executed=total_executed,
        total_errors=total_errors,
        reverted=False,
        operations=operations,
    )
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
                    src.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(dest), str(src))
                    op.status = "reverted"
                    op.message = "Restored to original path"
            elif op.action_type in (ActionType.COPY, ActionType.ARCHIVE_ZIP):
                if dest.exists():
                    if dest.is_dir():
                        shutil.rmtree(dest)
                    else:
                        dest.unlink()
                    op.status = "reverted"
                    op.message = "Removed created copy/archive"
        except Exception as exc:
            op.status = "error"
            op.message = f"Undo failed: {exc}"

    batch.reverted = True
    storage.save_batch(batch)
    return batch
