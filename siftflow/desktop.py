from __future__ import annotations

import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser

import uvicorn

from .core.executor import recover_interrupted_batches
from .core.storage import Storage
from .core.watcher import FolderWatcher
from .tray import HAS_TRAY, run_tray
from .web.app import create_app


def _find_free_port(preferred: int = 8765) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", preferred)) != 0:
            return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _open_app_window(url: str) -> None:
    try:
        import webview  # type: ignore

        webview.create_window("SiftFlow", url, width=1280, height=820, min_size=(960, 640))
        webview.start()
        return
    except ImportError:
        pass

    for browser in ("chromium", "google-chrome", "microsoft-edge", "msedge", "chrome"):
        exe = shutil.which(browser)
        if exe:
            try:
                subprocess.Popen([exe, f"--app={url}", "--window-size=1280,820"])
                return
            except OSError:
                continue
    webbrowser.open(url)


def main() -> None:
    storage = Storage()
    recover_interrupted_batches(storage, auto_rollback=True)

    port = _find_free_port(8765)
    url = f"http://127.0.0.1:{port}/"
    app = create_app()

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    srv_thread = threading.Thread(target=server.run, daemon=True)
    srv_thread.start()

    watcher = FolderWatcher(storage, interval_seconds=2.0)
    watch_thread = threading.Thread(target=watcher.start_blocking, daemon=True)
    watch_thread.start()

    time.sleep(0.5)
    _open_app_window(url)

    def _toggle_pause() -> bool:
        if watcher.is_paused:
            watcher.resume()
        else:
            watcher.pause()
        return watcher.is_paused

    def _quit() -> None:
        watcher.stop()
        server.should_exit = True

    if HAS_TRAY:
        run_tray(url, on_toggle_pause=_toggle_pause, on_quit=_quit)
    else:
        try:
            while srv_thread.is_alive():
                time.sleep(1.0)
        except KeyboardInterrupt:
            _quit()


if __name__ == "__main__":
    main()
