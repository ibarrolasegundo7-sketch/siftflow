from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .integrity import sha256_single_file

CURRENT_SCHEMA_VERSION = 3


def _backup_database(db_path: Path) -> Path | None:
    if not db_path.exists() or db_path.stat().st_size == 0:
        return None
    sha = sha256_single_file(db_path)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    bak = db_path.with_name(f"{db_path.name}.bak.{ts}.{sha[:8]}")
    src_conn = sqlite3.connect(str(db_path), timeout=10.0)
    bak_conn = sqlite3.connect(str(bak), timeout=10.0)
    try:
        src_conn.backup(bak_conn)
        check = bak_conn.execute("PRAGMA integrity_check").fetchone()
        if not check or check[0] != "ok":
            raise RuntimeError(f"Database pre-migration backup failed integrity_check: {bak}")
    finally:
        bak_conn.close()
        src_conn.close()
    return bak


def run_migrations(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    existed_before = db_path.exists() and db_path.stat().st_size > 0

    conn = sqlite3.connect(str(db_path), timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=DELETE;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                applied_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS folders (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                path TEXT NOT NULL,
                recursive INTEGER NOT NULL DEFAULT 0,
                enabled INTEGER NOT NULL DEFAULT 1,
                allowed_targets_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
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
            """
        )
        conn.execute(
            """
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
                operations_json TEXT NOT NULL DEFAULT '[]'
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS batch_operations (
                batch_id TEXT NOT NULL,
                op_index INTEGER NOT NULL,
                op_json TEXT NOT NULL,
                PRIMARY KEY (batch_id, op_index)
            );
            """
        )
        conn.commit()

        row = conn.execute("SELECT COALESCE(MAX(version), 0) AS v FROM schema_migrations").fetchone()
        current_v = int(row["v"]) if row else 0
        if current_v >= CURRENT_SCHEMA_VERSION:
            return
    finally:
        conn.close()

    # Create consistent online SQLite backup before upgrading an existing DB
    if existed_before:
        _backup_database(db_path)

    conn = sqlite3.connect(str(db_path), timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("BEGIN EXCLUSIVE")
        now = datetime.now(timezone.utc).isoformat()

        # Migration v1 -> v2: ensure 'state' on batches and 'allowed_targets_json' on folders
        b_cols = {r["name"] for r in conn.execute("PRAGMA table_info(batches)").fetchall()}
        if "state" not in b_cols:
            conn.execute("ALTER TABLE batches ADD COLUMN state TEXT NOT NULL DEFAULT 'completed'")

        f_cols = {r["name"] for r in conn.execute("PRAGMA table_info(folders)").fetchall()}
        if "allowed_targets_json" not in f_cols:
            conn.execute("ALTER TABLE folders ADD COLUMN allowed_targets_json TEXT NOT NULL DEFAULT '[]'")

        # Migration v2 -> v3: safely normalize legacy operations_json into batch_operations
        batch_rows = conn.execute("SELECT batch_id, operations_json FROM batches").fetchall()
        before_count = len(batch_rows)
        expected_ops_by_batch: dict[str, list[dict]] = {}

        for br in batch_rows:
            bid = br["batch_id"]
            existing_ops = conn.execute(
                "SELECT COUNT(*) AS c FROM batch_operations WHERE batch_id = ?", (bid,)
            ).fetchone()["c"]
            if existing_ops > 0:
                continue

            raw_ops = json.loads(br["operations_json"] or "[]")
            seen_indices: set[int] = set()
            next_idx = 0
            normalized_ops: list[dict] = []
            for raw_op in raw_ops:
                idx = raw_op.get("op_index")
                if not isinstance(idx, int) or idx in seen_indices:
                    while next_idx in seen_indices:
                        next_idx += 1
                    idx = next_idx
                seen_indices.add(idx)
                raw_op["op_index"] = idx

                # Classify legacy hash_version conservatively
                if "hash_version" not in raw_op:
                    if not raw_op.get("source_sha256"):
                        raw_op["hash_version"] = "none"
                    else:
                        # Legacy raw file SHA-256 (never assume directory hash is safe)
                        raw_op["hash_version"] = "v1:raw_file"

                # Conservative legacy ownership: only executed MOVE/RENAME/TRASH with raw hash
                if "dest_published" not in raw_op:
                    if (
                        raw_op.get("status") == "executed"
                        and raw_op.get("action_type") in ("move", "rename", "trash")
                        and raw_op.get("hash_version") == "v1:raw_file"
                    ):
                        raw_op["dest_published"] = True
                    else:
                        raw_op["dest_published"] = False

                conn.execute(
                    "INSERT OR IGNORE INTO batch_operations (batch_id, op_index, op_json) VALUES (?, ?, ?)",
                    (bid, idx, json.dumps(raw_op)),
                )
                normalized_ops.append(raw_op)
            expected_ops_by_batch[bid] = normalized_ops

        after_count = conn.execute("SELECT COUNT(*) AS c FROM batches").fetchone()["c"]
        if after_count != before_count:
            raise RuntimeError("Migration verification failed: batch row count mismatch")

        # Verify integrity and completeness of every migrated operation
        for bid, expected_ops in expected_ops_by_batch.items():
            migrated_rows = conn.execute(
                "SELECT op_index, op_json FROM batch_operations WHERE batch_id = ? ORDER BY op_index ASC",
                (bid,),
            ).fetchall()
            if len(migrated_rows) < len(expected_ops):
                raise RuntimeError(
                    f"Migration verification failed: operation count mismatch for batch '{bid}'"
                )
            by_idx = {int(r["op_index"]): json.loads(r["op_json"]) for r in migrated_rows}
            for exp in expected_ops:
                got = by_idx.get(exp["op_index"])
                if not got:
                    raise RuntimeError(f"Migration verification failed: missing op {exp['op_index']} in '{bid}'")
                for field in ("action_type", "source_path", "destination_path", "source_sha256", "hash_version"):
                    if got.get(field) != exp.get(field):
                        raise RuntimeError(
                            f"Migration verification failed: '{field}' mismatch in '{bid}' op {exp['op_index']}"
                        )

        integrity = conn.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise RuntimeError("Migration verification failed: SQLite PRAGMA integrity_check did not return ok")

        conn.execute(
            "INSERT OR REPLACE INTO schema_migrations (version, applied_at) VALUES (?, ?)",
            (CURRENT_SCHEMA_VERSION, now),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
