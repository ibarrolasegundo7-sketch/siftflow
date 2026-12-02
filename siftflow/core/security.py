from __future__ import annotations

import os
import stat
from pathlib import Path

from .models import ActionType, CollisionPolicy, ImportConfigPayload, Rule
from .storage import get_default_data_dir

FORBIDDEN_POSIX_SYSTEM_ROOTS = (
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
)

FORBIDDEN_WINDOWS_SYSTEM_ROOTS = (
    "c:\\windows",
    "c:\\program files",
    "c:\\program files (x86)",
)


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def is_symlink_or_junction(path: Path) -> bool:
    """
    Detect POSIX/Windows symlinks AND Windows NTFS directory junctions.
    Distinguishes valid nonexistent paths (returns False) from real access errors (raises PermissionError/OSError).
    """
    if path.is_symlink():
        return True
    try:
        st = path.lstat()
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    if attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400):
        return True
    return False


def _is_forbidden_system_path(resolved: Path) -> bool:
    if resolved == resolved.parent:
        return True
    norm = str(resolved).rstrip("/\\").lower() or "/"
    if os.name == "nt":
        for win_root in FORBIDDEN_WINDOWS_SYSTEM_ROOTS:
            if norm == win_root or norm.startswith(win_root + "\\"):
                return True
    else:
        if norm == "/var":
            return True
        for posix_root in FORBIDDEN_POSIX_SYSTEM_ROOTS:
            if norm == posix_root or norm.startswith(posix_root + "/"):
                return True
    return False


def validate_watch_path(raw_path: str, data_dir: Path | None = None) -> Path:
    if not raw_path or not raw_path.strip():
        raise ValueError("Watch folder path cannot be empty")
    p = Path(raw_path).expanduser()

    # Check p and any existing ancestor for symlinks/junctions or access errors
    for candidate in (p, *p.parents):
        try:
            if is_symlink_or_junction(candidate):
                raise ValueError(f"Watch folder or ancestor cannot be a symlink or junction: {candidate}")
        except PermissionError as exc:
            raise PermissionError(f"Insufficient permissions to access '{candidate}': {exc}") from exc

    resolved = p.resolve()
    if _is_forbidden_system_path(resolved):
        raise ValueError(f"Refusing system directory or subdirectory as watch folder: {resolved}")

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
    if _is_forbidden_system_path(resolved):
        raise ValueError(f"Refusing deletion of system directory: '{resolved}'")
    if resolved == Path.cwd().resolve():
        raise ValueError(f"Refusing deletion of current working directory: '{resolved}'")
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
