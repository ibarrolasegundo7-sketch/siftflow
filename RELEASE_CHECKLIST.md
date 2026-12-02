# SiftFlow Release Checklist (v1.3.0-beta.4)

- **Classification:** Beta (`1.3.0-beta.4` / `1.3.0b4`) — **Do NOT mark stable or publish without authorization**
- [x] `68 / 68` local unit & adversarial tests passing (`unittest`)
- [x] Production-only coverage measured (`58.1%` overall; `atomic_fs.py` `79.3%`, `recovery.py` `73.7%`)
- [x] Pre-resolve symlink/junction validation in `planner.py` & `path_validator.py`
- [x] Directory symlink rejection & identity-checked partial/temp cleanup in `atomic_fs.py`
- [x] `Undo(force=True)` sole-surviving-copy protection & legacy migration non-fabrication
- [x] Full execution-plan digest binding (`folders`, `paths`, `priority`, `stop_on_match`, `conditions`, `actions`)
- [ ] **GitHub Actions CI (6 OS/Python matrices + Ruff + Bandit + `pip-audit`)** — Run on PR in GitHub
- [ ] **Build & Smoke Test Windows `.exe` and Linux `.AppImage` (`/api/health`, UI assets, temp automation) + `SHA256SUMS.txt`** — Run via `release.yml` in GitHub Actions
- [ ] **Draft Beta Release (no auto-publish)** — Pending user authorization after binary verification
