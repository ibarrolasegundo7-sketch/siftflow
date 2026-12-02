from __future__ import annotations

from pathlib import Path

from .models import ActionType, CollisionPolicy, ImportConfigPayload, Rule
from .path_validator import validate_watch_path


def has_destructive_actions(rules: list[Rule]) -> bool:
    return any(
        a.type == ActionType.TRASH or a.collision == CollisionPolicy.OVERWRITE
        for r in rules
        for a in r.actions
    )


def require_destructive_authorization(rules: list[Rule], allow_destructive: bool) -> None:
    if not allow_destructive and has_destructive_actions(rules):
        raise PermissionError(
            "Destructive operations (trash/overwrite) require explicit authorization (allow_destructive=True)"
        )


def validate_import_payload(payload: ImportConfigPayload, data_dir: Path | None = None) -> None:
    if len(payload.folders) > 100 or len(payload.rules) > 500:
        raise ValueError("Import payload exceeds safety limits")
    for f in payload.folders:
        validate_watch_path(f.path, data_dir=data_dir)
    if has_destructive_actions(payload.rules) and not payload.confirm_destructive:
        raise ValueError(
            "Import contains destructive rules (trash/overwrite); explicit confirmation required"
        )
