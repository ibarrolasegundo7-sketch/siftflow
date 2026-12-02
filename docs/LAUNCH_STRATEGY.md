# Estrategia de Lanzamiento Gratuito — SiftFlow v1.0.0

> **Nota:** Borradores listos para publicar manualmente cuando el autor lo decida. No se ha realizado ninguna publicación externa.

## 1. Publicación de Lanzamiento para Reddit (`r/opensource`, `r/selfhosted`, `r/linux`, `r/productivity`)
**Título:** `I built SiftFlow (MIT): a free, local-first, cross-platform alternative to Hazel for Linux & Windows with Dry-Run & 1-click Rollback`

**Cuerpo:**
> For years I wanted something like Hazel on Linux and Windows to keep `~/Downloads`, invoices, and screenshots organized automatically — without writing custom cron/bash scripts or paying $42+ for a macOS-only app.
>
> So I built **SiftFlow** (MIT License, Python 3.10+, zero cloud, zero telemetry):
> - **Visual Web UI (`siftflow ui`) + Rich CLI (`siftflow run`, `watch`, `undo`)**
> - **Dry-Run Simulator:** Preview every exact source -> destination path before touching disk.
> - **1-Click Rollback:** Every executed batch is recorded in SQLite so you can revert any mistake.
> - **Collision-safe:** Auto-renames (`file (1).pdf`), skips, or archives to `.zip`.
> - **Built-in Presets & Portable JSON:** Export/import your rules and version them in Git.
>
> Feedback, bug reports, and PRs are super welcome!

## 2. Publicación para X (Twitter)
> Tired of messy `~/Downloads` or paying $42 for macOS-only file automation?
>
> Meet **SiftFlow v1.0** — a 100% local, MIT open-source file & folder rule engine for Linux & Windows.
>
> - Visual Web UI + CLI
> - Dry-Run simulator before moving anything
> - 1-click SQLite Rollback
> - Zero cloud, zero subscriptions
>
> Check it out & star on GitHub! #OpenSource #Linux #Productivity #Python

## 3. Descripción para Product Hunt
- **Tagline:** Local-first visual file automation for Linux & Windows (MIT).
- **Description:** SiftFlow watches your folders and organizes files automatically using visual rules or CLI commands. Unlike cloud automation tools or macOS-only utilities, SiftFlow runs 100% locally on Linux and Windows, simulates every change with Dry-Run, and lets you undo any batch with one click.

## 4. Presentación para Comunidades de Desarrolladores (Hacker News `Show HN`, Dev.to, Lobsters)
**Título:** `Show HN: SiftFlow – Local-first file automation engine with Dry-Run and SQLite rollback`
**Enfoque técnico:** Destacar la arquitectura desacoplada (`siftflow.core` sin estado + SQLite audit log + FastAPI SPA sin build step), compatibilidad POSIX/Windows con `pathlib`, y por qué evitar dependencias cloud/Electron mantiene el consumo de RAM mínimo.

## 5. Estrategia para Conseguir los Primeros 100 Usuarios
1. Publicar GIF/capturas reales del flujo *Dry-Run -> Execute -> Undo* en `r/linux`, `r/windows`, `r/opensource` y `r/productivity`.
2. Incluir 5 plantillas listas para usar (*Facturas*, *Capturas*, *Descargas*, *Instaladores antiguos*, *Logs*) para que el usuario obtenga valor en menos de 60 segundos.
3. Publicar un artículo tutorial práctico en Dev.to: *"How I automated my Downloads folder on Linux & Windows without Bash scripts"*.

## 6. Estrategia para Conseguir Colaboradores y Estrellas en GitHub
1. Etiquetar issues iniciales como `good first issue` (ej. nuevas condiciones EXIF, soporte de idiomas en UI, unit systemd).
2. Mantener CI verde en Linux y Windows desde el día 1 (`.github/workflows/ci.yml`).
3. Añadir sección clara de comparativa y GIF en la parte superior del `README.md` (los repositorios con demo visual inmediata convierten 3x más estrellas).

## 7. Plan de Mantenimiento y Futuras Versiones
- **v1.0.x (Mensual):** Corrección de bugs reportados, mejoras de accesibilidad y compatibilidad Python 3.13.
- **v1.1.0 (Mes 2):** Bandeja del sistema, servicios nativos (`systemd` / Windows Task Scheduler) y metadatos EXIF.
- **v1.2.0 (Mes 4):** Binarios standalone (PyInstaller / AppImage / MSI) y extracción local de texto PDF.
