from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import uvicorn
from rich.console import Console
from rich.table import Table

from . import __version__
from .core.executor import run_rules, undo_batch
from .core.presets import PRESET_CATALOG
from .core.storage import Storage
from .core.watcher import FolderWatcher
from .web.app import create_app

console = Console()


def cmd_ui(args: argparse.Namespace) -> None:
    app = create_app(db_path=args.db)
    console.print(
        f"[bold amber]SiftFlow v{__version__}[/] UI running at [cyan]http://{args.host}:{args.port}[/]"
    )
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


def cmd_run(args: argparse.Namespace) -> None:
    storage = Storage(db_path=args.db)
    batch = run_rules(storage, folder_id=args.folder_id, dry_run=args.dry_run)
    mode = "[yellow]DRY-RUN[/]" if batch.dry_run else "[green]EXECUTED[/]"
    console.print(f"{mode} Batch [bold]{batch.batch_id}[/] — Scanned: {batch.total_scanned}, Matched: {batch.total_matched}, Executed: {batch.total_executed}, Errors: {batch.total_errors}")
    if batch.operations:
        table = Table(show_header=True, header_style="bold")
        table.add_column("Rule")
        table.add_column("Action")
        table.add_column("Source")
        table.add_column("Destination")
        table.add_column("Status")
        for op in batch.operations:
            table.add_row(op.rule_name, op.action_type.value, op.source_path, op.destination_path, op.status)
        console.print(table)


def cmd_watch(args: argparse.Namespace) -> None:
    storage = Storage(db_path=args.db)
    console.print(f"[bold green]SiftFlow Watcher[/] polling every {args.interval}s. Press Ctrl+C to stop.")

    def _on_batch(batch):
        console.print(f"[cyan]Batch {batch.batch_id}[/]: {batch.total_executed} operations executed.")

    watcher = FolderWatcher(storage, interval_seconds=args.interval, on_batch=_on_batch)
    try:
        watcher.start_blocking()
    except KeyboardInterrupt:
        watcher.stop()
        console.print("\n[yellow]Watcher stopped.[/]")


def cmd_undo(args: argparse.Namespace) -> None:
    storage = Storage(db_path=args.db)
    try:
        batch = undo_batch(storage, args.batch_id)
        console.print(f"[green]Reverted batch {batch.batch_id}[/] ({len(batch.operations)} operations processed).")
    except ValueError as exc:
        console.print(f"[red]Error:[/] {exc}")
        sys.exit(1)


def cmd_presets(_: argparse.Namespace) -> None:
    table = Table(title="SiftFlow Built-in Presets")
    table.add_column("ID", style="cyan")
    table.add_column("Name", style="bold")
    table.add_column("Description")
    for p in PRESET_CATALOG:
        table.add_row(p["id"], p["name"], p["description"])
    console.print(table)


def cmd_export(args: argparse.Namespace) -> None:
    storage = Storage(db_path=args.db)
    data = storage.export_config()
    Path(args.output).write_text(json.dumps(data, indent=2), encoding="utf-8")
    console.print(f"[green]Exported[/] {len(data['folders'])} folders and {len(data['rules'])} rules to {args.output}")


def cmd_import(args: argparse.Namespace) -> None:
    storage = Storage(db_path=args.db)
    payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
    res = storage.import_config(payload)
    console.print(f"[green]Imported[/] {res['folders']} folders and {res['rules']} rules.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="siftflow", description="SiftFlow — Local-first visual file automation")
    parser.add_argument("--db", default=None, help="Custom SQLite database path")
    parser.add_argument("--version", action="version", version=f"SiftFlow {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ui = sub.add_parser("ui", help="Launch local Web UI")
    p_ui.add_argument("--host", default="127.0.0.1")
    p_ui.add_argument("--port", type=int, default=8765)
    p_ui.set_defaults(func=cmd_ui)

    p_run = sub.add_parser("run", help="Run automation rules once")
    p_run.add_argument("--folder-id", default=None)
    p_run.add_argument("--dry-run", action="store_true", help="Simulate without modifying files")
    p_run.set_defaults(func=cmd_run)

    p_watch = sub.add_parser("watch", help="Watch folders continuously")
    p_watch.add_argument("--interval", type=float, default=2.0)
    p_watch.set_defaults(func=cmd_watch)

    p_undo = sub.add_parser("undo", help="Revert an executed batch")
    p_undo.add_argument("batch_id")
    p_undo.set_defaults(func=cmd_undo)

    p_presets = sub.add_parser("presets", help="List built-in rule presets")
    p_presets.set_defaults(func=cmd_presets)

    p_exp = sub.add_parser("export", help="Export folders and rules to JSON")
    p_exp.add_argument("output")
    p_exp.set_defaults(func=cmd_export)

    p_imp = sub.add_parser("import", help="Import folders and rules from JSON")
    p_imp.add_argument("input")
    p_imp.set_defaults(func=cmd_import)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
