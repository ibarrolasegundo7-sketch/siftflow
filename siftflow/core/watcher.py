from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .executor import run_rules
from .models import ExecutionBatch
from .path_validator import is_symlink_or_junction
from .storage import Storage

try:
    from watchdog.events import FileSystemEventHandler
    from watchdog.observers import Observer

    HAS_WATCHDOG = True
except ImportError:
    HAS_WATCHDOG = False


class FolderWatcher:
    """
    Resilient cross-platform folder watcher with dynamic Watchdog folder syncing,
    trailing-edge debounce, isolated error reporting, and ordered shutdown.
    """

    def __init__(
        self,
        storage: Storage,
        interval_seconds: float = 1.5,
        debounce_seconds: float = 0.5,
        stability_seconds: float = 0.25,
        allow_destructive: bool = False,
        on_batch: Callable[[ExecutionBatch], None] | None = None,
    ) -> None:
        self.storage = storage
        self.interval_seconds = interval_seconds
        self.debounce_seconds = debounce_seconds
        self.stability_seconds = stability_seconds
        self.allow_destructive = allow_destructive
        self.on_batch = on_batch
        self._stop_event = threading.Event()
        self._paused = threading.Event()
        self._snapshots: dict[str, dict[str, float]] = {}
        self._timers: dict[str, threading.Timer] = {}
        self._running_folders: set[str] = set()
        self._pending_rerun: set[str] = set()
        self._self_paths: dict[str, float] = {}
        self._active_watches: dict[str, tuple[str, bool, Any]] = {}
        self._active_workers: set[threading.Thread] = set()
        self.recent_errors: list[dict[str, str]] = []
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

    def _record_error(self, folder_id: str, exc: Exception) -> None:
        with self._lock:
            self.recent_errors.append(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "folder_id": folder_id,
                    "error": str(exc),
                }
            )
            if len(self.recent_errors) > 100:
                self.recent_errors = self.recent_errors[-100:]

    def _record_self_paths(self, batch: ExecutionBatch) -> None:
        expiry = time.monotonic() + 0.4
        with self._lock:
            for op in batch.operations:
                if op.status == "executed":
                    if op.source_path:
                        self._self_paths[str(Path(op.source_path).resolve())] = expiry
                    if op.destination_path:
                        self._self_paths[str(Path(op.destination_path).resolve())] = expiry

    def is_self_event(self, raw_path: str) -> bool:
        now = time.monotonic()
        res = str(Path(raw_path).resolve())
        with self._lock:
            expired = [k for k, exp in self._self_paths.items() if exp < now]
            for k in expired:
                self._self_paths.pop(k, None)
            return res in self._self_paths

    def schedule_folder_event(self, folder_id: str, event_path: str | None = None) -> None:
        if self._paused.is_set() or self._stop_event.is_set():
            return
        if event_path and self.is_self_event(event_path):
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
        cur_thread = threading.current_thread()
        with self._lock:
            self._timers.pop(folder_id, None)
            if self._paused.is_set() or self._stop_event.is_set():
                return
            self._running_folders.add(folder_id)
            self._active_workers.add(cur_thread)

        try:
            batch = run_rules(
                self.storage,
                folder_id=folder_id,
                dry_run=False,
                stability_seconds=self.stability_seconds,
                allow_destructive=self.allow_destructive,
            )
            self._record_self_paths(batch)
            if batch.operations and self.on_batch:
                self.on_batch(batch)
        except Exception as exc:
            self._record_error(folder_id, exc)
        finally:
            rerun = False
            with self._lock:
                self._running_folders.discard(folder_id)
                self._active_workers.discard(cur_thread)
                if folder_id in self._pending_rerun:
                    self._pending_rerun.discard(folder_id)
                    rerun = True
            if rerun and not self._stop_event.is_set():
                self.schedule_folder_event(folder_id)

    def sync_watches(self, observer: Any, handler_factory: Callable[[str], Any]) -> None:
        desired: dict[str, tuple[str, bool]] = {}
        for folder in self.storage.list_folders():
            if not folder.enabled:
                continue
            try:
                fpath = Path(folder.path).expanduser().resolve()
                if fpath.exists() and fpath.is_dir() and not is_symlink_or_junction(fpath):
                    desired[folder.id] = (str(fpath), folder.recursive)
            except OSError as exc:
                self._record_error(folder.id, exc)

        for fid in list(self._active_watches.keys()):
            old_path, old_rec, watch_handle = self._active_watches[fid]
            if fid not in desired or desired[fid] != (old_path, old_rec):
                try:
                    observer.unschedule(watch_handle)
                except Exception:
                    pass
                self._active_watches.pop(fid, None)

        for fid, (fpath_str, rec) in desired.items():
            if fid not in self._active_watches:
                try:
                    watch_handle = observer.schedule(handler_factory(fid), fpath_str, recursive=rec)
                    self._active_watches[fid] = (fpath_str, rec, watch_handle)
                except Exception as exc:
                    self._record_error(fid, exc)

    def _scan_snapshot(self, folder_path: Path, recursive: bool) -> dict[str, float]:
        snap: dict[str, float] = {}
        try:
            if not folder_path.exists() or not folder_path.is_dir() or is_symlink_or_junction(folder_path):
                return snap
            items = folder_path.rglob("*") if recursive else folder_path.iterdir()
            for item in items:
                try:
                    if item.name.startswith(".") or is_symlink_or_junction(item):
                        continue
                    snap[str(item)] = item.stat().st_mtime
                except OSError:
                    continue
        except OSError:
            return snap
        return snap

    def poll_once(self) -> list[ExecutionBatch]:
        if self._paused.is_set() or self._stop_event.is_set():
            return []
        batches: list[ExecutionBatch] = []
        for folder in self.storage.list_folders():
            if not folder.enabled or self._stop_event.is_set():
                continue
            try:
                fpath = Path(folder.path).expanduser()
                current = self._scan_snapshot(fpath, folder.recursive)
                prev = self._snapshots.get(folder.id)
                if prev is None or current != prev:
                    batch = run_rules(
                        self.storage,
                        folder_id=folder.id,
                        dry_run=False,
                        stability_seconds=self.stability_seconds,
                        allow_destructive=self.allow_destructive,
                    )
                    self._record_self_paths(batch)
                    self._snapshots[folder.id] = self._scan_snapshot(fpath, folder.recursive)
                    if batch.operations:
                        batches.append(batch)
                        if self.on_batch:
                            self.on_batch(batch)
            except Exception as exc:
                self._record_error(folder.id, exc)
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
                    watcher_ref.schedule_folder_event(self.folder_id, event_path=event.src_path)

            self.sync_watches(observer, lambda fid: _Handler(fid))
            observer.start()
            try:
                while not self._stop_event.is_set():
                    self._stop_event.wait(self.interval_seconds)
                    if not self._stop_event.is_set():
                        self.sync_watches(observer, lambda fid: _Handler(fid))
            finally:
                observer.stop()
                observer.join(timeout=5)
        else:
            while not self._stop_event.is_set():
                self.poll_once()
                self._stop_event.wait(self.interval_seconds)

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_event.set()
        with self._lock:
            for t in self._timers.values():
                t.cancel()
            self._timers.clear()
            workers = list(self._active_workers)
        for w in workers:
            if w is not threading.current_thread():
                w.join(timeout=timeout)
