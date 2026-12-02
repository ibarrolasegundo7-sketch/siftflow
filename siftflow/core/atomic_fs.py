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
        try:
            st = src.lstat()
            os.chmod(str(dest), stat.S_IMODE(st.st_mode))
            os.utime(str(dest), ns=(st.st_atime_ns, st.st_mtime_ns))
        except OSError:
            pass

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


def _safe_cleanup_owned_path(path: Path, expected_dev_ino: tuple[int, int] | None) -> None:
    """
    Verify path is not a symlink/junction and matches expected_dev_ino immediately
    before removing a partial copy or temporary file.
    """
    if expected_dev_ino is None:
        return
    try:
        if not path.exists() or is_symlink_or_junction(path):
            return
        cur = read_fs_identity(path)
        if (cur[0], cur[1]) != expected_dev_ino:
            return
        if path.is_dir():
            shutil.rmtree(str(path))
        else:
            path.unlink()
    except OSError:
        pass


def _assert_dir_tree_has_no_symlinks(root: Path) -> None:
    if is_symlink_or_junction(root):
        raise RuntimeError(f"Refusing symlink/junction directory: '{root}'")
    for dirpath, dirnames, filenames in os.walk(str(root), followlinks=False):
        dp = Path(dirpath)
        for d in dirnames:
            sub = dp / d
            if is_symlink_or_junction(sub):
                raise RuntimeError(f"Refusing directory containing symlink/junction: '{sub}'")
        for f in filenames:
            sub = dp / f
            if is_symlink_or_junction(sub):
                raise RuntimeError(f"Refusing directory containing symlink/junction: '{sub}'")


def atomic_copy_exclusive(src: Path, dest: Path, expected_src_digest: str) -> tuple[int, int, int]:
    """
    Copy src to dest failing with FileExistsError if dest already exists (kernel-atomic no-clobber),
    creating new files restrictively (0o600) first before preserving exact metadata,
    rejecting symlinks/junctions inside directories, and verifying identity before any error cleanup.
    """
    if is_symlink_or_junction(src):
        raise RuntimeError(f"Refusing symlink/junction copy source: '{src}'")

    dest.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        _assert_dir_tree_has_no_symlinks(src)
        if dest.exists() or is_symlink_or_junction(dest):
            raise FileExistsError(f"Destination '{dest}' already exists")
        dir_stage = dest.with_name(f".siftflow_dirstage_{uuid.uuid4().hex}_{dest.name}")
        dir_stage.mkdir(mode=0o700, exist_ok=False)
        st_ident = read_fs_identity(dir_stage)
        stage_dev_ino: tuple[int, int] | None = (st_ident[0], st_ident[1])
        claimed_dest_dev_ino: tuple[int, int] | None = None
        try:
            # symlinks=True guarantees copytree never follows symlinks even on race
            shutil.copytree(str(src), str(dir_stage), symlinks=True, dirs_exist_ok=True)
            _assert_dir_tree_has_no_symlinks(dir_stage)
            preserve_metadata(src, dir_stage)
            dest_digest = compute_path_digest(dir_stage)
            if dest_digest != expected_src_digest:
                raise RuntimeError(f"Copied directory '{dest}' failed digest verification")
            if os.name != "nt":
                # Kernel-atomic exclusive directory claim prevents os.rename from overwriting an existing empty dir
                dest.mkdir(mode=0o700, exist_ok=False)
                d_claim = read_fs_identity(dest)
                claimed_dest_dev_ino = (d_claim[0], d_claim[1])
            elif dest.exists() or is_symlink_or_junction(dest):
                raise FileExistsError(f"Destination '{dest}' created concurrently")
            os.rename(str(dir_stage), str(dest))
            stage_dev_ino = None
            claimed_dest_dev_ino = None
            return read_fs_identity(dest)
        except Exception:
            if claimed_dest_dev_ino is not None:
                try:
                    if dest.is_dir() and not any(dest.iterdir()) and read_fs_identity(dest)[:2] == claimed_dest_dev_ino:
                        dest.rmdir()
                except OSError:
                    pass
            raise
        finally:
            _safe_cleanup_owned_path(dir_stage, stage_dev_ino)

    src_lstat = src.lstat()
    # Create restrictively with 0o600 so private files are NEVER world-readable even mid-copy
    fd = os.open(str(dest), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    fd_dest_stat = os.fstat(fd)
    created_dev_ino = (int(fd_dest_stat.st_dev), int(fd_dest_stat.st_ino))
    try:
        with os.fdopen(fd, "wb") as out_f, src.open("rb") as in_f:
            fd_src_stat = os.fstat(in_f.fileno())
            if (int(fd_src_stat.st_dev), int(fd_src_stat.st_ino)) != (int(src_lstat.st_dev), int(src_lstat.st_ino)):
                raise RuntimeError("TOCTOU: source inode changed while opening for copy")
            shutil.copyfileobj(in_f, out_f, length=1024 * 1024)
            out_f.flush()
            os.fsync(out_f.fileno())
    except Exception:
        _safe_cleanup_owned_path(dest, created_dev_ino)
        raise

    preserve_metadata(src, dest)
    dest_digest = compute_path_digest(dest)
    if dest_digest != expected_src_digest:
        _safe_cleanup_owned_path(dest, created_dev_ino)
        raise RuntimeError(f"Copied file '{dest}' failed digest verification")
    return read_fs_identity(dest)


def atomic_move_no_clobber(src: Path, dest: Path, expected_src_digest: str) -> tuple[int, int, int]:
    """
    Move src to dest without ever overwriting an existing destination:
    - Same-FS regular file: os.link(src, dest) [atomic EEXIST] -> verify src & dest share exact
      same (st_dev, st_ino) AND digest -> unlink(src).
    - Directory or Cross-device (EXDEV): atomic_copy_exclusive + re-verify src + remove src.
    """
    if is_symlink_or_junction(src):
        raise RuntimeError(f"Refusing symlink/junction move source: '{src}'")

    dest.parent.mkdir(parents=True, exist_ok=True)

    if src.is_file() and not is_symlink_or_junction(src):
        try:
            os.link(str(src), str(dest))
            st_src = src.lstat()
            st_dest = dest.lstat()
            dest_dev_ino = (int(st_dest.st_dev), int(st_dest.st_ino))
            if (st_src.st_dev, st_src.st_ino) != dest_dev_ino:
                _safe_cleanup_owned_path(dest, dest_dev_ino)
                raise RuntimeError("TOCTOU: source inode replaced externally during hardlink move")
            if compute_path_digest(dest) != expected_src_digest:
                _safe_cleanup_owned_path(dest, dest_dev_ino)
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
    if (
        is_symlink_or_junction(src)
        or read_fs_identity(src)[:2] != src_ident_before[:2]
        or compute_path_digest(src) != expected_src_digest
    ):
        _safe_cleanup_owned_path(dest, (ident[0], ident[1]))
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
    with restrictive 0o600 creation and identity-checked temp cleanup.
    """
    if is_symlink_or_junction(src) or is_symlink_or_junction(dest):
        raise RuntimeError("Refusing symlink/junction in atomic replace")

    src_ident_before = read_fs_identity(src)
    stage = dest.with_name(f".siftflow_stage_{uuid.uuid4().hex}_{dest.name}")
    stage_ident: tuple[int, int, int] | None = None
    try:
        stage_ident = atomic_copy_exclusive(src, stage, expected_src_digest)
        if on_stage_ready is not None:
            on_stage_ready(stage_ident)

        if is_symlink_or_junction(dest) or (dest.exists() and compute_path_digest(dest) != expected_dest_digest):
            raise RuntimeError("TOCTOU: destination modified externally before atomic replace")
        if (
            is_symlink_or_junction(src)
            or read_fs_identity(src)[:2] != src_ident_before[:2]
            or compute_path_digest(src) != expected_src_digest
        ):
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
            if (
                is_symlink_or_junction(src)
                or read_fs_identity(src)[:2] != src_ident_before[:2]
                or compute_path_digest(src) != expected_src_digest
            ):
                raise RuntimeError("TOCTOU: source inode or content changed before unlink after replace")
            validate_safe_deletion_target(src)
            if src.is_dir():
                shutil.rmtree(str(src))
            else:
                src.unlink()
        return ident
    finally:
        if stage_ident is not None:
            _safe_cleanup_owned_path(stage, (stage_ident[0], stage_ident[1]))
