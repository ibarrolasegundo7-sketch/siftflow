from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import uvicorn
from rich.console import Console
from rich.table import Table

from . import __version__
from .autostart import is_autostart_enabled, set_autostart
from .core.executor import DEFAULT_STABILITY_SECONDS, recover_interrupted_batches, run_rules, undo_batch
from .core.i18n import t
from .core.models import ImportConfigPayload
from .core.presets import PRESET_CATALOG
from .core.security import validate_import_payload
from .core.storage import Storage
from .core.watcher import FolderWatcher
from .desktop import main as desktop_main
from .web.app import create_app

console = Console()


def cmd_ui(args: argparse.Namespace) -> None:
    app = create_app(db_path=args.db)
    console.print(
        f"[bold yellow]SiftFlow v{__version__}[/] UI running at [cyan]http://{args.host}:{args.port}[/]"
    )
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


def cmd_gui(_: argparse.Namespace) -> None:
    desktop_main()


def cmd_run(args: argparse.Namespace) -> None:
    storage = Storage(db_path=args.db)
    try:
        batch = run_rules(
            storage,
            folder_id=args.folder_id,
            dry_run=args.dry_run,
            stability_seconds=max(0.0, args.stability_seconds),
            allow_destructive=args.yes,
        )
    except PermissionError as exc:
        console.print(f"[red]Error:[/] {exc} (pass --yes to confirm)")
        sys.exit(2)

    mode = f"[yellow]{t('dry_run', args.lang)}[/]" if batch.dry_run else f"[green]{t('executed', args.lang)}[/]"
    console.print(
        f"{mode} Batch [bold]{batch.batch_id}[/] — Scanned: {batch.total_scanned}, "
        f"Matched: {batch.total_matched}, Executed: {batch.total_executed}, Errors: {batch.total_errors}"
    )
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

    def _on_batch(batch):
        console.print(f"[cyan]Batch {batch.batch_id}[/]: {batch.total_executed} operations executed.")

    watcher = FolderWatcher(
        storage,
        interval_seconds=args.interval,
        stability_seconds=max(0.0, args.stability_seconds),
        allow_destructive=args.yes,
        on_batch=_on_batch,
    )
    console.print(f"[bold green]{t('watcher_start', args.lang, backend=watcher.backend_name, interval=args.interval)}[/]")
    try:
        watcher.start_blocking()
    except KeyboardInterrupt:
        watcher.stop()
        console.print("\n[yellow]Watcher stopped.[/]")


def cmd_undo(args: argparse.Namespace) -> None:
    storage = Storage(db_path=args.db)
    try:
        batch = undo_batch(storage, args.batch_id, force=args.force)
    except (ValueError, PermissionError) as exc:
        console.print(f"[red]Error:[/] {exc}")
        sys.exit(1)

    if batch.state == "reverted":
        console.print(f"[green]{t('reverted', args.lang, batch_id=batch.batch_id)}[/]")
    else:
        console.print(
            f"[red]Warning:[/] Batch {batch.batch_id} ended in state '[bold]{batch.state}[/]' "
            f"(errors/conflicts: {batch.total_errors})."
        )
        for op in batch.operations:
            if op.status in ("conflict", "error"):
                console.print(f"  - [{op.status}] {op.source_path}: {op.message}")
        sys.exit(1)


def cmd_recover(args: argparse.Namespace) -> None:
    storage = Storage(db_path=args.db)
    recovered = recover_interrupted_batches(storage, auto_rollback=True)
    if not recovered:
        console.print(f"[cyan]{t('no_interrupted', args.lang)}[/]")
        return
    issues = [b for b in recovered if b.state != "reverted"]
    if issues:
        console.print(
            f"[yellow]Recovered {len(recovered)} batch(es), {len(issues)} with conflicts or partial state.[/]"
        )
        sys.exit(1)
    console.print(f"[green]{t('recovered', args.lang, count=len(recovered))}[/]")


def cmd_autostart(args: argparse.Namespace) -> None:
    if args.action == "status":
        state = is_autostart_enabled()
        console.print(t("autostart_on" if state else "autostart_off", args.lang))
    elif args.action == "enable":
        set_autostart(True)
        console.print(f"[green]{t('autostart_on', args.lang)}[/]")
    elif args.action == "disable":
        set_autostart(False)
        console.print(f"[yellow]{t('autostart_off', args.lang)}[/]")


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
    try:
        Path(args.output).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        console.print(f"[red]Error:[/] cannot write {args.output}: {exc}")
        sys.exit(2)
    console.print(f"[green]Exported[/] {len(data['folders'])} folders and {len(data['rules'])} rules to {args.output}")


def cmd_import(args: argparse.Namespace) -> None:
    storage = Storage(db_path=args.db)
    try:
        raw = json.loads(Path(args.input).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        console.print(f"[red]Error:[/] cannot read {args.input}: {exc}")
        sys.exit(2)
    if not isinstance(raw, dict):
        console.print("[red]Error:[/] the JSON file must contain an object with 'folders' and 'rules'.")
        sys.exit(2)
    if args.yes:
        raw["confirm_destructive"] = True
    try:
        payload = ImportConfigPayload(**raw)
        validate_import_payload(payload)
    except (ValueError, PermissionError) as exc:
        console.print(f"[red]Error:[/] {exc}")
        sys.exit(2)
    res = storage.import_config(payload.model_dump() if hasattr(payload, "model_dump") else payload.dict())
    console.print(f"[green]Imported[/] {res['folders']} folders and {res['rules']} rules.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="siftflow", description="SiftFlow — Local-first visual file automation")
    parser.add_argument("--db", default=None, help="Custom SQLite database path")
    parser.add_argument("--lang", choices=["es", "en"], default="es", help="CLI language (es/en)")
    parser.add_argument("--version", action="version", version=f"SiftFlow {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ui = sub.add_parser("ui", help="Launch local Web UI")
    p_ui.add_argument("--host", default="127.0.0.1")
    p_ui.add_argument("--port", type=int, default=8765)
    p_ui.set_defaults(func=cmd_ui)

    p_gui = sub.add_parser("gui", help="Launch desktop app window + system tray")
    p_gui.set_defaults(func=cmd_gui)

    p_run = sub.add_parser("run", help="Run automation rules once")
    p_run.add_argument("--folder-id", default=None)
    p_run.add_argument("--dry-run", action="store_true", help="Simulate without modifying files")
    p_run.add_argument("--stability-seconds", type=float, default=DEFAULT_STABILITY_SECONDS)
    p_run.add_argument("--yes", action="store_true", help="Confirm destructive rules (trash/overwrite)")
    p_run.set_defaults(func=cmd_run)

    p_watch = sub.add_parser("watch", help="Watch folders continuously")
    p_watch.add_argument("--interval", type=float, default=1.5)
    p_watch.add_argument("--stability-seconds", type=float, default=DEFAULT_STABILITY_SECONDS)
    p_watch.add_argument("--yes", action="store_true", help="Allow destructive rules during watch")
    p_watch.set_defaults(func=cmd_watch)

    p_undo = sub.add_parser("undo", help="Revert an executed batch")
    p_undo.add_argument("batch_id")
    p_undo.add_argument("--force", action="store_true", help="Force undo despite external changes")
    p_undo.set_defaults(func=cmd_undo)

    p_rec = sub.add_parser("recover", help="Recover or rollback interrupted batches")
    p_rec.set_defaults(func=cmd_recover)

    p_auto = sub.add_parser("autostart", help="Manage OS login autostart")
    p_auto.add_argument("action", choices=["status", "enable", "disable"])
    p_auto.set_defaults(func=cmd_autostart)

    p_presets = sub.add_parser("presets", help="List built-in rule presets")
    p_presets.set_defaults(func=cmd_presets)

    p_exp = sub.add_parser("export", help="Export folders and rules to JSON")
    p_exp.add_argument("output")
    p_exp.set_defaults(func=cmd_export)

    p_imp = sub.add_parser("import", help="Import folders and rules from JSON")
    p_imp.add_argument("input")
    p_imp.add_argument("--yes", action="store_true", help="Confirm destructive rules (trash/overwrite)")
    p_imp.set_defaults(func=cmd_import)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
