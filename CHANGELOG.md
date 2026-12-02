# Changelog

All notable changes to SiftFlow will be documented in this file.

## [1.0.0] - 2026-12-02
### Added
- **Core Rule Engine**: Match conditions (`extension`, `name_contains`, `name_regex`, `size_gt_kb`, `size_lt_kb`, `age_days_gt`, `content_contains`, `item_type`) with `ALL` (AND) and `ANY` (OR) modes.
- **Safe Actions**: `move`, `copy`, `rename`, `archive_zip`, and reversible `trash` with template variables (`{year}`, `{month}`, `{day}`, `{stem}`, `{ext}`, `{name}`, `{parent}`).
- **Collision Policies**: `rename_counter`, `skip`, and `overwrite`.
- **Dry-Run Simulator & Rollback**: Preview every planned operation and revert any executed batch via SQLite history.
- **Cross-Platform Folder Watcher**: Debounced polling daemon compatible with Linux and Windows.
- **Web UI & CLI**: Local FastAPI dashboard (`siftflow ui`) and Rich CLI (`siftflow run`, `watch`, `undo`, `presets`, `export`, `import`).
- **Built-in Presets**: 5 ready-to-use organization workflows.
