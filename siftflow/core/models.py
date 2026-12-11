from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal
from pydantic import BaseModel, Field, field_validator


class MatchMode(str, Enum):
    ALL = "all"
    ANY = "any"


class ConditionType(str, Enum):
    EXTENSION = "extension"
    NAME_CONTAINS = "name_contains"
    NAME_REGEX = "name_regex"
    SIZE_GT_KB = "size_gt_kb"
    SIZE_LT_KB = "size_lt_kb"
    AGE_DAYS_GT = "age_days_gt"
    CONTENT_CONTAINS = "content_contains"
    ITEM_TYPE = "item_type"


class ActionType(str, Enum):
    MOVE = "move"
    COPY = "copy"
    RENAME = "rename"
    ARCHIVE_ZIP = "archive_zip"
    TRASH = "trash"


class CollisionPolicy(str, Enum):
    RENAME_COUNTER = "rename_counter"
    SKIP = "skip"
    OVERWRITE = "overwrite"


class Condition(BaseModel):
    type: ConditionType
    value: str
    negate: bool = False

    @field_validator("value")
    @classmethod
    def _value_not_blank(cls, v: str) -> str:
        # An empty value would make name_contains/name_regex match every file.
        if not v or not v.strip():
            raise ValueError("Condition value cannot be empty")
        return v


class Action(BaseModel):
    type: ActionType
    target: str = ""
    collision: CollisionPolicy = CollisionPolicy.RENAME_COUNTER


class Rule(BaseModel):
    id: str = ""
    name: str = Field(min_length=1)
    description: str = ""
    enabled: bool = True
    folder_id: str
    match_mode: MatchMode = MatchMode.ALL
    conditions: list[Condition] = Field(default_factory=list)
    actions: list[Action] = Field(default_factory=list)
    priority: int = 100
    stop_on_match: bool = True
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class WatchFolder(BaseModel):
    id: str = ""
    name: str = Field(min_length=1)
    path: str
    recursive: bool = False
    enabled: bool = True
    allowed_targets: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


HashVersion = Literal["v2:manifest", "v1:raw_file", "v1:legacy_dir", "none"]

OperationStatus = Literal[
    "planned",
    "validated",
    "rejected",
    "backup_started",
    "backup_verified",
    "staging_started",
    "staging_verified",
    "exec_prepared",
    "pending",
    "dest_created",
    "dest_verified",
    "source_pending_delete",
    "exec_applied",
    "executed",
    "skipped",
    "restore_started",
    "restore_applied",
    "restore_verified",
    "reverted",
    "conflict",
    "error",
]

BatchState = Literal[
    "simulated",
    "in_progress",
    "completed",
    "interrupted",
    "restoring",
    "partially_reverted",
    "reverted",
    "conflict",
]


class PlannedOperation(BaseModel):
    op_index: int = 0
    rule_id: str
    rule_name: str
    source_path: str
    destination_path: str
    action_type: ActionType
    size_bytes: int
    status: OperationStatus = "planned"
    message: str = ""
    hash_version: HashVersion = "v2:manifest"
    backup_path: str | None = None
    backup_sha256: str | None = None
    overwritten_existing: bool = False
    source_sha256: str | None = None
    dest_sha256: str | None = None
    # Filesystem object identity & ownership tracking
    src_dev: int | None = None
    src_ino: int | None = None
    dest_dev: int | None = None
    dest_ino: int | None = None
    dest_ctime_ns: int | None = None
    dest_published: bool = False


class ExecutionBatch(BaseModel):
    batch_id: str
    timestamp: str
    dry_run: bool
    folder_id: str | None = None
    state: BatchState = "completed"
    total_scanned: int = 0
    total_matched: int = 0
    total_executed: int = 0
    total_errors: int = 0
    reverted: bool = False
    operations: list[PlannedOperation] = Field(default_factory=list)


class ImportConfigPayload(BaseModel):
    version: str = "1.3.0-beta.5"
    confirm_destructive: bool = False
    folders: list[WatchFolder] = Field(default_factory=list)
    rules: list[Rule] = Field(default_factory=list)
