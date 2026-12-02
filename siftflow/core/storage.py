from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .. import __version__
from .models import ExecutionBatch, PlannedOperation, Rule, WatchFolder


def get_default_data_dir() -> Path:
    return Path.home() / ".siftflow"


def _to_dict(model: Any) -> dict[str, Any]:
    return model.model_dump() if hasattr(model, "model_dump") else model.dict()


class Storage:
    def __init__(self, db_path: Path | str | None = None) -> None:
        if db_path is None:
            data_dir = get_default_data_dir()
            data_dir.mkdir(parents=True, exist_ok=True)
            self.db_path = data_dir / "siftflow.db"
        else:
            self.db_path = Path(db_path)
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Open a SQLite connection and ALWAYS close it on exit (prevents WinError 32 on Windows)."""
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=DELETE;
                CREATE TABLE IF NOT EXISTS folders (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    path TEXT NOT NULL,
                    recursive INTEGER NOT NULL DEFAULT 0,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS rules (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    folder_id TEXT NOT NULL,
                    match_mode TEXT NOT NULL,
                    conditions_json TEXT NOT NULL,
                    actions_json TEXT NOT NULL,
                    priority INTEGER NOT NULL DEFAULT 100,
                    stop_on_match INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS batch_operations (
                    batch_id TEXT NOT NULL,
                    op_index INTEGER NOT NULL,
                    op_json TEXT NOT NULL,
                    PRIMARY KEY (batch_id, op_index)
                );
                CREATE TABLE IF NOT EXISTS batches (
                    batch_id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    dry_run INTEGER NOT NULL,
                    folder_id TEXT,
                    state TEXT NOT NULL DEFAULT 'completed',
                    total_scanned INTEGER NOT NULL,
                    total_matched INTEGER NOT NULL,
                    total_executed INTEGER NOT NULL,
                    total_errors INTEGER NOT NULL,
                    reverted INTEGER NOT NULL DEFAULT 0,
                    operations_json TEXT NOT NULL
                );
                """
            )
            # Safe migration for existing v1.0 DBs lacking 'state' column
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(batches)").fetchall()}
            if "state" not in cols:
                conn.execute("ALTER TABLE batches ADD COLUMN state TEXT NOT NULL DEFAULT 'completed'")

    # --- Folders ---
    def list_folders(self) -> list[WatchFolder]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM folders ORDER BY created_at ASC").fetchall()
        return [
            WatchFolder(
                id=r["id"],
                name=r["name"],
                path=r["path"],
                recursive=bool(r["recursive"]),
                enabled=bool(r["enabled"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def get_folder(self, folder_id: str) -> WatchFolder | None:
        with self._connect() as conn:
            r = conn.execute("SELECT * FROM folders WHERE id = ?", (folder_id,)).fetchone()
        if not r:
            return None
        return WatchFolder(
            id=r["id"],
            name=r["name"],
            path=r["path"],
            recursive=bool(r["recursive"]),
            enabled=bool(r["enabled"]),
            created_at=r["created_at"],
        )

    def upsert_folder(self, folder: WatchFolder) -> WatchFolder:
        if not folder.id:
            folder.id = f"fld_{uuid.uuid4().hex[:8]}"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO folders (id, name, path, recursive, enabled, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name,
                    path=excluded.path,
                    recursive=excluded.recursive,
                    enabled=excluded.enabled
                """,
                (
                    folder.id,
                    folder.name,
                    str(Path(folder.path).expanduser().resolve()),
                    int(folder.recursive),
                    int(folder.enabled),
                    folder.created_at,
                ),
            )
        return folder

    def delete_folder(self, folder_id: str) -> bool:
        with self._connect() as conn:
            conn.execute("DELETE FROM rules WHERE folder_id = ?", (folder_id,))
            cur = conn.execute("DELETE FROM folders WHERE id = ?", (folder_id,))
        return cur.rowcount > 0

    # --- Rules ---
    def list_rules(self, folder_id: str | None = None) -> list[Rule]:
        with self._connect() as conn:
            if folder_id:
                rows = conn.execute(
                    "SELECT * FROM rules WHERE folder_id = ? ORDER BY priority ASC, created_at ASC",
                    (folder_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM rules ORDER BY priority ASC, created_at ASC"
                ).fetchall()
        return [
            Rule(
                id=r["id"],
                name=r["name"],
                description=r["description"],
                enabled=bool(r["enabled"]),
                folder_id=r["folder_id"],
                match_mode=r["match_mode"],
                conditions=json.loads(r["conditions_json"]),
                actions=json.loads(r["actions_json"]),
                priority=r["priority"],
                stop_on_match=bool(r["stop_on_match"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def get_rule(self, rule_id: str) -> Rule | None:
        with self._connect() as conn:
            r = conn.execute("SELECT * FROM rules WHERE id = ?", (rule_id,)).fetchone()
        if not r:
            return None
        return Rule(
            id=r["id"],
            name=r["name"],
            description=r["description"],
            enabled=bool(r["enabled"]),
            folder_id=r["folder_id"],
            match_mode=r["match_mode"],
            conditions=json.loads(r["conditions_json"]),
            actions=json.loads(r["actions_json"]),
            priority=r["priority"],
            stop_on_match=bool(r["stop_on_match"]),
            created_at=r["created_at"],
        )

    def upsert_rule(self, rule: Rule) -> Rule:
        if not rule.id:
            rule.id = f"rul_{uuid.uuid4().hex[:8]}"
        conds = json.dumps([_to_dict(c) for c in rule.conditions])
        acts = json.dumps([_to_dict(a) for a in rule.actions])
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO rules (id, name, description, enabled, folder_id, match_mode, conditions_json, actions_json, priority, stop_on_match, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name,
                    description=excluded.description,
                    enabled=excluded.enabled,
                    folder_id=excluded.folder_id,
                    match_mode=excluded.match_mode,
                    conditions_json=excluded.conditions_json,
                    actions_json=excluded.actions_json,
                    priority=excluded.priority,
                    stop_on_match=excluded.stop_on_match
                """,
                (
                    rule.id,
                    rule.name,
                    rule.description,
                    int(rule.enabled),
                    rule.folder_id,
                    rule.match_mode.value,
                    conds,
                    acts,
                    rule.priority,
                    int(rule.stop_on_match),
                    rule.created_at,
                ),
            )
        return rule

    def delete_rule(self, rule_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM rules WHERE id = ?", (rule_id,))
        return cur.rowcount > 0

    # --- Batches, Journal & History ---

    def save_operation(self, batch: ExecutionBatch, op: PlannedOperation) -> None:
        """O(1) WAL persistence for a single operation transition."""
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO batch_operations (batch_id, op_index, op_json) VALUES (?, ?, ?)",
                (batch.batch_id, op.op_index, json.dumps(_to_dict(op))),
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO batches
                (batch_id, timestamp, dry_run, folder_id, state, total_scanned, total_matched, total_executed, total_errors, reverted, operations_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]')
                """,
                (
                    batch.batch_id,
                    batch.timestamp,
                    int(batch.dry_run),
                    batch.folder_id,
                    batch.state,
                    batch.total_scanned,
                    batch.total_matched,
                    batch.total_executed,
                    batch.total_errors,
                    int(batch.reverted),
                ),
            )

    def _load_ops(self, conn: sqlite3.Connection, row: sqlite3.Row) -> list[PlannedOperation]:
        op_rows = conn.execute(
            "SELECT op_json FROM batch_operations WHERE batch_id = ? ORDER BY op_index ASC",
            (row["batch_id"],),
        ).fetchall()
        if op_rows:
            return [PlannedOperation(**json.loads(r["op_json"])) for r in op_rows]
        return [PlannedOperation(**o) for o in json.loads(row["operations_json"])]

    def save_batch(self, batch: ExecutionBatch) -> None:
        ops_json = json.dumps([_to_dict(op) for op in batch.operations])
        with self._connect() as conn:
            for op in batch.operations:
                conn.execute(
                    "INSERT OR REPLACE INTO batch_operations (batch_id, op_index, op_json) VALUES (?, ?, ?)",
                    (batch.batch_id, op.op_index, json.dumps(_to_dict(op))),
                )
            conn.execute(
                """
                INSERT OR REPLACE INTO batches
                (batch_id, timestamp, dry_run, folder_id, state, total_scanned, total_matched, total_executed, total_errors, reverted, operations_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    batch.batch_id,
                    batch.timestamp,
                    int(batch.dry_run),
                    batch.folder_id,
                    batch.state,
                    batch.total_scanned,
                    batch.total_matched,
                    batch.total_executed,
                    batch.total_errors,
                    int(batch.reverted),
                    ops_json,
                ),
            )

    def list_batches(self, limit: int = 50) -> list[ExecutionBatch]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM batches ORDER BY timestamp DESC LIMIT ?", (limit,)
            ).fetchall()
            return [
                ExecutionBatch(
                    batch_id=r["batch_id"],
                    timestamp=r["timestamp"],
                    dry_run=bool(r["dry_run"]),
                    folder_id=r["folder_id"],
                    state=r["state"] if "state" in r.keys() else "completed",
                    total_scanned=r["total_scanned"],
                    total_matched=r["total_matched"],
                    total_executed=r["total_executed"],
                    total_errors=r["total_errors"],
                    reverted=bool(r["reverted"]),
                    operations=self._load_ops(conn, r),
                )
                for r in rows
            ]

    def list_interrupted_batches(self) -> list[ExecutionBatch]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM batches WHERE state IN ('in_progress', 'interrupted', 'restoring') ORDER BY timestamp DESC"
            ).fetchall()
            return [
                ExecutionBatch(
                    batch_id=r["batch_id"],
                    timestamp=r["timestamp"],
                    dry_run=bool(r["dry_run"]),
                    folder_id=r["folder_id"],
                    state=r["state"],
                    total_scanned=r["total_scanned"],
                    total_matched=r["total_matched"],
                    total_executed=r["total_executed"],
                    total_errors=r["total_errors"],
                    reverted=bool(r["reverted"]),
                    operations=self._load_ops(conn, r),
                )
                for r in rows
            ]

    def get_batch(self, batch_id: str) -> ExecutionBatch | None:
        with self._connect() as conn:
            r = conn.execute("SELECT * FROM batches WHERE batch_id = ?", (batch_id,)).fetchone()
            if not r:
                return None
            return ExecutionBatch(
                batch_id=r["batch_id"],
                timestamp=r["timestamp"],
                dry_run=bool(r["dry_run"]),
                folder_id=r["folder_id"],
                state=r["state"] if "state" in r.keys() else "completed",
                total_scanned=r["total_scanned"],
                total_matched=r["total_matched"],
                total_executed=r["total_executed"],
                total_errors=r["total_errors"],
                reverted=bool(r["reverted"]),
                operations=self._load_ops(conn, r),
            )

    def export_config(self) -> dict[str, Any]:
        return {
            "version": __version__,
            "folders": [_to_dict(f) for f in self.list_folders()],
            "rules": [_to_dict(r) for r in self.list_rules()],
        }

    def import_config(self, payload: dict[str, Any]) -> dict[str, int]:
        folders_added = 0
        rules_added = 0
        for f_data in payload.get("folders", []):
            self.upsert_folder(WatchFolder(**f_data))
            folders_added += 1
        for r_data in payload.get("rules", []):
            self.upsert_rule(Rule(**r_data))
            rules_added += 1
        return {"folders": folders_added, "rules": rules_added}
