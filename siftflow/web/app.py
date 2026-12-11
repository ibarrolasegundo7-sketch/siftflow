from __future__ import annotations

import os
import secrets
from pathlib import Path
from typing import Any

from urllib.parse import urlparse
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .. import __version__
from ..autostart import is_autostart_enabled, set_autostart
from ..core.executor import recover_interrupted_batches, run_rules, undo_batch
from ..core.models import ImportConfigPayload, Rule, WatchFolder
from ..core.security import validate_import_payload, validate_watch_path
from ..core.presets import PRESET_CATALOG, build_rule_from_preset
from ..core.storage import Storage, _to_dict, get_default_data_dir

STATIC_DIR = Path(__file__).parent / "static"
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "testserver", "::1"}


class RunRequest(BaseModel):
    folder_id: str | None = None
    dry_run: bool = True
    stability_seconds: float = 0.25
    allow_destructive: bool = False


class PresetInstallRequest(BaseModel):
    preset_id: str
    folder_id: str


class AutostartRequest(BaseModel):
    enabled: bool


def _load_or_create_token(token_path: Path | None = None) -> str:
    env_tok = os.environ.get("SIFTFLOW_API_TOKEN")
    if env_tok:
        return env_tok
    path = token_path or (get_default_data_dir() / "api.token")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        tok = path.read_text(encoding="utf-8").strip()
        if len(tok) >= 16:
            return tok
    tok = secrets.token_urlsafe(32)
    path.write_text(tok, encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return tok


def create_app(db_path: Path | str | None = None, api_token: str | None = None) -> FastAPI:
    storage = Storage(db_path=db_path)
    token_file = (Path(db_path).parent / "api.token") if db_path else None
    active_token = api_token or _load_or_create_token(token_file)

    app = FastAPI(title="SiftFlow API", version=__version__)

    @app.middleware("http")
    async def host_and_origin_guard(request: Request, call_next):
        host_header = request.headers.get("host", "")
        # urlparse handles bracketed IPv6 hosts ("[::1]:8765") as well as "host:port".
        host_only = (urlparse(f"//{host_header}").hostname or "").lower() if host_header else ""
        if host_only and host_only not in ALLOWED_HOSTS:
            return JSONResponse(status_code=403, content={"detail": "Forbidden host header"})
        for hdr in ("origin", "referer"):
            val = request.headers.get(hdr)
            if val:
                parsed = urlparse(val)
                if parsed.hostname and parsed.hostname.lower() not in ALLOWED_HOSTS:
                    return JSONResponse(status_code=403, content={"detail": f"Forbidden {hdr} header"})
        return await call_next(request)

    def require_token(
        authorization: str | None = Header(default=None),
        x_siftflow_token: str | None = Header(default=None),
    ) -> None:
        supplied = x_siftflow_token
        if not supplied and authorization and authorization.lower().startswith("bearer "):
            supplied = authorization[7:].strip()
        if not supplied or not secrets.compare_digest(supplied, active_token):
            raise HTTPException(status_code=401, detail="Unauthorized: missing or invalid API token")

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "version": __version__, "app": "SiftFlow"}

    @app.get("/api/stats", dependencies=[Depends(require_token)])
    def stats() -> dict[str, Any]:
        folders = storage.list_folders()
        rules = storage.list_rules()
        batches = storage.list_batches(limit=100)
        interrupted = storage.list_interrupted_batches()
        real_batches = [b for b in batches if not b.dry_run and not b.reverted]
        files_processed = sum(b.total_executed for b in real_batches)
        bytes_processed = sum(
            op.size_bytes
            for b in real_batches
            for op in b.operations
            if op.status == "executed"
        )
        return {
            "total_folders": len(folders),
            "active_folders": sum(1 for f in folders if f.enabled),
            "total_rules": len(rules),
            "active_rules": sum(1 for r in rules if r.enabled),
            "files_processed": files_processed,
            "bytes_processed": bytes_processed,
            "total_batches": len(batches),
            "interrupted_count": len(interrupted),
            "autostart_enabled": is_autostart_enabled(),
        }

    # --- Folders ---
    @app.get("/api/folders", dependencies=[Depends(require_token)])
    def list_folders() -> list[WatchFolder]:
        return storage.list_folders()

    @app.post("/api/folders", dependencies=[Depends(require_token)])
    def upsert_folder(folder: WatchFolder) -> WatchFolder:
        try:
            validated = validate_watch_path(folder.path)
        except (ValueError, PermissionError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if validated.exists() and not validated.is_dir():
            raise HTTPException(status_code=400, detail="Path exists but is not a directory")
        if not validated.exists():
            try:
                validated.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise HTTPException(status_code=400, detail=f"Cannot access path: {exc}")
        return storage.upsert_folder(folder)

    @app.delete("/api/folders/{folder_id}", dependencies=[Depends(require_token)])
    def delete_folder(folder_id: str) -> dict[str, bool]:
        if not storage.delete_folder(folder_id):  # also deletes the folder's rules
            raise HTTPException(status_code=404, detail="Folder not found")
        return {"deleted": True}

    # --- Rules ---
    @app.get("/api/rules", dependencies=[Depends(require_token)])
    def list_rules(folder_id: str | None = None) -> list[Rule]:
        return storage.list_rules(folder_id=folder_id)

    @app.post("/api/rules", dependencies=[Depends(require_token)])
    def upsert_rule(rule: Rule) -> Rule:
        if not storage.get_folder(rule.folder_id):
            raise HTTPException(status_code=404, detail="Target folder not found")
        if rule.id:
            existing = storage.get_rule(rule.id)
            if existing:
                # Editing keeps the original creation date (it participates in rule ordering).
                rule.created_at = existing.created_at
        return storage.upsert_rule(rule)

    @app.delete("/api/rules/{rule_id}", dependencies=[Depends(require_token)])
    def delete_rule(rule_id: str) -> dict[str, bool]:
        if not storage.delete_rule(rule_id):
            raise HTTPException(status_code=404, detail="Rule not found")
        return {"deleted": True}

    # --- Execution, Undo & Recovery ---
    @app.post("/api/execute", dependencies=[Depends(require_token)])
    def execute(req: RunRequest):
        try:
            return run_rules(
                storage,
                folder_id=req.folder_id,
                dry_run=req.dry_run,
                stability_seconds=max(0.0, req.stability_seconds),
                allow_destructive=req.allow_destructive,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/history", dependencies=[Depends(require_token)])
    def history(limit: int = 30):
        return storage.list_batches(limit=max(1, min(limit, 500)))

    @app.post("/api/undo/{batch_id}", dependencies=[Depends(require_token)])
    def undo(batch_id: str):
        try:
            return undo_batch(storage, batch_id)
        except (ValueError, PermissionError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/recovery", dependencies=[Depends(require_token)])
    def recover():
        recovered = recover_interrupted_batches(storage, auto_rollback=True)
        return {"recovered_count": len(recovered), "batches": recovered}

    # --- Presets, System & Config ---
    @app.get("/api/presets", dependencies=[Depends(require_token)])
    def list_presets() -> list[dict[str, Any]]:
        return [
            {
                "id": p["id"],
                "name": p["name"],
                "description": p["description"],
                "match_mode": p["match_mode"].value,
                "conditions": [_to_dict(c) for c in p["conditions"]],
                "actions": [_to_dict(a) for a in p["actions"]],
            }
            for p in PRESET_CATALOG
        ]

    @app.post("/api/presets/install", dependencies=[Depends(require_token)])
    def install_preset(req: PresetInstallRequest) -> Rule:
        if not storage.get_folder(req.folder_id):
            raise HTTPException(status_code=404, detail="Folder not found")
        try:
            rule = build_rule_from_preset(req.preset_id, req.folder_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        return storage.upsert_rule(rule)

    @app.get("/api/system/autostart", dependencies=[Depends(require_token)])
    def get_autostart() -> dict[str, bool]:
        return {"enabled": is_autostart_enabled()}

    @app.post("/api/system/autostart", dependencies=[Depends(require_token)])
    def toggle_autostart(req: AutostartRequest) -> dict[str, bool]:
        return {"enabled": set_autostart(req.enabled)}

    @app.get("/api/export", dependencies=[Depends(require_token)])
    def export_config() -> JSONResponse:
        return JSONResponse(content=storage.export_config())

    @app.post("/api/import", dependencies=[Depends(require_token)])
    def import_config(payload: ImportConfigPayload) -> dict[str, int]:
        try:
            validate_import_payload(payload)
        except (ValueError, PermissionError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return storage.import_config(_to_dict(payload))

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", response_class=HTMLResponse)
    def index():
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        injected = html.replace(
            "<head>",
            f'<head>\n  <meta name="siftflow-token" content="{active_token}" />',
            1,
        )
        return HTMLResponse(content=injected)

    return app
