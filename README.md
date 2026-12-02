# SiftFlow (Beta — v1.3.0-beta.5)

[![CI](https://github.com/ibarrolasegundo7-sketch/siftflow/actions/workflows/ci.yml/badge.svg)](https://github.com/ibarrolasegundo7-sketch/siftflow/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-amber.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Platforms](https://img.shields.io/badge/platforms-Linux%20%7C%20Windows-10B981.svg)](#installation)

**Local-first, cross-platform visual file & folder automation engine for Linux & Windows.**

SiftFlow is a free, open-source alternative to paid macOS-only utilities like Hazel ($42) and legacy Windows tools like DropIt. It watches folders with Watchdog, simulates every change with **Dry-Run** collision parity, protects your data with **overwrite backups & crash recovery**, and lets you **Undo** any batch safely.

![SiftFlow Dashboard](docs/screenshots/siftflow-dashboard.png)

## Key Features (v1.3.0-beta.5)
- **File Integrity First:** Write-Ahead Execution Journal in SQLite, automatic backups before any `OVERWRITE`, collision-safe `Undo` in reverse order, and crash recovery (`siftflow recover`).
- **Accurate Dry-Run:** Virtual filesystem collision tracking predicts exact `(1)`, `(2)` renames and skips before touching disk.
- **Anti-Loop Protection:** Skips identical source/destination paths and excludes rule target subtrees during recursive scans.
- **Protected Local API:** Per-session cryptographic `X-SiftFlow-Token` + Host header validation against DNS rebinding.
- **Desktop App + System Tray + Autostart:** Run `siftflow-gui` without a terminal, control from the tray icon, and toggle OS autostart.
- **Bilingual (ES / EN):** Instant language switcher in the Web UI and `--lang es|en` in the CLI.
- **Event-Driven Watchdog:** Uses `watchdog` with cooldown debouncing (with automatic polling fallback).

## Download & Installation

### Pre-built Executables (GitHub Releases)
> **Status:** Beta (`v1.3.0-beta.5`). Automated executable builds (`siftflow-windows-x64.exe`, `SiftFlow-x86_64.AppImage`, `SHA256SUMS.txt`) are configured in `.github/workflows/release.yml` and generated when a release tag is published on GitHub.
- **Windows:** `siftflow-windows-x64.exe` (no terminal required)
- **Linux:** `SiftFlow-x86_64.AppImage` (`chmod +x SiftFlow-x86_64.AppImage && ./SiftFlow-x86_64.AppImage`)

### Install from Source (Python 3.10+)
```bash
git clone https://github.com/ibarrolasegundo7-sketch/siftflow.git
cd siftflow
pip install -r requirements.txt
pip install -e ".[desktop]"

# Launch Desktop App (no terminal window) or Web UI
siftflow-gui
# Or via CLI:
siftflow ui --port 8765
```

## CLI Quick Reference
```bash
siftflow presets                  # List built-in rule presets
siftflow run --dry-run            # Simulate rules without touching disk
siftflow run                      # Execute active rules
siftflow watch                    # Watch folders continuously (Watchdog)
siftflow undo <batch_id>          # Safely revert a batch (including overwrite backups)
siftflow recover                  # Recover interrupted batches after crash
siftflow autostart enable|disable # Toggle OS login autostart
```

![SiftFlow CLI](docs/screenshots/siftflow-cli.png)

## Comparison with Alternatives

| Feature | SiftFlow (MIT) | Hazel 6 ($42) | organize (MIT) | DropIt (Legacy) |
| :--- | :--- | :--- | :--- | :--- |
| **Price** | **$0 Forever** | $42 (+$20 upgrades) | $0 | $0 (abandoned) |
| **Platforms** | **Linux & Windows** | macOS only | Cross-platform | Windows only |
| **Interface** | **Desktop / Web UI + CLI** | Native macOS UI | CLI / YAML only | Legacy Win32 |
| **Dry-Run Collision Parity** | **Yes** | Basic preview | Yes | Limited |
| **Overwrite Backups & Undo** | **Yes (SQLite + Backups)** | Manual Trash | No | No |
| **Crash Recovery** | **Yes (Write-Ahead Journal)** | No | No | No |

## Running Tests
```bash
pip install -r requirements.txt httpx
python -m unittest discover -s tests -v
```

## License
Released under the [MIT License](LICENSE).
