# SiftFlow Release Checklist (`v1.3.0-beta.1` — Beta)

- [x] All P0 integrity & data-loss findings fixed and regression-tested
- [x] Transactional WAL (`batch_operations`) + versioned SQLite migrations (`schema_migrations`)
- [x] Atomic no-clobber (`os.link` / `O_CREAT|O_EXCL` / `copytree(dirs_exist_ok=False)`) & staged `OVERWRITE`
- [x] Real `SIGKILL` crash recovery & multiprocess concurrency tests passing
- [x] Pinned production (`requirements.txt`) and separated dev (`requirements-dev.txt`) dependencies
- [ ] Run 6-matrix GitHub Actions CI (`ubuntu-latest` & `windows-latest` × Python `3.10`, `3.11`, `3.12`)
- [ ] Run `pip-audit` in online environment
- [ ] Build & smoke-test `siftflow-windows-x64.exe` and `SiftFlow-x86_64.AppImage` via `.github/workflows/release.yml` (draft)
