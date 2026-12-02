from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from .atomic_fs import atomic_copy_exclusive, atomic_move_no_clobber, preserve_metadata
from .integrity import compute_path_digest, verify_path_identity
from .models import PlannedOperation
from .storage import Storage


def create_exclusive_backup(
    dest: Path,
    backups_dir: Path,
    batch_id: str,
    op_index: int,
) -> tuple[str, str, str]:
    """
    Create an exclusive uuid4-named backup of dest using restrictive creation (0o600)
    and full metadata preservation, verifying its digest matches dest.
    """
    orig_dest_sha = compute_path_digest(dest)
    if orig_dest_sha is None:
        raise RuntimeError(f"Cannot compute integrity digest for '{dest}' before backup")

    b_dir = backups_dir / batch_id
    b_dir.mkdir(parents=True, exist_ok=True)
    b_file = b_dir / f"{op_index}_{uuid.uuid4().hex[:8]}_{dest.name}"

    atomic_copy_exclusive(dest, b_file, orig_dest_sha)
    preserve_metadata(dest, b_file)

    b_sha = compute_path_digest(b_file)
    if b_sha is None or b_sha != orig_dest_sha:
        raise RuntimeError("Backup verification failed: hash mismatch with original destination")
    return str(b_file), b_sha, orig_dest_sha


def restore_backup_idempotent(op: PlannedOperation, dest: Path, force: bool = False) -> None:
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


def find_orphaned_backups(storage: Storage, backups_dir: Path) -> list[str]:
    """Identify orphaned backup files without deleting them automatically."""
    if not backups_dir.exists() or not backups_dir.is_dir():
        return []
    referenced: set[Path] = set()
    for b in storage.list_batches(limit=10000):
        for op in b.operations:
            if op.backup_path:
                referenced.add(Path(op.backup_path).resolve())
    orphans: list[str] = []
    for item in backups_dir.rglob("*"):
        if item.is_file() and item.resolve() not in referenced:
            orphans.append(str(item))
    return orphans
