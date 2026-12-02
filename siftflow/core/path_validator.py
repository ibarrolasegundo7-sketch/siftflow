from __future__ import annotations

import os
import stat
from pathlib import Path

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


def get_default_data_dir() -> Path:
    return Path.home() / ".siftflow"


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def is_symlink_or_junction(path: Path) -> bool:
    """
    Detect POSIX/Windows symlinks AND Windows NTFS directory junctions (reparse points).
    Returns False for valid nonexistent paths; raises PermissionError/OSError on real access failures.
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


def assert_no_symlink_or_junction_in_chain(path: Path, label: str = "Path") -> Path:
    """
    Validate symlinks and NTFS junctions BOTH before and after resolving the path,
    preventing symlinked ancestors from silently redirecting operations.
    """
    for candidate in (path, *path.parents):
        try:
            if is_symlink_or_junction(candidate):
                raise ValueError(f"{label} or ancestor cannot be a symlink or junction: {candidate}")
        except PermissionError as exc:
            raise PermissionError(f"Insufficient permissions to access '{candidate}': {exc}") from exc

    resolved = path.resolve()
    for candidate in (resolved, *resolved.parents):
        try:
            if is_symlink_or_junction(candidate):
                raise ValueError(f"Resolved {label.lower()} or ancestor cannot be a symlink or junction: {candidate}")
        except PermissionError as exc:
            raise PermissionError(f"Insufficient permissions to access '{candidate}': {exc}") from exc
    return resolved


def is_forbidden_system_path(resolved: Path) -> bool:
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
    resolved = assert_no_symlink_or_junction_in_chain(p, label="Watch folder")

    if is_forbidden_system_path(resolved):
        raise ValueError(f"Refusing system directory or subdirectory as watch folder: {resolved}")

    internal = (data_dir or get_default_data_dir()).resolve()
    if is_within(resolved, internal):
        raise ValueError("Cannot watch SiftFlow internal data directory")
    return resolved


def validate_destination_path(
    src: Path,
    dest: Path,
    base_resolved: Path,
    trash_dir: Path,
    data_dir: Path,
    allowed_targets: list[str] | None = None,
) -> Path:
    """Validate destination paths (both relative and absolute) against security invariants."""
    dest_resolved = assert_no_symlink_or_junction_in_chain(dest, label="Destination")
    src_resolved = assert_no_symlink_or_junction_in_chain(src, label="Source")

    if is_forbidden_system_path(dest_resolved):
        raise ValueError(f"Refusing system directory as destination: {dest_resolved}")

    # Allow trash_dir explicitly, block other internal SiftFlow paths
    trash_resolved = trash_dir.resolve()
    data_resolved = data_dir.resolve()
    if is_within(dest_resolved, data_resolved) and not is_within(dest_resolved, trash_resolved):
        raise ValueError(f"Refusing internal SiftFlow directory as destination: {dest_resolved}")

    # Prevent moving/copying a directory into itself
    if src.is_dir() and is_within(dest_resolved, src_resolved):
        raise ValueError(f"Destination '{dest_resolved}' cannot be inside source directory '{src_resolved}'")

    # Explicit policy: external destinations outside base_resolved are forbidden unless explicitly permitted in allowed_targets
    if not is_within(dest_resolved, trash_resolved):
        allowed_roots = [base_resolved] + [
            assert_no_symlink_or_junction_in_chain(Path(t).expanduser(), label="Allowed target")
            for t in (allowed_targets or [])
        ]
        if not any(is_within(dest_resolved, r) for r in allowed_roots):
            raise ValueError(
                f"Destination '{dest_resolved}' is outside authorized folder roots (external target not in allowed_targets)"
            )

    return dest_resolved


def validate_safe_deletion_target(target: Path, allowed_roots: list[Path] | None = None) -> Path:
    raw = str(target).strip()
    if not raw or raw in (".", ".."):
        raise ValueError(f"Refusing unsafe deletion target: '{raw}'")
    resolved = assert_no_symlink_or_junction_in_chain(target, label="Deletion target")
    if is_forbidden_system_path(resolved):
        raise ValueError(f"Refusing deletion of system directory: '{resolved}'")
    if resolved == Path.cwd().resolve():
        raise ValueError(f"Refusing deletion of current working directory: '{resolved}'")
    if allowed_roots is not None:
        if not any(is_within(resolved, r.resolve()) for r in allowed_roots):
            raise ValueError(f"Deletion target '{resolved}' is outside allowed roots")
    return resolved
