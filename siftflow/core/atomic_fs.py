from __future__ import annotations

import errno
import os
import shutil
import stat
import uuid
from pathlib import Path
from typing import Callable

from .integrity import compute_path_digest
from .path_validator import is_symlink_or_junction, validate_safe_deletion_target


def preserve_metadata(src: Path, dest: Path) -> None:
    """
    Preserve POSIX permissions, timestamps (atime_ns/mtime_ns), Windows attributes,
    and POSIX extended attributes (when supported), without ever widening permissions.
    """
    try:
        shutil.copystat(str(src), str(dest), follow_symlinks=False)
    except OSError:
        # Fallback: at minimum copy mode & mtime
        try:
            st = src.lstat()
            os.chmod(str(dest), stat.S_IMODE(st.st_mode))
            os.utime(str(dest), ns=(st.st_atime_ns, st.st_mtime_ns))
        except OSError:
            pass

    # Best-effort POSIX xattrs
    if hasattr(os, "listxattr") and hasattr(os, "getxattr") and hasattr(os, "setxattr"):
        try:
            for attr in os.listxattr(str(src), follow_symlinks=False):
                val = os.getxattr(str(src), attr, follow_symlinks=False)
                os.setxattr(str(dest), attr, val, follow_symlinks=False)
        except OSError:
            pass


def read_fs_identity(path: Path) -> tuple[int, int, int]:
    st = path.lstat()
    return (int(st.st_dev), int(st.st_ino), int(getattr(st, "st_ctime_ns", 0)))


def atomic_copy_exclusive(src: Path, dest: Path, expected_src_digest: str) -> tuple[int, int, int]:
    """
    Copy src to dest failing with FileExistsError if dest already exists (kernel-atomic no-clobber),
    creating new files restrictively (0o600) first before preserving exact metadata,
    and verifying destination digest matches expected_src_digest.
    Returns (st_dev, st_ino, st_ctime_ns) of the newly created destination.
    """
    if is_symlink_or_junction(src):
        raise RuntimeError(f"Refusing symlink/junction copy source: '{src}'")

    dest.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(str(src), str(dest), symlinks=False, dirs_exist_ok=False)
        preserve_metadata(src, dest)
        dest_digest = compute_path_digest(dest)
        if dest_digest != expected_src_digest:
            raise RuntimeError(f"Copied directory '{dest}' failed digest verification")
        return read_fs_identity(dest)

    src_lstat = src.lstat()
    # Create restrictively with 0o600 so private files are NEVER world-readable even mid-copy
    fd = os.open(str(dest), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as out_f, src.open("rb") as in_f:
            fd_stat = os.fstat(in_f.fileno())
            if (int(fd_stat.st_dev), int(fd_stat.st_ino)) != (int(src_lstat.st_dev), int(src_lstat.st_ino)):
                raise RuntimeError("TOCTOU: source inode changed while opening for copy")
            shutil.copyfileobj(in_f, out_f, length=1024 * 1024)
            out_f.flush()
            os.fsync(out_f.fileno())
    except Exception:
        try:
            if dest.exists() and not is_symlink_or_junction(dest):
                dest.unlink()
        except OSError:
            pass
        raise

    preserve_metadata(src, dest)
    dest_digest = compute_path_digest(dest)
    if dest_digest != expected_src_digest:
        try:
            dest.unlink()
        except OSError:
            pass
        raise RuntimeError(f"Copied file '{dest}' failed digest verification")
    return read_fs_identity(dest)


def atomic_move_no_clobber(src: Path, dest: Path, expected_src_digest: str) -> tuple[int, int, int]:
    """
    Move src to dest without ever overwriting an existing destination:
    - Same-FS regular file: os.link(src, dest) [atomic EEXIST] -> verify src & dest share exact
      same (st_dev, st_ino) AND digest -> unlink(src). Prevents hardlink replacement TOCTOU.
    - Directory or Cross-device (EXDEV): atomic_copy_exclusive + re-verify src + remove src.
    Returns (st_dev, st_ino, st_ctime_ns) of dest.
    """
    if is_symlink_or_junction(src):
        raise RuntimeError(f"Refusing symlink/junction move source: '{src}'")

    dest.parent.mkdir(parents=True, exist_ok=True)

    if src.is_file() and not is_symlink_or_junction(src):
        try:
            os.link(str(src), str(dest))
            st_src = src.lstat()
            st_dest = dest.lstat()
            # Inode identity guard: if another process replaced src with a new file, inodes differ!
            if (st_src.st_dev, st_src.st_ino) != (st_dest.st_dev, st_dest.st_ino):
                dest.unlink()
                raise RuntimeError("TOCTOU: source inode replaced externally during hardlink move")
            if compute_path_digest(dest) != expected_src_digest:
                dest.unlink()
                raise RuntimeError("TOCTOU: source modified during hardlink move")
            validate_safe_deletion_target(src)
            src.unlink()
            return (int(st_dest.st_dev), int(st_dest.st_ino), int(getattr(st_dest, "st_ctime_ns", 0)))
        except OSError as exc:
            if exc.errno == errno.EEXIST:
                raise FileExistsError(f"Destination '{dest}' already exists (concurrent creation)") from exc
            if exc.errno not in (errno.EXDEV, errno.EPERM, errno.ENOTSUP, getattr(errno, "EOPNOTSUPP", errno.EXDEV)):
                raise

    src_ident_before = read_fs_identity(src)
    ident = atomic_copy_exclusive(src, dest, expected_src_digest)
    if is_symlink_or_junction(src) or read_fs_identity(src)[:2] != src_ident_before[:2] or compute_path_digest(src) != expected_src_digest:
        validate_safe_deletion_target(dest)
        if dest.is_dir():
            shutil.rmtree(str(dest))
        else:
            dest.unlink()
        raise RuntimeError("TOCTOU: source modified during cross-device move")

    validate_safe_deletion_target(src)
    if src.is_dir():
        shutil.rmtree(str(src))
    else:
        src.unlink()
    return ident


def atomic_replace_with_stage(
    src: Path,
    dest: Path,
    expected_src_digest: str,
    expected_dest_digest: str,
    is_move: bool,
    on_stage_ready: Callable[[tuple[int, int, int]], None] | None = None,
) -> tuple[int, int, int]:
    """
    Replace an already-backed-up destination safely using a random uuid4 staging file/dir
    with restrictive 0o600 creation and full metadata preservation.
    """
    if is_symlink_or_junction(src) or is_symlink_or_junction(dest):
        raise RuntimeError("Refusing symlink/junction in atomic replace")

    src_ident_before = read_fs_identity(src)
    stage = dest.with_name(f".siftflow_stage_{uuid.uuid4().hex}_{dest.name}")
    try:
        stage_ident = atomic_copy_exclusive(src, stage, expected_src_digest)
        if on_stage_ready is not None:
            on_stage_ready(stage_ident)

        if is_symlink_or_junction(dest) or (dest.exists() and compute_path_digest(dest) != expected_dest_digest):
            raise RuntimeError("TOCTOU: destination modified externally before atomic replace")
        if is_symlink_or_junction(src) or read_fs_identity(src)[:2] != src_ident_before[:2] or compute_path_digest(src) != expected_src_digest:
            raise RuntimeError("TOCTOU: source modified externally before atomic replace")

        if src.is_file() and (not dest.exists() or dest.is_file()):
            os.replace(str(stage), str(dest))
        else:
            if dest.exists():
                validate_safe_deletion_target(dest)
                if dest.is_dir():
                    shutil.rmtree(str(dest))
                else:
                    dest.unlink()
            os.replace(str(stage), str(dest))

        preserve_metadata(src, dest)
        ident = read_fs_identity(dest)

        if is_move:
            if is_symlink_or_junction(src) or read_fs_identity(src)[:2] != src_ident_before[:2]:
                raise RuntimeError("TOCTOU: source inode changed before unlink after replace")
            validate_safe_deletion_target(src)
            if src.is_dir():
                shutil.rmtree(str(src))
            else:
                src.unlink()
        return ident
    finally:
        if stage.exists() and not is_symlink_or_junction(stage):
            try:
                if stage.is_dir():
                    shutil.rmtree(str(stage))
                else:
                    stage.unlink()
            except OSError:
                pass
