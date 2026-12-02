# Changelog

All notable changes to SiftFlow will be documented in this file.

## [1.2.0] - 2026-12-02
### Fixed
- **Windows `WinError 2` in `autostart.py`:** Uses `winreg.CreateKeyEx` when enabling and safely catches `FileNotFoundError` on `OpenKey`/`DeleteValue` when disabling on fresh Windows installations.
- **True Write-Ahead Journal (WAL):** Operations are now persisted with `status="pending"` and pre-overwrite backups **before** mutating any file on disk.
- **SHA-256 Validation in Undo:** `undo_batch` verifies `source_sha256`, `dest_sha256`, and `backup_sha256` before moving, deleting, or restoring any file, refusing to clobber externally modified files.
- **Partial Recovery States:** Failed undo passes mark `state="partially_reverted"` with `reverted=False` so safe retries can complete without losing track of remaining items.
- **Watchdog Event Debouncing:** Replaced dropping cooldown with trailing-edge `threading.Timer` + `pending_rerun` queue so rapid file events are never lost.
- **Mutual Exclusion:** Added cross-platform `execution_lock` (thread `RLock` + `fcntl`/`msvcrt` file lock) across Watchdog, CLI, and API.
- **Security Hardening:** Ignored symlinks in scans/archives, blocked path traversal (`..`) in relative targets and renames, and validated `/api/import` payloads against unsafe system paths.
- **Release Checksums:** `.github/workflows/release.yml` now generates `SHA256SUMS.txt` alongside `siftflow-windows-x64.exe` and `SiftFlow-x86_64.AppImage`.

## [1.1.0] - 2026-12-02
- Closed SQLite connections (`WinError 32`), Dry-Run collision parity, API token auth, Desktop/Tray/Autostart, and ES/EN i18n.

## [1.0.0] - 2026-12-02
- Initial release.
