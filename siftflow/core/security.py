from __future__ import annotations

import os
import stat
from pathlib import Path

from .storage import get_default_data_dir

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
    norm = str(resolved).rstrip("/\\").lower()
    if not norm:
        norm = "/"
    if norm in FORBIDDEN_SYSTEM_PATHS:
        raise ValueError(f"Refusing system directory as watch folder: {resolved}")
    internal = (data_dir or get_default_data_dir()).resolve()
    try:
        resolved.relative_to(internal)
        raise ValueError("Cannot watch SiftFlow internal data directory")
    except ValueError:
        pass
    return resolved


def validate_safe_deletion_target(target: Path, allowed_roots: list[Path] | None = None) -> Path:
    """Hard guard before any unlink/rmtree: forbid empty paths, CWD, roots, and symlinks."""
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
    norm = str(resolved).rstrip("/\\").lower()
    if norm in FORBIDDEN_SYSTEM_PATHS:
        raise ValueError(f"Refusing deletion of system directory: '{resolved}'")
    if allowed_roots is not None:
        if not any(_is_within(resolved, r.resolve()) for r in allowed_roots):
            raise ValueError(f"Deletion target '{resolved}' is outside allowed roots")
    return resolved


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False
