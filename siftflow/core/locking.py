from __future__ import annotations

import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

_PROCESS_LOCK = threading.RLock()


@contextmanager
def execution_lock(lock_path: Path, timeout_seconds: float = 15.0) -> Iterator[None]:
    """
    Mutual exclusion across threads (Watchdog/API) and processes (CLI/GUI)
    using an in-process RLock + cross-platform OS file lock.
    """
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    acquired_thread = _PROCESS_LOCK.acquire(timeout=timeout_seconds)
    if not acquired_thread:
        raise TimeoutError("Could not acquire in-process execution lock")

    fh = None
    try:
        fh = open(lock_path, "a+", encoding="utf-8")
        deadline = time.monotonic() + timeout_seconds
        while True:
            try:
                if os.name == "nt":
                    import msvcrt  # type: ignore

                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl  # type: ignore

                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Timed out waiting for file lock: {lock_path}")
                time.sleep(0.05)
        yield
    finally:
        if fh is not None:
            try:
                if os.name == "nt":
                    import msvcrt  # type: ignore

                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl  # type: ignore

                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                fh.close()
            except OSError:
                pass
        _PROCESS_LOCK.release()
