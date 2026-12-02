from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from pydantic import BaseModel, Field


class MatchMode(str, Enum):
    ALL = "all"
    ANY = "any"


class ConditionType(str, Enum):
    EXTENSION = "extension"          # comma-separated e.g. "pdf,docx"
    NAME_CONTAINS = "name_contains"  # substring (case-insensitive)
    NAME_REGEX = "name_regex"        # regex pattern
    SIZE_GT_KB = "size_gt_kb"        # file size > N KB
    SIZE_LT_KB = "size_lt_kb"        # file size < N KB
    AGE_DAYS_GT = "age_days_gt"      # modified more than N days ago
    CONTENT_CONTAINS = "content_contains"  # text inside file
    ITEM_TYPE = "item_type"          # "file" or "dir"


class ActionType(str, Enum):
    MOVE = "move"                    # move to target folder (supports {year}, {month}, etc.)
    COPY = "copy"                    # copy to target folder
    RENAME = "rename"                # rename in place using template
    ARCHIVE_ZIP = "archive_zip"      # compress into zip in target folder
    TRASH = "trash"                  # move to SiftFlow safe trash (undoable)


class CollisionPolicy(str, Enum):
    RENAME_COUNTER = "rename_counter"
    SKIP = "skip"
    OVERWRITE = "overwrite"


class Condition(BaseModel):
    type: ConditionType
    value: str
    negate: bool = False


class Action(BaseModel):
    type: ActionType
    target: str = ""
    collision: CollisionPolicy = CollisionPolicy.RENAME_COUNTER


class Rule(BaseModel):
    id: str = ""
    name: str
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
    name: str
    path: str
    recursive: bool = False
    enabled: bool = True
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class PlannedOperation(BaseModel):
    rule_id: str
    rule_name: str
    source_path: str
    destination_path: str
    action_type: ActionType
    size_bytes: int
    status: Literal["planned", "executed", "skipped", "error", "reverted"] = "planned"
    message: str = ""


class ExecutionBatch(BaseModel):
    batch_id: str
    timestamp: str
    dry_run: bool
    folder_id: str | None = None
    total_scanned: int = 0
    total_matched: int = 0
    total_executed: int = 0
    total_errors: int = 0
    reverted: bool = False
    operations: list[PlannedOperation] = Field(default_factory=list)
