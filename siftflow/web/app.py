from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .. import __version__
from ..core.executor import run_rules, undo_batch
from ..core.models import Rule, WatchFolder
from ..core.presets import PRESET_CATALOG, build_rule_from_preset
from ..core.storage import Storage

STATIC_DIR = Path(__file__).parent / "static"


class RunRequest(BaseModel):
    folder_id: str | None = None
    dry_run: bool = True


class PresetInstallRequest(BaseModel):
    preset_id: str
    folder_id: str


def create_app(db_path: Path | str | None = None) -> FastAPI:
    storage = Storage(db_path=db_path)
    app = FastAPI(title="SiftFlow API", version=__version__)

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "version": __version__, "app": "SiftFlow"}

    @app.get("/api/stats")
    def stats() -> dict[str, Any]:
        folders = storage.list_folders()
        rules = storage.list_rules()
        batches = storage.list_batches(limit=100)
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
        }

    # --- Folders ---
    @app.get("/api/folders")
    def list_folders() -> list[WatchFolder]:
        return storage.list_folders()

    @app.post("/api/folders")
    def upsert_folder(folder: WatchFolder) -> WatchFolder:
        p = Path(folder.path).expanduser()
        if not p.exists():
            try:
                p.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise HTTPException(status_code=400, detail=f"Cannot access path: {exc}")
        return storage.upsert_folder(folder)

    @app.delete("/api/folders/{folder_id}")
    def delete_folder(folder_id: str) -> dict[str, bool]:
        if not storage.delete_folder(folder_id):
            raise HTTPException(status_code=404, detail="Folder not found")
        return {"deleted": True}

    # --- Rules ---
    @app.get("/api/rules")
    def list_rules(folder_id: str | None = Query(default=None)) -> list[Rule]:
        return storage.list_rules(folder_id=folder_id)

    @app.post("/api/rules")
    def upsert_rule(rule: Rule) -> Rule:
        if not storage.get_folder(rule.folder_id):
            raise HTTPException(status_code=404, detail="Target folder not found")
        return storage.upsert_rule(rule)

    @app.delete("/api/rules/{rule_id}")
    def delete_rule(rule_id: str) -> dict[str, bool]:
        if not storage.delete_rule(rule_id):
            raise HTTPException(status_code=404, detail="Rule not found")
        return {"deleted": True}

    # --- Execution & Undo ---
    @app.post("/api/execute")
    def execute(req: RunRequest):
        return run_rules(storage, folder_id=req.folder_id, dry_run=req.dry_run)

    @app.get("/api/history")
    def history(limit: int = 30):
        return storage.list_batches(limit=limit)

    @app.post("/api/undo/{batch_id}")
    def undo(batch_id: str):
        try:
            return undo_batch(storage, batch_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    # --- Presets & Config ---
    @app.get("/api/presets")
    def list_presets() -> list[dict[str, Any]]:
        return [
            {
                "id": p["id"],
                "name": p["name"],
                "description": p["description"],
                "match_mode": p["match_mode"].value,
                "conditions": [c.dict() for c in p["conditions"]],
                "actions": [a.dict() for a in p["actions"]],
            }
            for p in PRESET_CATALOG
        ]

    @app.post("/api/presets/install")
    def install_preset(req: PresetInstallRequest) -> Rule:
        if not storage.get_folder(req.folder_id):
            raise HTTPException(status_code=404, detail="Folder not found")
        try:
            rule = build_rule_from_preset(req.preset_id, req.folder_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        return storage.upsert_rule(rule)

    @app.get("/api/export")
    def export_config() -> JSONResponse:
        return JSONResponse(content=storage.export_config())

    @app.post("/api/import")
    def import_config(payload: dict[str, Any]) -> dict[str, int]:
        return storage.import_config(payload)

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/")
    def index():
        return FileResponse(STATIC_DIR / "index.html")

    return app
