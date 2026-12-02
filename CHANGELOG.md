# Changelog

All notable changes to SiftFlow will be documented in this file.

## [1.1.0] - 2026-12-02
### Added
- **Safe Undo & Overwrite Backups:** Displaced files on `OVERWRITE` are backed up under `~/.siftflow/backups/<batch_id>/` and restored automatically during `undo_batch` in reverse order, refusing to clobber newly created source files.
- **Write-Ahead Execution Journal & Crash Recovery:** `recover_interrupted_batches()` (`siftflow recover` & `/api/recovery`) detects `in_progress` batches after unexpected shutdowns and safely rolls them back.
- **Watchdog Event-Driven Backend:** `FolderWatcher` uses `watchdog.observers.Observer` with cooldown debouncing and automatic polling fallback.
- **Protected Local API:** Cryptographic `X-SiftFlow-Token` / Bearer auth (`~/.siftflow/api.token`) + Host header validation against DNS rebinding.
- **Desktop App, System Tray & Autostart:** `siftflow-gui` (`desktop.py`) without a console window, `pystray` tray icon (`tray.py`), and Linux/Windows login autostart (`autostart.py`).
- **Bilingual ES / EN:** Live language switcher in Web UI and `--lang es|en` in CLI.
- **Executable Packaging & Release CI:** PyInstaller spec (`packaging/siftflow.spec`), Linux AppImage script (`packaging/build_appimage.sh`), and `.github/workflows/release.yml` for GitHub Releases.

### Fixed
- **Windows `WinError 32` in CI:** Wrapped all SQLite connections in a strict `try/finally: conn.close()` context manager with `PRAGMA journal_mode=DELETE`.
- **Dry-Run Collision Parity:** Virtual filesystem tracking during `dry_run=True` now predicts exact `(1)`, `(2)` collision counters and chained actions identically to real execution.
- **Anti-Loop Protection:** Skips identical source/destination paths and excludes rule target subtrees during recursive scans.

## [1.0.0] - 2026-12-02
- Initial release with core rule engine, FastAPI Web UI, Rich CLI, and 5 presets.
