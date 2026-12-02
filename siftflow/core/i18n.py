from __future__ import annotations

MESSAGES = {
    "es": {
        "dry_run": "SIMULACIÓN (DRY-RUN)",
        "executed": "EJECUTADO",
        "reverted": "Lote {batch_id} revertido correctamente.",
        "recovered": "Se recuperaron {count} lotes interrumpidos.",
        "no_interrupted": "No se encontraron lotes interrumpidos.",
        "watcher_start": "SiftFlow Watcher ({backend}) activo cada {interval}s.",
        "autostart_on": "Inicio automático habilitado.",
        "autostart_off": "Inicio automático deshabilitado.",
    },
    "en": {
        "dry_run": "DRY-RUN SIMULATION",
        "executed": "EXECUTED",
        "reverted": "Batch {batch_id} reverted successfully.",
        "recovered": "Recovered {count} interrupted batch(es).",
        "no_interrupted": "No interrupted batches found.",
        "watcher_start": "SiftFlow Watcher ({backend}) running every {interval}s.",
        "autostart_on": "Autostart enabled.",
        "autostart_off": "Autostart disabled.",
    },
}


def t(key: str, lang: str = "es", **kwargs) -> str:
    loc = lang if lang in MESSAGES else "es"
    tmpl = MESSAGES[loc].get(key, MESSAGES["es"].get(key, key))
    return tmpl.format(**kwargs)
