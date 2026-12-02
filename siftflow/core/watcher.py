from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable

from .executor import run_rules
from .models import ExecutionBatch
from .storage import Storage


class FolderWatcher:
    """Cross-platform polling watcher with debounce for Linux & Windows."""

    def __init__(
        self,
        storage: Storage,
        interval_seconds: float = 2.0,
        on_batch: Callable[[ExecutionBatch], None] | None = None,
    ) -> None:
        self.storage = storage
        self.interval_seconds = interval_seconds
        self.on_batch = on_batch
        self._stop_event = threading.Event()
        self._snapshots: dict[str, dict[str, float]] = {}

    def _scan_snapshot(self, folder_path: Path, recursive: bool) -> dict[str, float]:
        snap: dict[str, float] = {}
        if not folder_path.exists() or not folder_path.is_dir():
            return snap
        items = folder_path.rglob("*") if recursive else folder_path.iterdir()
        for item in items:
            if item.name.startswith("."):
                continue
            try:
                snap[str(item)] = item.stat().st_mtime
            except OSError:
                continue
        return snap

    def poll_once(self) -> list[ExecutionBatch]:
        batches: list[ExecutionBatch] = []
        for folder in self.storage.list_folders():
            if not folder.enabled:
                continue
            fpath = Path(folder.path).expanduser()
            current = self._scan_snapshot(fpath, folder.recursive)
            prev = self._snapshots.get(folder.id)
            if prev is None or current != prev:
                batch = run_rules(self.storage, folder_id=folder.id, dry_run=False)
                self._snapshots[folder.id] = self._scan_snapshot(fpath, folder.recursive)
                if batch.operations:
                    batches.append(batch)
                    if self.on_batch:
                        self.on_batch(batch)
        return batches

    def start_blocking(self) -> None:
        while not self._stop_event.is_set():
            self.poll_once()
            self._stop_event.wait(self.interval_seconds)

    def stop(self) -> None:
        self._stop_event.set()
