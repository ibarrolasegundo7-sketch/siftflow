# SiftFlow Threat Model (`v1.3.0-beta.1`)

## Scope & Trust Boundaries
SiftFlow executes locally on the user's workstation (`127.0.0.1`). It does not expose a public network service or connect to cloud APIs.

## Threats & Mitigations
| Threat | Mitigation | Verification |
| :--- | :--- | :--- |
| **DNS Rebinding / CSRF against local FastAPI** | `Host`, `Origin`, and `Referer` middleware restricts requests to `127.0.0.1`, `localhost`, `::1`, `testserver`, plus per-session `X-SiftFlow-Token` (`secrets.compare_digest`). | `test_api_security_and_autostart_i18n`, `test_phase8_origin_and_referer_csrf_guard` |
| **XSS via Imported JSON Rule/Folder Names** | Frontend (`app.js`) builds all DOM nodes via `document.createElement` and `textContent` with `addEventListener`, eliminating `innerHTML` and inline `onclick`. | Code inspection + static asset tests |
| **Symlink / NTFS Junction Escape** | `is_symlink_or_junction()` checks `is_symlink()`, `S_ISLNK`, and Windows `FILE_ATTRIBUTE_REPARSE_POINT` across watched folders, ancestors, items, and destinations. | `test_security_symlinks_traversal_and_json_import` |
| **Path Traversal & System Directory Deletion** | `path_validator.py` blocks empty paths, `.`, `..`, CWD, filesystem roots, system directories and their subdirectories, internal `.siftflow` dirs, and destinations inside source dirs. | `test_p0_1_empty_destination_never_deletes_cwd`, `test_p0_05_*`, `test_high_2_3_*` |
| **Concurrent Overwrite Race (TOCTOU)** | `atomic_fs.py` uses `os.link` + `unlink` (same-FS), `os.open(..., O_CREAT | O_EXCL)` (copy/cross-device), `copytree(dirs_exist_ok=False)`, and `uuid4` staging + `os.replace`. | `test_p0_03_atomic_no_clobber_concurrent_destination`, `test_crit_5_*` |
| **Unauthorized Destructive Rules** | `require_destructive_authorization()` in the core engine blocks `TRASH` and `OVERWRITE` unless explicitly authorized across CLI (`--yes`), API, Watchdog, and GUI modal. | `test_crit_4_centralized_destructive_authorization` |

## Explicit Boundaries
- SiftFlow cannot prevent a malicious local process running under the same OS user account from modifying `~/.siftflow/siftflow.db` or `api.token` (`0600` on POSIX).
- `pip-audit` could not be executed in this offline environment (see `AUDIT.md` / `RELEASE_CHECKLIST.md`).
