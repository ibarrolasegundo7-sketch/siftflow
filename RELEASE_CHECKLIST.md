# SiftFlow Release Checklist (v1.3.0-beta.5)

- **Classification:** Beta (`1.3.0-beta.5` / `1.3.0b5`) — **Do NOT publish without explicit authorization**
- [x] `75 / 75` local unit & adversarial tests passing (`unittest`)
- [x] Bandit `B103` fixed (`autostart.py` `0o700`), `requirements.txt` updated (`Pillow>=11.1.0`, `starlette>=0.46.0`)
- [x] Exclusive directory staging, quarantine on `Undo(force=True)`, ZIP empty-dir & `testzip()` verification, strict `allowed_targets=[]` policy, unified rule ordering
- [x] Windows Inno Setup (`packaging/siftflow.iss`), Debian `.deb` (`packaging/build_deb.sh`), and `release.yml` multi-format workflow ready
- [x] Official website (`siftflow-website.html`) updated with download format selectors, SHA-256 notice, beta warning, known issues, and bug report link
- [ ] **GitHub Actions CI (6 OS/Python matrices + Ruff + Bandit + `pip-audit`)** — Pending push to GitHub
- [ ] **Build & Verify 6 Binaries (`Windows-x64.exe`, `Setup.exe`, `Portable.zip`, `AppImage`, `.deb`, `.tar.gz`) + `SHA256SUMS.txt` + Draft Beta Release** — Pending `release.yml` execution on GitHub Actions
