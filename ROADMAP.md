# SiftFlow Roadmap

## v1.0.0 (Current)
- Cross-platform core engine (Linux & Windows)
- Visual Web UI + Rich CLI
- Dry-Run simulator & Batch Undo/Rollback
- 5 built-in presets & JSON import/export

## v1.1.0 (Next)
- Native system tray icon & background service installers (`systemd` unit for Linux, Task Scheduler helper for Windows)
- EXIF photo metadata conditions (`{camera}`, `{exif_year}`, `{exif_month}`)
- Optional local PDF text extraction (via `pypdf`) for invoice/receipt rules

## v1.2.0 (Planned)
- Multi-condition visual rule builder (unlimited AND/OR nested groups)
- Custom shell command action with strict sandboxing & confirmation
- Packaging as standalone executables (PyInstaller / AppImage / MSI)
