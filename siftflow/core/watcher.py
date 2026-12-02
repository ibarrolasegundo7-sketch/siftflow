from __future__ import annotations

import threading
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
    Cross-platform folder watcher with Watchdog trailing-edge debounce
    (zero lost events during cooldown) and automatic polling fallback.
    """

    def __init__(
        self,
        storage: Storage,
        interval_seconds: float = 1.5,
        debounce_seconds: float = 0.5,
        on_batch: Callable[[ExecutionBatch], None] | None = None,
    ) -> None:
        self.storage = storage
        self.interval_seconds = interval_seconds
        self.debounce_seconds = debounce_seconds
        self.on_batch = on_batch
        self._stop_event = threading.Event()
        self._paused = threading.Event()
        self._snapshots: dict[str, dict[str, float]] = {}
        self._timers: dict[str, threading.Timer] = {}
        self._running_folders: set[str] = set()
        self._pending_rerun: set[str] = set()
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

    def schedule_folder_event(self, folder_id: str) -> None:
        """Trailing-edge debounce: never drops events arriving while a run is active."""
        if self._paused.is_set() or self._stop_event.is_set():
            return
        with self._lock:
            if folder_id in self._running_folders:
                self._pending_rerun.add(folder_id)
                return
            existing = self._timers.pop(folder_id, None)
            if existing is not None:
                existing.cancel()
            timer = threading.Timer(self.debounce_seconds, self._run_debounced, args=(folder_id,))
            timer.daemon = True
            self._timers[folder_id] = timer
            timer.start()

    def _run_debounced(self, folder_id: str) -> None:
        with self._lock:
            self._timers.pop(folder_id, None)
            if self._paused.is_set() or self._stop_event.is_set():
                return
            self._running_folders.add(folder_id)

        try:
            batch = run_rules(self.storage, folder_id=folder_id, dry_run=False)
            if batch.operations and self.on_batch:
                self.on_batch(batch)
        finally:
            rerun = False
            with self._lock:
                self._running_folders.discard(folder_id)
                if folder_id in self._pending_rerun:
                    self._pending_rerun.discard(folder_id)
                    rerun = True
            if rerun and not self._stop_event.is_set():
                self.schedule_folder_event(folder_id)

    def _scan_snapshot(self, folder_path: Path, recursive: bool) -> dict[str, float]:
        snap: dict[str, float] = {}
        if not folder_path.exists() or not folder_path.is_dir():
            return snap
        items = folder_path.rglob("*") if recursive else folder_path.iterdir()
        for item in items:
            if item.name.startswith(".") or item.is_symlink():
                continue
            try:
                snap[str(item)] = item.stat().st_mtime
            except OSError:
                continue
        return snap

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
                    watcher_ref.schedule_folder_event(self.folder_id)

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
        with self._lock:
            for t in self._timers.values():
                t.cancel()
            self._timers.clear()
