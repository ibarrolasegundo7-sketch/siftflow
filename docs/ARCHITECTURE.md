# SiftFlow Technical Architecture

SiftFlow is structured into three decoupled layers:

1. **`siftflow.core` (Pure Engine & Persistence)**
   - `models.py`: Typed Pydantic schemas for `WatchFolder`, `Rule`, `Condition`, `Action`, `PlannedOperation`, and `ExecutionBatch`.
   - `matcher.py`: Stateless evaluation of file metadata, regex patterns, age, size, and bounded UTF-8 content.
   - `executor.py`: Template expansion, collision resolution, atomic file operations, and reverse-order batch undo.
   - `storage.py`: SQLite database (`~/.siftflow/siftflow.db`) storing folders, rules, and execution audit logs.
   - `watcher.py`: Cross-platform polling loop with mtime snapshots.

2. **`siftflow.web` (Local REST API & UI)**
   - FastAPI application exposing `/api/*` endpoints and serving a zero-build static SPA (`index.html`, `styles.css`, `app.js`).

3. **`siftflow.cli` (Command-Line Interface)**
   - Argparse + Rich terminal interface sharing the exact same `core` engine as the Web UI.

## License Compatibility
- **SiftFlow**: MIT License
- **FastAPI**: MIT License
- **Pydantic**: MIT License
- **Rich**: MIT License
- **Uvicorn**: BSD-3-Clause License

All dependencies use permissive OSI-approved licenses fully compatible with MIT distribution.
