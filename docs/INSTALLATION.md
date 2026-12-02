# Installation & Distribution Guide

## Requirements
- Python **3.10+**
- Operating System: **Linux** or **Windows 10/11** (also works on macOS)

## Install from Source
```bash
pip install -r requirements.txt
pip install -e .
```

## Verify Installation
```bash
siftflow --version
siftflow presets
```

## Launch Web UI
```bash
siftflow ui --port 8765
```
Open `http://127.0.0.1:8765` in your browser.

## Building Distribution Packages
```bash
pip install build
python -m build
```
This generates `.whl` and `.tar.gz` artifacts in `dist/` ready for PyPI or GitHub Releases.
