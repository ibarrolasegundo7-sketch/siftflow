from __future__ import annotations

import os
import re
import time
from pathlib import Path

from .models import Condition, ConditionType, MatchMode, Rule
from .security import is_symlink_or_junction

MAX_CONTENT_SCAN_BYTES = 2 * 1024 * 1024


def _evaluate_condition(path: Path, stat_res: os.stat_result, cond: Condition) -> bool:
    ctype = cond.type
    val = cond.value.strip()
    result = False

    if ctype == ConditionType.ITEM_TYPE:
        if val.lower() == "file":
            result = path.is_file()
        elif val.lower() == "dir":
            result = path.is_dir()

    elif ctype == ConditionType.EXTENSION:
        if path.is_file():
            exts = {e.strip().lower().lstrip(".") for e in val.split(",") if e.strip()}
            lower_name = path.name.lower()
            # Supports multi-part extensions such as "tar.gz" as well as simple ones.
            result = any(lower_name.endswith("." + ext) and len(lower_name) > len(ext) + 1 for ext in exts)

    elif ctype == ConditionType.NAME_CONTAINS:
        result = val.lower() in path.name.lower()

    elif ctype == ConditionType.NAME_REGEX:
        try:
            result = bool(re.search(val, path.name))
        except re.error:
            result = False

    elif ctype == ConditionType.SIZE_GT_KB:
        try:
            threshold = float(val) * 1024.0
            result = path.is_file() and stat_res.st_size > threshold
        except ValueError:
            result = False

    elif ctype == ConditionType.SIZE_LT_KB:
        try:
            threshold = float(val) * 1024.0
            result = path.is_file() and stat_res.st_size < threshold
        except ValueError:
            result = False

    elif ctype == ConditionType.AGE_DAYS_GT:
        try:
            days = float(val)
            age_seconds = time.time() - stat_res.st_mtime
            result = age_seconds > (days * 86400.0)
        except ValueError:
            result = False

    elif ctype == ConditionType.CONTENT_CONTAINS:
        if path.is_file() and stat_res.st_size <= MAX_CONTENT_SCAN_BYTES:
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
                result = val.lower() in text.lower()
            except OSError:
                result = False

    return (not result) if cond.negate else result


def matches_rule(path: Path, rule: Rule) -> bool:
    if not rule.enabled or not rule.conditions:
        return False
    if is_symlink_or_junction(path):
        return False
    try:
        stat_res = path.stat()
    except OSError:
        return False

    outcomes = [_evaluate_condition(path, stat_res, cond) for cond in rule.conditions]
    if rule.match_mode == MatchMode.ALL:
        return all(outcomes)
    return any(outcomes)
