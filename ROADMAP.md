# SiftFlow Roadmap

## v1.3.0-beta.1 (Current Beta)
- Transactional WAL state machine, unambiguous directory manifest, atomic ZIP staging
- Safe DOM UI (XSS-hardened), unified symlink/junction/system-path guards
- Cross-platform execution lock, Watchdog dynamic sync, file stability checks
- 25 automated unit/integration/multiprocess tests

## v1.3.0-beta.1 (Stable Target — Pending External Verification)
- Full 6-matrix GitHub Actions CI pass on `feat/v1.3.0-beta.1-p0-hardening`
- Build & live smoke-test of Windows `.exe`, Linux `.AppImage`, `pywebview`/`pystray` GUI, and OS autostart
