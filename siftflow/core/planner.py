from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from .models import Action, ActionType, CollisionPolicy, Rule
from .path_validator import (
    assert_no_symlink_or_junction_in_chain,
    is_symlink_or_junction,
    validate_destination_path,
)


def expand_template(template: str, src: Path, virtual_meta: tuple[int, float] | None = None) -> str:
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
    # Single pass: values inserted from the file name are never re-expanded
    # (a file literally named "{name}.txt" must not trigger a second substitution).
    return _PLACEHOLDER_RE.sub(lambda m: replacements.get(m.group(0), m.group(0)), template)


_PLACEHOLDER_RE = re.compile(r"\{[a-z_]+\}")


def resolve_collision(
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


def compute_validated_destination(
    src: Path,
    action: Action,
    base_resolved: Path,
    trash_dir: Path,
    data_dir: Path,
    allowed_targets: list[str] | None = None,
    virtual_meta: tuple[int, float] | None = None,
) -> Path:
    # Validate raw source chain before any Path.resolve()
    assert_no_symlink_or_junction_in_chain(src, label="Source")

    if action.type == ActionType.TRASH:
        candidate = trash_dir / src.name
        return validate_destination_path(src, candidate, base_resolved, trash_dir, data_dir, allowed_targets=None)

    if not action.target or not action.target.strip():
        raise ValueError("Action target cannot be empty")

    expanded = expand_template(action.target, src, virtual_meta=virtual_meta)
    if action.type == ActionType.RENAME:
        if "/" in expanded or "\\" in expanded or ".." in expanded or not expanded.strip():
            raise ValueError(f"Unsafe rename target: {expanded}")
        candidate = src.with_name(Path(expanded).name)
        return validate_destination_path(src, candidate, base_resolved, trash_dir, data_dir, allowed_targets=allowed_targets)

    raw_target = Path(expanded).expanduser()
    raw_candidate = raw_target if raw_target.is_absolute() else (base_resolved / raw_target)
    # Validate all ancestors, symlinks, and NTFS junctions BEFORE resolving
    resolved_target = assert_no_symlink_or_junction_in_chain(raw_candidate, label="Destination target")

    if not raw_target.is_absolute():
        try:
            resolved_target.relative_to(base_resolved)
        except ValueError as exc:
            raise ValueError(f"Relative target '{action.target}' escapes watched folder") from exc

    if action.type == ActionType.ARCHIVE_ZIP:
        if resolved_target.suffix.lower() != ".zip":
            target_path = raw_candidate / f"{src.stem}.zip"
        else:
            target_path = raw_candidate
    elif not (resolved_target.suffix and not resolved_target.is_dir()):
        target_path = raw_candidate / src.name
    else:
        target_path = raw_candidate

    return validate_destination_path(
        src,
        target_path,
        base_resolved,
        trash_dir,
        data_dir,
        allowed_targets=allowed_targets,
    )


def is_already_in_rule_target(item_resolved: Path, rule: Rule, base_resolved: Path) -> bool:
    for act in rule.actions:
        if act.type in (ActionType.MOVE, ActionType.COPY, ActionType.ARCHIVE_ZIP) and act.target:
            static_prefix = act.target.split("{", 1)[0].rstrip("/\\")
            if not static_prefix:
                continue
            raw_prefix = Path(static_prefix).expanduser()
            candidate = raw_prefix if raw_prefix.is_absolute() else (base_resolved / raw_prefix)
            try:
                prefix_path = assert_no_symlink_or_junction_in_chain(candidate, label="Rule target prefix")
                item_resolved.relative_to(prefix_path)
                return True
            except ValueError:
                continue
    return False


def is_internal_or_unsafe_item(item: Path, data_dir_resolved: Path) -> bool:
    try:
        if item.name.startswith(".") or is_symlink_or_junction(item):
            return True
    except OSError:
        return True
    try:
        item.resolve().relative_to(data_dir_resolved)
        return True
    except ValueError:
        return False
