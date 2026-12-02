from __future__ import annotations

from .models import Action, ActionType, CollisionPolicy, Condition, ConditionType, MatchMode, Rule

PRESET_CATALOG = [
    {
        "id": "preset_docs_by_year",
        "name": "Organizar PDFs y Documentos por Año/Mes",
        "description": "Mueve automáticamente archivos PDF, DOCX, XLSX y PPTX a subcarpetas Documentos/{year}/{month}.",
        "match_mode": MatchMode.ALL,
        "conditions": [
            Condition(type=ConditionType.ITEM_TYPE, value="file"),
            Condition(type=ConditionType.EXTENSION, value="pdf,docx,doc,xlsx,pptx,txt,md"),
        ],
        "actions": [
            Action(
                type=ActionType.MOVE,
                target="Documentos/{year}/{month}",
                collision=CollisionPolicy.RENAME_COUNTER,
            )
        ],
    },
    {
        "id": "preset_images_media",
        "name": "Clasificar Imágenes y Capturas",
        "description": "Ordena imágenes PNG, JPG, WEBP y SVG en Imágenes/{year}.",
        "match_mode": MatchMode.ALL,
        "conditions": [
            Condition(type=ConditionType.ITEM_TYPE, value="file"),
            Condition(type=ConditionType.EXTENSION, value="png,jpg,jpeg,webp,gif,svg"),
        ],
        "actions": [
            Action(
                type=ActionType.MOVE,
                target="Imágenes/{year}",
                collision=CollisionPolicy.RENAME_COUNTER,
            )
        ],
    },
    {
        "id": "preset_invoices_rename",
        "name": "Renombrar y Archivar Facturas",
        "description": "Detecta PDFs con 'factura' o 'invoice' en el nombre y los archiva en Finanzas/Facturas/{year}.",
        "match_mode": MatchMode.ALL,
        "conditions": [
            Condition(type=ConditionType.EXTENSION, value="pdf"),
            Condition(type=ConditionType.NAME_REGEX, value="(?i)(factura|invoice|recibo|receipt)"),
        ],
        "actions": [
            Action(
                type=ActionType.MOVE,
                target="Finanzas/Facturas/{year}/{year}-{month}-{day}_{stem}.{ext}",
                collision=CollisionPolicy.RENAME_COUNTER,
            )
        ],
    },
    {
        "id": "preset_old_installers",
        "name": "Limpiar Instaladores Antiguos (> 30 días)",
        "description": "Mueve instaladores (.exe, .msi, .deb, .AppImage, .dmg) con más de 30 días a la papelera segura.",
        "match_mode": MatchMode.ALL,
        "conditions": [
            Condition(type=ConditionType.EXTENSION, value="exe,msi,deb,rpm,appimage,dmg,iso"),
            Condition(type=ConditionType.AGE_DAYS_GT, value="30"),
        ],
        "actions": [
            Action(
                type=ActionType.TRASH,
                target="",
                collision=CollisionPolicy.RENAME_COUNTER,
            )
        ],
    },
    {
        "id": "preset_archive_logs",
        "name": "Comprimir Logs Grandes (> 5 MB)",
        "description": "Comprime archivos .log mayores a 5 MB en Archivos/Logs/{year}-{month}.",
        "match_mode": MatchMode.ALL,
        "conditions": [
            Condition(type=ConditionType.EXTENSION, value="log"),
            Condition(type=ConditionType.SIZE_GT_KB, value="5120"),
        ],
        "actions": [
            Action(
                type=ActionType.ARCHIVE_ZIP,
                target="Archivos/Logs/{year}-{month}",
                collision=CollisionPolicy.RENAME_COUNTER,
            )
        ],
    },
]


def build_rule_from_preset(preset_id: str, folder_id: str) -> Rule:
    for p in PRESET_CATALOG:
        if p["id"] == preset_id:
            return Rule(
                name=p["name"],
                description=p["description"],
                folder_id=folder_id,
                match_mode=p["match_mode"],
                conditions=p["conditions"],
                actions=p["actions"],
            )
    raise ValueError(f"Preset '{preset_id}' not found")
