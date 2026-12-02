# Contributing to SiftFlow

Thank you for helping make local-first file automation free and open source for everyone!

## Development Setup
```bash
git clone https://github.com/siftflow/siftflow.git
cd siftflow
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -e .
pip install httpx
```

## Running Tests
```bash
python -m unittest discover -s tests -v
```

## Pull Request Guidelines
1. Keep changes modular inside `siftflow/core/`, `siftflow/web/`, or `tests/`.
2. Every new condition or action type must include unit tests covering both **Dry-Run** and **Undo/Rollback**.
3. Maintain zero mandatory external/cloud dependencies.
4. Ensure compatibility with both Linux (`POSIX`) and Windows (`nt`) path semantics using `pathlib.Path`.
