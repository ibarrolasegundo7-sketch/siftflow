from __future__ import annotations

import hashlib
import os
from pathlib import Path

from .models import HashVersion
from .path_validator import is_symlink_or_junction


def sha256_single_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_path_digest(path: Path) -> str | None:
    """
    v2:manifest — Unambiguous, length-prefixed integrity manifest SHA-256 for
    files, symlinks (without following), and directory trees (including empty dirs).
    """
    try:
        if is_symlink_or_junction(path):
            link_target = os.readlink(path).encode("utf-8", errors="surrogateescape")
            h = hashlib.sha256()
            h.update(f"L|0:|0|{len(link_target)}:".encode("utf-8") + link_target + b"\n")
            return h.hexdigest()

        if not path.exists():
            return None

        if path.is_file():
            st = path.stat()
            file_hash = sha256_single_file(path).encode("ascii")
            h = hashlib.sha256()
            h.update(f"F|0:|{st.st_size}|{len(file_hash)}:".encode("utf-8") + file_hash + b"\n")
            return h.hexdigest()

        if path.is_dir():
            h = hashlib.sha256()
            entries = sorted(path.rglob("*"), key=lambda p: p.relative_to(path).as_posix())
            for entry in entries:
                rel_b = entry.relative_to(path).as_posix().encode("utf-8")
                if is_symlink_or_junction(entry):
                    lt = os.readlink(entry).encode("utf-8", errors="surrogateescape")
                    h.update(
                        f"L|{len(rel_b)}:".encode("utf-8")
                        + rel_b
                        + f"|0|{len(lt)}:".encode("utf-8")
                        + lt
                        + b"\n"
                    )
                elif entry.is_dir():
                    h.update(f"D|{len(rel_b)}:".encode("utf-8") + rel_b + b"|0|0:\n")
                elif entry.is_file():
                    st = entry.stat()
                    fh = sha256_single_file(entry).encode("ascii")
                    h.update(
                        f"F|{len(rel_b)}:".encode("utf-8")
                        + rel_b
                        + f"|{st.st_size}|{len(fh)}:".encode("utf-8")
                        + fh
                        + b"\n"
                    )
                else:
                    return None
            return h.hexdigest()
    except OSError:
        return None
    return None


def verify_path_identity(
    path: Path,
    expected_digest: str | None,
    hash_version: HashVersion = "v2:manifest",
    allow_legacy_raw_file: bool = True,
) -> tuple[bool, str]:
    """
    Conservative identity verification:
    - 'none' or missing expected_digest -> NEVER verified (False).
    - 'v1:legacy_dir' -> Ambiguous historical directory hash -> NEVER authorized for destructive ops (False).
    - 'v1:raw_file' -> Verified ONLY if path is a regular file matching raw SHA-256.
    - 'v2:manifest' -> Verified against deterministic v2 manifest (with optional legacy raw-file fallback for v1.1 records).
    """
    if not expected_digest or hash_version == "none":
        return False, "Missing cryptographic identity hash (unverifiable)"
    if hash_version == "v1:legacy_dir":
        return False, "Ambiguous historical v1.1 directory hash cannot authorize destructive operation"
    if is_symlink_or_junction(path):
        if hash_version == "v2:manifest" and compute_path_digest(path) == expected_digest:
            return True, "OK"
        return False, "Refusing symlink/junction identity"
    if not path.exists():
        return False, f"Path '{path}' does not exist"

    if hash_version == "v2:manifest":
        if compute_path_digest(path) == expected_digest:
            return True, "OK"
        if allow_legacy_raw_file and path.is_file():
            try:
                if sha256_single_file(path) == expected_digest:
                    return True, "OK (legacy raw-file match)"
            except OSError:
                pass
        return False, f"SHA-256 manifest mismatch for '{path}'"

    if hash_version == "v1:raw_file":
        if not path.is_file():
            return False, "v1:raw_file hash requires a regular file"
        try:
            if sha256_single_file(path) == expected_digest:
                return True, "OK (v1:raw_file)"
        except OSError:
            pass
        return False, f"Legacy v1:raw_file SHA-256 mismatch for '{path}'"

    return False, f"Unsupported hash_version '{hash_version}'"
