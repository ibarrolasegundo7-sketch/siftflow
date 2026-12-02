from __future__ import annotations

import stat
from pathlib import Path
from typing import TYPE_CHECKING

from .models import ActionType, CollisionPolicy, ImportConfigPayload, Rule
from .storage import get_default_data_dir

if TYPE_CHECKING:
    pass

FORBIDDEN_SYSTEM_PATHS = {
    "/",
    "/bin",
    "/boot",
    "/dev",
    "/etc",
    "/lib",
    "/lib64",
    "/proc",
    "/root",
    "/sbin",
    "/sys",
    "/usr",
    "/var",
    "c:\\",
    "c:\\windows",
    "c:\\program files",
    "c:\\program files (x86)",
}


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def is_symlink_or_junction(path: Path) -> bool:
    """Detect POSIX/Windows symlinks AND Windows NTFS directory junctions (reparse points)."""
    try:
        if path.is_symlink():
            return True
        st = path.lstat()
        if stat.S_ISLNK(st.st_mode):
            return True
        attrs = getattr(st, "st_file_attributes", 0)
        if attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400):
            return True
    except OSError:
        return True
    return False


def validate_watch_path(raw_path: str, data_dir: Path | None = None) -> Path:
    if not raw_path or not raw_path.strip():
        raise ValueError("Watch folder path cannot be empty")
    p = Path(raw_path).expanduser()
    if is_symlink_or_junction(p):
        raise ValueError(f"Watch folder cannot be a symlink or junction: {p}")
    resolved = p.resolve()
    if resolved == resolved.parent:
        raise ValueError(f"Refusing filesystem root as watch folder: {resolved}")
    norm = str(resolved).rstrip("/\\").lower() or "/"
    if norm in FORBIDDEN_SYSTEM_PATHS:
        raise ValueError(f"Refusing system directory as watch folder: {resolved}")
    internal = (data_dir or get_default_data_dir()).resolve()
    if _is_within(resolved, internal):
        raise ValueError("Cannot watch SiftFlow internal data directory")
    return resolved


def validate_safe_deletion_target(target: Path, allowed_roots: list[Path] | None = None) -> Path:
    raw = str(target).strip()
    if not raw or raw in (".", ".."):
        raise ValueError(f"Refusing unsafe deletion target: '{raw}'")
    if is_symlink_or_junction(target):
        raise ValueError(f"Refusing deletion of symlink/junction: '{target}'")
    resolved = target.resolve()
    if resolved == resolved.parent:
        raise ValueError(f"Refusing deletion of filesystem root: '{resolved}'")
    if resolved == Path.cwd().resolve():
        raise ValueError(f"Refusing deletion of current working directory: '{resolved}'")
    norm = str(resolved).rstrip("/\\").lower() or "/"
    if norm in FORBIDDEN_SYSTEM_PATHS:
        raise ValueError(f"Refusing deletion of system directory: '{resolved}'")
    if allowed_roots is not None:
        if not any(_is_within(resolved, r.resolve()) for r in allowed_roots):
            raise ValueError(f"Deletion target '{resolved}' is outside allowed roots")
    return resolved


def has_destructive_actions(rules: list[Rule]) -> bool:
    return any(
        a.type == ActionType.TRASH or a.collision == CollisionPolicy.OVERWRITE
        for r in rules
        for a in r.actions
    )


def validate_import_payload(payload: ImportConfigPayload, data_dir: Path | None = None) -> None:
    if len(payload.folders) > 100 or len(payload.rules) > 500:
        raise ValueError("Import payload exceeds safety limits")
    for f in payload.folders:
        validate_watch_path(f.path, data_dir=data_dir)
    if has_destructive_actions(payload.rules) and not payload.confirm_destructive:
        raise ValueError(
            "Import contains destructive rules (trash/overwrite); explicit confirmation required"
        )
