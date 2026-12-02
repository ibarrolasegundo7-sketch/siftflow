from __future__ import annotations

import errno
import os
import shutil
import uuid
from pathlib import Path

from .integrity import compute_path_digest
from .path_validator import is_symlink_or_junction, validate_safe_deletion_target


def atomic_copy_exclusive(src: Path, dest: Path, expected_src_digest: str) -> None:
    """
    Copy src to dest failing with FileExistsError if dest already exists (kernel-atomic no-clobber),
    and verify destination digest matches expected_src_digest.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(str(src), str(dest), symlinks=False, dirs_exist_ok=False)
        dest_digest = compute_path_digest(dest)
        if dest_digest != expected_src_digest:
            raise RuntimeError(f"Copied directory '{dest}' failed digest verification")
        return

    fd = os.open(str(dest), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        with os.fdopen(fd, "wb") as out_f, src.open("rb") as in_f:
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

    dest_digest = compute_path_digest(dest)
    if dest_digest != expected_src_digest:
        try:
            dest.unlink()
        except OSError:
            pass
        raise RuntimeError(f"Copied file '{dest}' failed digest verification")


def atomic_move_no_clobber(src: Path, dest: Path, expected_src_digest: str) -> None:
    """
    Move src to dest without ever overwriting an existing destination:
    - Same-FS regular file: os.link(src, dest) [atomic EEXIST] + re-verify src + unlink(src).
    - Directory or Cross-device (EXDEV): atomic_copy_exclusive + re-verify src + remove src.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)

    if src.is_file() and not is_symlink_or_junction(src):
        try:
            os.link(str(src), str(dest))
            # Re-verify source/dest wasn't tampered during link
            if compute_path_digest(dest) != expected_src_digest:
                dest.unlink()
                raise RuntimeError("TOCTOU: source modified during hardlink move")
            validate_safe_deletion_target(src)
            src.unlink()
            return
        except OSError as exc:
            if exc.errno == errno.EEXIST:
                raise FileExistsError(f"Destination '{dest}' already exists (concurrent creation)") from exc
            if exc.errno not in (errno.EXDEV, errno.EPERM, errno.ENOTSUP, getattr(errno, "EOPNOTSUPP", errno.EXDEV)):
                raise

    # Directory move or cross-device file move: copy exclusively, verify BOTH, then remove src
    atomic_copy_exclusive(src, dest, expected_src_digest)
    if compute_path_digest(src) != expected_src_digest:
        # Source changed during cross-device copy: remove new dest and abort without touching src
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


def atomic_replace_with_stage(
    src: Path,
    dest: Path,
    expected_src_digest: str,
    expected_dest_digest: str,
    is_move: bool,
) -> None:
    """
    Replace an already-backed-up destination safely using a random uuid4 staging file/dir
    so dest is never deleted before the new content is completely written and verified.
    """
    stage = dest.with_name(f".siftflow_stage_{uuid.uuid4().hex}_{dest.name}")
    try:
        atomic_copy_exclusive(src, stage, expected_src_digest)

        # Re-verify dest & src immediately before replacement
        if dest.exists() and compute_path_digest(dest) != expected_dest_digest:
            raise RuntimeError("TOCTOU: destination modified externally before atomic replace")
        if compute_path_digest(src) != expected_src_digest:
            raise RuntimeError("TOCTOU: source modified externally before atomic replace")

        if src.is_file() and (not dest.exists() or dest.is_file()):
            os.replace(str(stage), str(dest))
        else:
            # Directory replacement: remove verified dest only after stage is verified ready
            if dest.exists():
                validate_safe_deletion_target(dest)
                if dest.is_dir():
                    shutil.rmtree(str(dest))
                else:
                    dest.unlink()
            os.replace(str(stage), str(dest))

        if is_move:
            validate_safe_deletion_target(src)
            if src.is_dir():
                shutil.rmtree(str(src))
            else:
                src.unlink()
    finally:
        if stage.exists() and not is_symlink_or_junction(stage):
            try:
                if stage.is_dir():
                    shutil.rmtree(str(stage))
                else:
                    stage.unlink()
            except OSError:
                pass
