# Changelog

All notable changes to SiftFlow will be documented in this file.

## [1.2.0] - 2026-12-02
### Fixed & Hardened
- **Pending Operation Backup Recovery:** When a crash occurs after deleting the destination and before moving the source, `undo_batch` / `recover_interrupted_batches` now restores `backup_path` back to `dest` instead of deleting the backup.
- **Directory Tree Integrity:** `_compute_path_digest()` computes deterministic SHA-256 digests over entire directory trees (and directory backups), validated during `undo_batch`.
- **Zero Accidental Backup Deletion:** Backups are never unlinked on error; `_restore_backup_safely()` preserves `backup_path` if destination restoration fails.
- **Dynamic Watchdog Folder Sync & Self-Event Filtering:** `FolderWatcher.sync_watches()` dynamically adds/updates/removes Watchdog observers on folder changes, and `is_self_event()` filters SiftFlow's own file mutations.
- **Windows `WinError 2` & `WinError 32` Fixes:** `autostart.py` uses `winreg.CreateKeyEx` and safe `FileNotFoundError` handling; `storage.py` closes every SQLite connection cleanly.
- **True Write-Ahead Journal (WAL), Mutual Exclusion & Security:** WAL entries persisted before mutation, cross-platform `execution_lock`, symlink/path-traversal guards, strict `/api/import` validation, and `X-SiftFlow-Token` API protection.
- **Release Checksums:** `.github/workflows/release.yml` generates `SHA256SUMS.txt` alongside `siftflow-windows-x64.exe` and `SiftFlow-x86_64.AppImage`.

## [1.1.0] - 2026-12-02
- Desktop app (`siftflow-gui`), system tray (`pystray`), autostart, ES/EN i18n, and Dry-Run collision parity.

## [1.0.0] - 2026-12-02
- Initial release.
