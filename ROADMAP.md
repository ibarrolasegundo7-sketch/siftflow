# SiftFlow Roadmap

## v1.2.0 (Current — Hardened Release Candidate)
- True Write-Ahead Journal + SHA-256 Undo validation + Partial recovery retries
- Cross-platform `execution_lock` (Watchdog / CLI / API) & trailing-edge Watchdog debounce
- Symlink & path-traversal protection + strict `/api/import` validation
- Windows `WinError 2` & `WinError 32` CI fixes
- GitHub Actions Release workflow (`siftflow-windows-x64.exe`, `SiftFlow-x86_64.AppImage`, `SHA256SUMS.txt`)

## v1.3.0 (Planned)
- EXIF photo metadata conditions (`{camera}`, `{exif_year}`, `{exif_month}`)
- Local PDF text extraction (`pypdf`) for scanned invoice matching
- Signed Windows installer (MSI/InnoSetup) & Flatpak manifest
