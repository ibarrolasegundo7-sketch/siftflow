"""Backward-compatible facade re-exporting path_validator & authorization."""
from .authorization import (
    has_destructive_actions,
    require_destructive_authorization,
    validate_import_payload,
)
from .path_validator import (
    is_forbidden_system_path,
    is_symlink_or_junction,
    is_within,
    validate_destination_path,
    validate_safe_deletion_target,
    validate_watch_path,
)

__all__ = [
    "has_destructive_actions",
    "require_destructive_authorization",
    "validate_import_payload",
    "is_forbidden_system_path",
    "is_symlink_or_junction",
    "is_within",
    "validate_destination_path",
    "validate_safe_deletion_target",
    "validate_watch_path",
]
