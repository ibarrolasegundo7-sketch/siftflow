from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Sequence

from .models import ActionType, CollisionPolicy, ImportConfigPayload, Rule, WatchFolder
from .path_validator import validate_watch_path


def has_destructive_actions(rules: Sequence[Rule]) -> bool:
    return any(
        a.type == ActionType.TRASH or a.collision == CollisionPolicy.OVERWRITE
        for r in rules
        for a in r.actions
    )


def compute_rules_digest(
    rules: Sequence[Rule],
    folders: Sequence[WatchFolder] | None = None,
) -> str:
    """
    Compute a cryptographic SHA-256 digest binding destructive authorization to the exact
    execution plan: folders (paths, recursive, enabled, allowed_targets) and rules
    (priority, stop_on_match, match_mode, conditions, actions).
    """
    rules_payload = [
        {
            "id": r.id,
            "folder_id": r.folder_id,
            "enabled": r.enabled,
            "priority": r.priority,
            "stop_on_match": r.stop_on_match,
            "match_mode": r.match_mode.value,
            "conditions": [(c.type.value, c.value, c.negate) for c in r.conditions],
            "actions": [(a.type.value, a.target, a.collision.value) for a in r.actions],
        }
        for r in sorted(rules, key=lambda x: (x.priority, x.created_at, x.id))
    ]
    if folders is not None:
        folders_payload = [
            {
                "id": f.id,
                "path": str(Path(f.path).expanduser()),
                "recursive": f.recursive,
                "enabled": f.enabled,
                "allowed_targets": sorted(f.allowed_targets),
            }
            for f in sorted(folders, key=lambda x: x.id)
        ]
        payload: object = {"folders": folders_payload, "rules": rules_payload}
    else:
        payload = rules_payload
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def require_destructive_authorization(
    rules: Sequence[Rule],
    allow_destructive: bool,
    authorized_rules_digest: str | None = None,
    folders: Sequence[WatchFolder] | None = None,
) -> None:
    if authorized_rules_digest is not None:
        current_digest = compute_rules_digest(rules, folders=folders)
        if current_digest != authorized_rules_digest:
            raise PermissionError(
                "Execution plan (folders, priorities, conditions, or actions) changed after authorization; aborting"
            )
    if not allow_destructive and has_destructive_actions(rules):
        raise PermissionError(
            "Destructive operations (trash/overwrite) require explicit authorization (allow_destructive=True)"
        )


def validate_import_payload(
    payload: ImportConfigPayload,
    data_dir: Path | None = None,
    explicit_user_confirmation: bool | None = None,
) -> None:
    if len(payload.folders) > 100 or len(payload.rules) > 500:
        raise ValueError("Import payload exceeds safety limits")
    for f in payload.folders:
        validate_watch_path(f.path, data_dir=data_dir)
    confirmed = explicit_user_confirmation if explicit_user_confirmation is not None else payload.confirm_destructive
    if has_destructive_actions(payload.rules) and not confirmed:
        raise ValueError(
            "Import contains destructive rules (trash/overwrite); explicit confirmation required"
        )
