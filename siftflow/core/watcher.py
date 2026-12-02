from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable

from .executor import run_rules
from .models import ExecutionBatch
from .storage import Storage

try:
    from watchdog.events import FileSystemEventHandler
    from watchdog.observers import Observer

    HAS_WATCHDOG = True
except ImportError:
    HAS_WATCHDOG = False


class FolderWatcher:
    """
    Cross-platform folder watcher with Watchdog event-driven backend
    and automatic polling fallback + cooldown anti-loop protection.
    """

    def __init__(
        self,
        storage: Storage,
        interval_seconds: float = 1.5,
        cooldown_seconds: float = 2.0,
        on_batch: Callable[[ExecutionBatch], None] | None = None,
    ) -> None:
        self.storage = storage
        self.interval_seconds = interval_seconds
        self.cooldown_seconds = cooldown_seconds
        self.on_batch = on_batch
        self._stop_event = threading.Event()
        self._paused = threading.Event()
        self._snapshots: dict[str, dict[str, float]] = {}
        self._last_run_at: dict[str, float] = {}
        self._lock = threading.Lock()

    @property
    def backend_name(self) -> str:
        return "watchdog" if HAS_WATCHDOG else "polling"

    def pause(self) -> None:
        self._paused.set()

    def resume(self) -> None:
        self._paused.clear()

    @property
    def is_paused(self) -> bool:
        return self._paused.is_set()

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

    def _execute_folder(self, folder_id: str) -> ExecutionBatch | None:
        if self._paused.is_set():
            return None
        now = time.monotonic()
        with self._lock:
            last = self._last_run_at.get(folder_id, 0.0)
            if (now - last) < self.cooldown_seconds:
                return None
            self._last_run_at[folder_id] = now

        batch = run_rules(self.storage, folder_id=folder_id, dry_run=False)
        if batch.operations and self.on_batch:
            self.on_batch(batch)
        return batch

    def poll_once(self) -> list[ExecutionBatch]:
        if self._paused.is_set():
            return []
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
        if HAS_WATCHDOG:
            observer = Observer()
            watcher_ref = self

            class _Handler(FileSystemEventHandler):
                def __init__(self, folder_id: str) -> None:
                    self.folder_id = folder_id

                def on_any_event(self, event) -> None:
                    if event.is_directory:
                        return
                    src = Path(event.src_path)
                    if src.name.startswith("."):
                        return
                    watcher_ref._execute_folder(self.folder_id)

            for folder in self.storage.list_folders():
                if not folder.enabled:
                    continue
                fpath = Path(folder.path).expanduser()
                if fpath.exists() and fpath.is_dir():
                    observer.schedule(_Handler(folder.id), str(fpath), recursive=folder.recursive)

            observer.start()
            try:
                while not self._stop_event.is_set():
                    self._stop_event.wait(self.interval_seconds)
            finally:
                observer.stop()
                observer.join(timeout=5)
        else:
            while not self._stop_event.is_set():
                self.poll_once()
                self._stop_event.wait(self.interval_seconds)

    def stop(self) -> None:
        self._stop_event.set()
