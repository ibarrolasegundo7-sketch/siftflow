# SiftFlow

**Local-first, cross-platform visual file & folder automation engine for Linux & Windows.**

SiftFlow is a free, open-source alternative to paid macOS-only utilities like Hazel ($42) and clunky CLI-only scripts. It watches your folders, matches files by extension, name, regex, size, age, or content, simulates every change with **Dry-Run**, and lets you **Undo** any executed batch with one click.

- **100% Local & Private**: No cloud, no accounts, no telemetry, no subscriptions.
- **Visual Web UI + Rich CLI**: Manage rules visually in your browser (`siftflow ui`) or automate from the terminal (`siftflow run`, `siftflow watch`).
- **Safe by Design**: Dry-Run preview, collision policies (`rename_counter`, `skip`, `overwrite`), reversible trash, and SQLite rollback history.
- **Cross-Platform**: Pure Python + `pathlib` for Linux and Windows.

## Quick Start

```bash
pip install -r requirements.txt
pip install -e .

# Launch the visual Web UI
siftflow ui
```

Open `http://127.0.0.1:8765` in your browser, add a watched folder (e.g. `~/Downloads`), install a preset or create a rule, and click **Simular (Dry-Run)** before executing.

## CLI Usage

```bash
# List built-in presets
siftflow presets

# Simulate all active rules without touching files
siftflow run --dry-run

# Execute rules once
siftflow run

# Watch folders continuously in the background
siftflow watch --interval 2.0

# Undo a specific batch
siftflow undo bat_a1b2c3d4e5

# Export / Import rules
siftflow export my-rules.json
siftflow import my-rules.json
```

## Comparison with Hazel 6

| Feature | SiftFlow (MIT) | Hazel 6 ($42) |
| :--- | :--- | :--- |
| **Price** | **$0 Forever (Open Source)** | $42 single / $65 family |
| **Platforms** | **Linux, Windows, macOS** | macOS only |
| **Visual Rule Builder** | Web UI (Zero-build SPA) | Native macOS UI |
| **CLI & Headless Mode** | Built-in (`siftflow watch`) | None |
| **Dry-Run Simulator** | Full batch preview table | Basic rule preview |
| **One-Click Batch Undo** | SQLite transaction rollback | Manual macOS Trash |
| **Portable JSON Config** | Built-in Export / Import | Proprietary binary rules |

## Running Tests

```bash
python -m unittest discover -s tests -v
```

## License

Released under the [MIT License](LICENSE). Chosen for maximum freedom, zero copyleft friction, and full compatibility with FastAPI (MIT), Pydantic (MIT), Rich (MIT), and Uvicorn (BSD-3-Clause).
