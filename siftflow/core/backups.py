from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from .atomic_fs import atomic_move_no_clobber
from .integrity import compute_path_digest, verify_path_identity
from .models import PlannedOperation


def create_exclusive_backup(
    dest: Path,
    backups_dir: Path,
    batch_id: str,
    op_index: int,
) -> tuple[str, str, str]:
    """
    Create an exclusive uuid4-named backup of dest and verify its digest matches dest.
    Returns (backup_path_str, backup_sha256, orig_dest_sha256).
    """
    orig_dest_sha = compute_path_digest(dest)
    if orig_dest_sha is None:
        raise RuntimeError(f"Cannot compute integrity digest for '{dest}' before backup")

    b_dir = backups_dir / batch_id
    b_dir.mkdir(parents=True, exist_ok=True)
    b_file = b_dir / f"{op_index}_{uuid.uuid4().hex[:8]}_{dest.name}"

    if dest.is_dir():
        shutil.copytree(str(dest), str(b_file), symlinks=False, dirs_exist_ok=False)
    else:
        shutil.copy2(str(dest), str(b_file))

    b_sha = compute_path_digest(b_file)
    if b_sha is None or b_sha != orig_dest_sha:
        raise RuntimeError("Backup verification failed: hash mismatch with original destination")
    return str(b_file), b_sha, orig_dest_sha


def restore_backup_idempotent(op: PlannedOperation, dest: Path, force: bool = False) -> None:
    """
    Idempotently restore an overwrite backup to dest:
    1. Check dest first: if dest already exists and matches backup_sha256, it was already restored.
    2. Verify backup exists and matches backup_sha256 before restoring.
    3. Verify post-condition after moving backup to dest.
    """
    if not (op.overwritten_existing and op.backup_path):
        return

    if dest.exists():
        if op.backup_sha256:
            ok, _ = verify_path_identity(dest, op.backup_sha256, hash_version="v2:manifest", allow_legacy_raw_file=True)
            if ok:
                return
        raise FileExistsError(
            f"Cannot restore backup to '{dest}': destination already exists with different content"
        )

    b_path = Path(op.backup_path)
    if not b_path.exists():
        raise FileNotFoundError(f"Backup missing at '{b_path}'")

    if not op.backup_sha256:
        raise ValueError(f"Backup '{b_path}' has no recorded SHA-256; refusing unverified restore")

    if not force:
        ok, msg = verify_path_identity(b_path, op.backup_sha256, hash_version="v2:manifest", allow_legacy_raw_file=True)
        if not ok:
            raise ValueError(f"Backup integrity check failed for '{b_path}': {msg}")

    b_digest = compute_path_digest(b_path)
    if b_digest is None:
        raise RuntimeError(f"Cannot hash backup '{b_path}' prior to restoration")

    atomic_move_no_clobber(b_path, dest, b_digest)
    if not dest.exists():
        raise RuntimeError(f"Post-condition failed: restored backup missing at '{dest}'")
