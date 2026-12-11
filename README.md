<p align="center">
  <img src="siftflow/web/static/logo.svg" alt="Logo de SiftFlow" width="112" />
</p>

<h1 align="center">SiftFlow</h1>
<p align="center"><strong>Organizá tus archivos. Automatizá tus tareas. Mantené el control.</strong></p>
<p align="center">Motor visual de automatización de archivos y carpetas, gratuito, open source y local-first para Linux y Windows.</p>

<p align="center">
  <a href="https://github.com/ibarrolasegundo7-sketch/siftflow/actions/workflows/ci.yml"><img src="https://github.com/ibarrolasegundo7-sketch/siftflow/actions/workflows/ci.yml/badge.svg" alt="GitHub Actions" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licencia-MIT-blue" alt="Licencia MIT" /></a>
  <img src="https://img.shields.io/badge/versi%C3%B3n-1.3.0--beta.5-orange" alt="Versión beta 5" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/plataformas-Linux%20%7C%20Windows-555" alt="Linux y Windows" />
</p>

<p align="center">
  <a href="#instalación">Instalación</a> · <a href="#primeros-pasos">Primeros pasos</a> · <a href="#motor-de-reglas">Reglas</a> · <a href="#referencia-de-la-cli">CLI</a> · <a href="#api-local">API</a> · <a href="#estado-del-proyecto">Estado</a> · <a href="https://github.com/ibarrolasegundo7-sketch/siftflow/issues">Reportar un problema</a>
</p>

> [!WARNING]
> **SiftFlow está en fase beta experimental.** Puede modificar, trasladar, sobrescribir y recuperar archivos. Usalo primero con datos descartables y mantené copias de seguridad independientes. No se garantiza ausencia de pérdida de datos ante todos los fallos de hardware, sistema operativo, sistema de archivos o procesos externos. La compilación y distribución de ejecutables todavía están pendientes de verificación.

![Panel de reglas y carpetas de SiftFlow](docs/screenshots/siftflow-dashboard.png)

*Panel web local con una carpeta de prueba y tres plantillas instaladas.*

## Índice

- [¿Qué es SiftFlow?](#qué-es-siftflow)
- [Características](#características)
- [Cómo funciona](#cómo-funciona)
- [Estado del proyecto](#estado-del-proyecto)
- [Instalación](#instalación)
- [Primeros pasos](#primeros-pasos)
- [Interfaz web](#interfaz-web)
- [Motor de reglas](#motor-de-reglas)
- [Plantillas y destinos](#plantillas-y-destinos)
- [Presets incluidos](#presets-incluidos)
- [Simulación, ejecución y Undo](#simulación-ejecución-y-undo)
- [Vigilancia automática](#vigilancia-automática)
- [Importar y exportar configuraciones](#importar-y-exportar-configuraciones)
- [Referencia de la CLI](#referencia-de-la-cli)
- [API local](#api-local)
- [Arquitectura y tecnologías](#arquitectura-y-tecnologías)
- [Datos locales y seguridad](#datos-locales-y-seguridad)
- [Desarrollo y pruebas](#desarrollo-y-pruebas)
- [Rendimiento](#rendimiento)
- [Compilación y distribución](#compilación-y-distribución)
- [Solución de problemas](#solución-de-problemas)
- [Limitaciones conocidas](#limitaciones-conocidas)
- [Roadmap](#roadmap)
- [Contribuir](#contribuir)
- [Preguntas frecuentes](#preguntas-frecuentes)
- [Documentación adicional](#documentación-adicional)
- [Licencia y créditos](#licencia-y-créditos)

## ¿Qué es SiftFlow?

SiftFlow es una aplicación de automatización del sistema de archivos basada en reglas. En lugar de ordenar manualmente cada documento, fotografía, descarga o archivo de trabajo, el usuario define **dónde buscar**, **qué condiciones deben cumplirse** y **qué acciones ejecutar**.

El motor puede aplicar esas reglas bajo demanda o mientras se vigilan carpetas. Una interfaz web local permite administrar configuraciones y consultar el historial; también existe una aplicación de escritorio y una CLI para integraciones y tareas manuales.

El proyecto está inspirado en el tipo de automatización que ofrecen herramientas como Hazel, pero constituye una implementación propia, con licencia MIT, orientada a Linux y Windows. No requiere comprar una licencia de SiftFlow ni contratar un servicio en la nube.

### ¿Para quién está pensado?

| Perfil | Ejemplo de uso |
| --- | --- |
| Estudiantes | Separar apuntes, PDFs y trabajos prácticos por año y mes. |
| Desarrolladores | Clasificar descargas, archivos de registro y copias de proyectos. |
| Fotógrafos y creadores | Ordenar imágenes, capturas, videos y archivos de trabajo. |
| Profesionales independientes | Clasificar facturas, comprobantes y documentación de clientes. |
| Usuarios domésticos | Mantener una carpeta de descargas organizada sin repetir tareas manuales. |

SiftFlow no es un servicio de sincronización, un antivirus, un buscador semántico ni una solución de backup integral. La automatización se basa en condiciones explícitas, no en inteligencia artificial.

## Características

| Función | Descripción |
| --- | --- |
| Carpetas vigiladas | Varias ubicaciones configurables, con activación y exploración recursiva opcional. |
| Motor de reglas | Condiciones combinables, negación, prioridades y acciones encadenadas. |
| Acciones | Mover, copiar, renombrar, comprimir en ZIP y enviar a papelera interna. |
| Dry-Run | Simulación de las operaciones y de colisiones antes de modificar los archivos observados. |
| Historial | Registro de lotes, operaciones, rutas, resultados, errores y conflictos en SQLite. |
| Undo | Intento de reversión de operaciones registradas, con comprobaciones de integridad. |
| Backups de sobrescritura | Copias verificadas de destinos existentes antes de sustituirlos. |
| Recuperación | Revisión de operaciones interrumpidas y restauración conservadora cuando es posible. |
| Cuarentena | Conservación de copias o ZIP modificados al intentar un Undo forzado. |
| Vigilancia | Watchdog para detectar cambios y alternativa por sondeo. |
| Estabilidad de archivos | Comprobación agrupada de tamaño y fecha de modificación para reducir operaciones sobre archivos en escritura. |
| Seguridad de rutas | Validación de rutas, destinos autorizados y enlaces simbólicos/junctions. |
| Importación/exportación | Configuraciones de carpetas y reglas en JSON. |
| Interfaz web local | Panel, carpetas, reglas, presets, historial, simulación y ejecución. |
| Escritorio | Lanzador con pywebview o navegador, bandeja opcional e inicio automático. |
| CLI y API | Automatización mediante terminal o solicitudes HTTP locales. |
| Idiomas | Español e inglés en componentes de la interfaz y la CLI. |
| Local-first | El motor y sus datos operan en el equipo del usuario. |

## Cómo funciona

Una regla puede expresarse así:

> En la carpeta Descargas, si un archivo tiene extensión PDF, moverlo a `Documentos/{year}/{month}`. Si ya existe un archivo con el mismo nombre, conservar ambos mediante un sufijo numérico.

Antes:

```text
Descargas/
├── factura.pdf
├── apuntes.pdf
├── foto.jpg
├── captura.png
└── video.mp4
```

Después de ejecutar una regla para PDFs y otra para imágenes, suponiendo que los archivos tienen fecha de modificación de diciembre de 2026:

```text
Descargas/
├── Documentos/
│   └── 2026/
│       └── 12/
│           ├── factura.pdf
│           └── apuntes.pdf
├── Imágenes/
│   └── 2026/
│       ├── foto.jpg
│       └── captura.png
└── video.mp4
```

El video permanece en su ubicación porque no coincide con las reglas del ejemplo.

```mermaid
flowchart TD
    A[Carpeta configurada] --> B[Validar rutas y explorar archivos]
    B --> C[Evaluar condiciones y prioridades]
    C --> D[Resolver acción, destino y colisiones]
    D --> E{Modo de ejecución}
    E -->|Dry-Run| F[Registrar plan simulado]
    E -->|Real| G[Comprobar autorización e integridad]
    G --> H[Registrar operación pendiente]
    H --> I[Crear backup si corresponde]
    I --> J[Ejecutar operación]
    J --> K[Guardar resultado e historial]
    K --> L[Undo o recuperación cuando proceda]
```

El diagrama resume el flujo general. No representa una garantía de que cada operación sea atómica ni de que todas las interrupciones puedan revertirse automáticamente.

## Estado del proyecto

**Versión de referencia:** `1.3.0-beta.5` (versión Python: `1.3.0b5`).  
**Commit de referencia:** [`e8d7082`](https://github.com/ibarrolasegundo7-sketch/siftflow/commit/e8d7082c0f15cb574925f47230574aef9df8948a).  
**Fecha del estado documentado:** 2 de diciembre de 2026.

> **Actualización posterior al commit de referencia:** se corrigieron bugs de plantillas, validación, cabecera Host IPv6 y manejo de errores de la CLI, y se rediseñó la interfaz web (ver [CHANGELOG](CHANGELOG.md#sin-publicar)). En local, la suite tiene 94 pruebas aprobadas y `ruff check .` no reporta hallazgos con la configuración de `pyproject.toml`. Los datos de la tabla corresponden al commit de referencia y al CI de esa fecha.

| Verificación | Resultado del commit de referencia |
| --- | --- |
| Pruebas funcionales y adversariales | 75 de 75 aprobadas en el trabajo de Ubuntu/Python 3.11. |
| Matriz de CI | 5 de 6 trabajos aprobados; el restante falla por Ruff. |
| Cobertura medida en CI | 70% según el resumen de Coverage. |
| Ruff | 66 hallazgos pendientes. |
| Bandit (`-ll`) | Sin hallazgos en el análisis ejecutado. |
| `pip-audit` | Sin vulnerabilidades conocidas detectadas en la resolución auditada. |
| Ejecutables e instaladores | Scripts/workflow disponibles; compilación y arranque no verificados. |
| GitHub Releases | Sin releases disponibles en la comprobación de referencia. |
| Madurez | Beta experimental; no apta para afirmar seguridad de producción. |

Fuentes: [ejecución CI](https://github.com/ibarrolasegundo7-sketch/siftflow/actions/runs/46979359577), [trabajo de auditoría](https://github.com/ibarrolasegundo7-sketch/siftflow/actions/runs/46979359577/job/143815750548), [TEST_REPORT.md](TEST_REPORT.md) y [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md).

La cobertura publicada en `TEST_REPORT.md` se obtuvo mediante una metodología diferente y es 59,1% general. Ambos valores deben interpretarse según sus herramientas y alcance. Un CI verde, una cobertura alta o un análisis de dependencias sin hallazgos no constituyen una certificación de seguridad.

## Instalación

### Requisitos

- Linux o Windows con Python 3.10 o posterior; la matriz de CI comprende Python 3.10, 3.11 y 3.12.
- Git para clonar el repositorio, `pip` y soporte para entornos virtuales de Python.
- Un navegador moderno para la interfaz web.
- Para el modo escritorio, un backend gráfico compatible con pywebview y las dependencias de bandeja que correspondan al sistema.
- Permisos de acceso a las carpetas seleccionadas y espacio suficiente para copias, backups, archivos temporales y ZIP.

No se requiere acceso de administrador para la instalación desde código fuente en un entorno virtual. No ejecutes el motor como root o administrador para evitar ampliar innecesariamente su alcance.

### Linux (incluido Arch Linux y derivados)

Instalación desde código fuente:

```bash
git clone https://github.com/ibarrolasegundo7-sketch/siftflow.git
cd siftflow
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -e .
siftflow --version
siftflow ui --host 127.0.0.1 --port 8765
```

Abrí <http://127.0.0.1:8765> en el navegador. Para instalar las dependencias opcionales de escritorio dentro del mismo entorno:

```bash
python -m pip install -e '.[desktop]'
siftflow-gui
```

En distribuciones donde `python3 -m venv` no está disponible, instalá el paquete de soporte de entornos virtuales correspondiente. La compatibilidad específica con cada distribución, compositor Wayland y entorno de escritorio aún necesita verificarse; el modo web es la alternativa más simple si falla el escritorio.

### Windows (PowerShell)

```powershell
git clone https://github.com/ibarrolasegundo7-sketch/siftflow.git
Set-Location siftflow
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\siftflow.exe --version
.\.venv\Scripts\siftflow.exe ui --host 127.0.0.1 --port 8765
```

Si no tenés Python 3.11, elegí una versión instalada y compatible. No hace falta modificar la política de ejecución de PowerShell para utilizar directamente los comandos del entorno virtual.

Modo escritorio opcional:

```powershell
.\.venv\Scripts\python.exe -m pip install -e '.[desktop]'
.\.venv\Scripts\siftflow-gui.exe
```

> [!NOTE]
> `siftflow ui` abre un servidor para administrar y ejecutar reglas manualmente; no inicia por sí solo el servicio de vigilancia. `siftflow gui` y `siftflow-gui` lanzan el modo escritorio, que intenta recuperar lotes interrumpidos al iniciar y arranca la vigilancia. Para explorar el programa por primera vez, preferí el modo web sin vigilancia automática.

### Descargas precompiladas

La página de [GitHub Releases](https://github.com/ibarrolasegundo7-sketch/siftflow/releases) será el punto de distribución de los binarios publicados. En la versión documentada todavía no hay binarios disponibles. No descargues supuestas versiones desde sitios no oficiales ni interpretes los scripts de empaquetado como una compilación exitosa.

### Actualizar desde código fuente

Detené el servidor, el watcher y el escritorio. Respaldá primero tus datos reales y la carpeta de datos de SiftFlow. Revisá las notas de la versión y luego, desde un clon limpio:

```bash
git pull --ff-only
python -m pip install -r requirements.txt
python -m pip install -e .
siftflow --version
```

No borres la base de datos anterior para resolver una migración sin conservar una copia. Los registros históricos sin evidencia suficiente de identidad pueden quedar como conflictos y requerir recuperación manual.

## Primeros pasos

### Tutorial visual (sin archivos personales)

1. Creá una carpeta descartable llamada `SiftFlow-Prueba`, fuera de directorios del sistema y de proyectos importantes.
2. Dentro de ella, creá `factura.pdf`, `apuntes.pdf` y `foto.jpg` como archivos de ejemplo. El motor verifica la extensión para esta regla, por lo que pueden contener texto ficticio.
3. Iniciá `siftflow ui` y abrí `http://127.0.0.1:8765`. Los tres pasos de la parte superior del panel te guían hasta completar la primera ejecución.
4. Pulsá **+ Carpeta** y escribí la ruta absoluta de `SiftFlow-Prueba`. Dejá sin marcar «Incluir subcarpetas».
5. Pulsá **+ Nueva regla**. En **Si…**, elegí la condición «Extensión» con valor `pdf`.
6. En **Entonces…**, elegí «Mover a», destino `Documentos` y «Si existe: conservar ambos».
7. Pulsá **Simular** y verificá en la tabla que solo se planifiquen dos movimientos.
8. Si la vista previa es correcta, pulsá **Ejecutar ahora** y confirmá en el diálogo. Revisá el historial y los archivos en el explorador.
9. En **Historial y Undo**, pulsá **Deshacer** sobre el lote. Comprobá que ambos PDFs vuelvan a su carpeta inicial.

No actives sobrescritura, papelera ni vigilancia permanente hasta entender los resultados y las limitaciones.

## Interfaz web

`siftflow ui` abre un panel local (solo `127.0.0.1`) protegido con un token que se inyecta automáticamente en la página. Está disponible en español e inglés.

| Sección | Qué permite hacer |
| --- | --- |
| **Reglas y carpetas** | Agregar, editar, activar/desactivar y eliminar carpetas y reglas; buscar reglas. Cada regla se muestra en lenguaje natural (`SI … ENTONCES …`) y las destructivas se marcan con ⚠. |
| **Editor de reglas** | Varias condiciones (con modo TODAS/ALGUNA y negación «NO»), varias acciones encadenadas, política de colisión por acción, y opciones avanzadas de prioridad, «detener tras coincidir» y activación. Los campos muestran ejemplos según el tipo elegido. |
| **Simulador** | Dry-Run sobre todas las carpetas o una en particular, con tabla de origen, destino proyectado y estado. |
| **Plantillas** | Muestra qué hace cada preset (condiciones y acciones) y lo instala en la carpeta elegida. |
| **Historial y Undo** | Lotes reales y simulados (filtrables), con detalle desplegable de cada operación y botón **Deshacer**. |
| **Barra lateral** | Idioma, inicio automático, exportar/importar JSON. |

Toda acción que modifica archivos o configuración (ejecutar, eliminar, deshacer, importar) pide confirmación; si hay reglas de papelera o sobrescritura, el diálogo las enumera. Los diálogos se cierran con `Esc` o haciendo clic fuera. Los mensajes de error de la API se muestran como notificaciones.

![Simulador de SiftFlow](docs/screenshots/siftflow-simulator.png)

### Tutorial reproducible con CLI (Linux o Windows)

El siguiente script Python crea una carpeta temporal y una configuración independiente. Guardalo como `demo_siftflow.py` fuera del código del paquete, con el entorno virtual activo. No utiliza tus carpetas reales.

```python
import json
import subprocess
import sys
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory(prefix="siftflow-demo-") as tmp:
    root = Path(tmp)
    inbox = root / "entrada"
    inbox.mkdir()
    (inbox / "factura.pdf").write_text("Factura ficticia", encoding="utf-8")
    (inbox / "apuntes.pdf").write_text("Apuntes ficticios", encoding="utf-8")
    (inbox / "foto.jpg").write_text("Ejemplo ficticio", encoding="utf-8")

    config = {
        "version": "1.3.0-beta.5",
        "folders": [{
            "id": "demo_inbox", "name": "Entrada de prueba",
            "path": str(inbox), "recursive": False,
            "enabled": True, "allowed_targets": []
        }],
        "rules": [{
            "id": "demo_pdf", "name": "Organizar PDF",
            "folder_id": "demo_inbox", "enabled": True,
            "match_mode": "all", "priority": 100,
            "stop_on_match": True,
            "conditions": [{"type": "extension", "value": "pdf"}],
            "actions": [{
                "type": "move", "target": "Documentos",
                "collision": "rename_counter"
            }]
        }]
    }
    config_path = root / "reglas.json"
    config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    cli = [sys.executable, "-m", "siftflow.cli", "--db", str(root / "demo.db")]
    subprocess.run(cli + ["import", str(config_path)], check=True)
    subprocess.run(cli + ["run", "--dry-run"], check=True)
    input("Revisá la simulación y presioná Enter para ejecutar en la carpeta temporal...")
    subprocess.run(cli + ["run"], check=True)
    print("Archivos resultantes:")
    for p in sorted(inbox.rglob("*")):
        print(p.relative_to(inbox))
    input("Presioná Enter para cerrar y eliminar la demostración temporal...")
```

Ejecutalo con `python demo_siftflow.py`. Este ejemplo crea archivos de texto con extensiones ficticias, no PDFs ni imágenes reales. Al terminar, Python limpia la carpeta temporal. Para probar Undo manualmente antes de cerrar, anotá el ID `bat_...` devuelto por la ejecución y utilizá `siftflow --db <ruta-temporal>/demo.db undo <batch_id>` desde otra terminal. La opción `--db` separa la base de datos, no necesariamente todas las ubicaciones internas de backups y papelera; por eso el ejemplo evita sobrescrituras y papelera.

## Motor de reglas

### Modelo de carpeta vigilada

| Campo | Significado | Predeterminado |
| --- | --- | --- |
| `id` | Identificador de la carpeta. | Generado si se omite. |
| `name` | Nombre visible. | Requerido. |
| `path` | Ruta de la carpeta. Preferí rutas absolutas. | Requerido. |
| `enabled` | Habilitar procesamiento. | `true` |
| `recursive` | Explorar subcarpetas. | `false` |
| `allowed_targets` | Raíces adicionales autorizadas para destinos absolutos externos. | `[]` |
| `created_at` | Fecha de creación del registro. | UTC actual |

Con `allowed_targets: []`, la beta 5 rechaza destinos externos a la carpeta vigilada, salvo la papelera interna prevista por el motor. Para copiar o mover a otro disco, declaralo explícitamente como destino autorizado, preferentemente mediante JSON o API si la interfaz gráfica no muestra ese campo. Los destinos relativos no deben escapar de la raíz vigilada.

### Modelo de regla

| Campo | Descripción |
| --- | --- |
| `id`, `name`, `description` | Identificación y descripción. |
| `folder_id` | ID de la carpeta a la que pertenece. |
| `enabled` | Activa o desactiva la regla. |
| `match_mode` | `all` exige todas las condiciones; `any` exige al menos una. |
| `conditions` | Lista de condiciones. Una lista vacía no coincide con los archivos. |
| `actions` | Lista de acciones a ejecutar en orden. |
| `priority` | Valor numérico; los valores menores tienen precedencia. Por defecto, 100. |
| `stop_on_match` | Si es `true`, evita continuar con reglas de menor precedencia para ese elemento después de una coincidencia. |
| `created_at` | Fecha de creación. |

Las reglas se ordenan por prioridad, fecha de creación e ID. El motor admite varias condiciones y acciones; la interfaz visual de esta beta puede exponer solo una parte de esa capacidad. Usá JSON o API para expresar configuraciones más complejas.

### Condiciones disponibles

| Identificador | Qué comprueba | Ejemplo de `value` |
| --- | --- | --- |
| `extension` | Extensión del archivo, sin distinguir mayúsculas y con o sin punto inicial. Admite valores separados por comas y extensiones compuestas. | `pdf,docx,tar.gz` |
| `name_contains` | Subcadena en el nombre, sin distinguir mayúsculas. | `factura` |
| `name_regex` | Expresión regular de Python sobre el nombre. | `(?i)^factura_.*\.pdf$` |
| `size_gt_kb` | Tamaño mayor que el umbral, en unidades de 1024 bytes. | `5120` |
| `size_lt_kb` | Tamaño menor que el umbral. | `1024` |
| `age_days_gt` | Antigüedad según fecha de modificación, en días. | `30` |
| `content_contains` | Subcadena del contenido leído como UTF-8, ignorando errores de decodificación. | `presupuesto` |
| `item_type` | Tipo de elemento: archivo o directorio. | `file` / `dir` |

Todas las condiciones admiten `negate: true` para invertir su resultado. El valor de una condición no puede estar vacío (un `name_contains` vacío coincidiría con todos los archivos), y los nombres de reglas y carpetas son obligatorios: la API responde 422 en esos casos. Los límites de tamaño son estrictos (`>` o `<`, no inclusivos). Los valores son cadenas, incluso los numéricos. El análisis de contenido está limitado a 2 MiB por archivo; no incluye OCR, extracción de texto de PDFs ni interpretación de documentos Office. Una condición negada invierte también un resultado falso debido a que el archivo no pudo analizarse, por lo que conviene usar reglas conservadoras.

Ejemplo de combinación:

```json
{
  "match_mode": "all",
  "conditions": [
    {"type": "item_type", "value": "file"},
    {"type": "extension", "value": "pdf"},
    {"type": "name_contains", "value": "factura"},
    {"type": "name_contains", "value": "borrador", "negate": true}
  ]
}
```

El fragmento coincide con PDFs cuyo nombre contiene `factura` pero no `borrador`.

### Acciones disponibles

| Acción | Efecto | Ejemplo de destino |
| --- | --- | --- |
| `move` | Traslada el archivo o directorio. | `Documentos/{year}` |
| `copy` | Crea una copia y conserva el origen. | `Copias/{year}/{month}` |
| `rename` | Cambia el nombre en la carpeta actual. | `{year}-{month}-{day}_{stem}.{ext}` |
| `archive_zip` | Crea un ZIP y conserva el origen. | `Archivos/Logs` |
| `trash` | Mueve a la papelera interna de SiftFlow. Requiere autorización. | `""` |

El campo `target` admite plantillas. En `rename` debe ser solo un nombre, sin separadores de ruta. En `archive_zip`, un destino terminado en `.zip` es un nombre de archivo; de otro modo se crea un ZIP con el nombre base del origen dentro de la carpeta indicada. Para mover/copiar a una carpeta, preferí nombres de directorio sin extensión o un directorio existente. El planificador puede interpretar un destino con extensión que no existe como un nombre de archivo.

### Políticas de colisión

Cuando el destino ya existe:

| Política | Resultado esperado |
| --- | --- |
| `rename_counter` | Busca un nombre libre, como `factura (1).pdf`, `factura (2).pdf`. Predeterminado. |
| `skip` | Omite la operación y conserva ambos elementos en sus ubicaciones. |
| `overwrite` | Intenta crear y verificar un backup del destino existente antes de sustituirlo. Requiere autorización explícita. |

`rename_counter` es la opción recomendada para empezar. No confundas `overwrite` con una copia incremental ni con una estrategia de versionado indefinido.

## Plantillas y destinos

Las plantillas se expanden al calcular el destino o el nuevo nombre del elemento.

| Variable | Valor |
| --- | --- |
| `{year}` | Año de la última modificación, en cuatro dígitos. |
| `{month}` | Mes de modificación, dos dígitos. |
| `{day}` | Día de modificación, dos dígitos. |
| `{stem}` | Nombre base sin extensión final. |
| `{ext}` | Extensión final sin punto. |
| `{name}` | Nombre completo. |
| `{parent}` | Nombre de la carpeta contenedora. |
| `{size_kb}` | Tamaño entero en unidades de 1024 bytes (0 para directorios). |

Las variables se reemplazan en una sola pasada: si un archivo se llama literalmente `{name}.txt`, ese texto no vuelve a expandirse. Las llaves que no corresponden a una variable conocida se conservan tal cual.

La fecha procede de `mtime` y se interpreta en la zona horaria local. No representa necesariamente la fecha de creación, la fecha EXIF de una foto ni una fecha extraída del contenido. Si no se pueden leer metadatos, ciertas rutas de planificación utilizan valores de respaldo.

Ejemplos:

```text
Documentos/{year}/{month}
Fotos/{year}/{month}/{day}
Finanzas/Facturas/{year}/{year}-{month}-{day}_{stem}.{ext}
Copias/{parent}/{name}
Logs/{year}-{month}
```

No uses `..` para escapar de una carpeta vigilada. Para un destino externo absoluto, configurá la raíz permitida en `allowed_targets`. Los enlaces simbólicos, junctions y directorios protegidos pueden ser rechazados.

## Presets incluidos

| ID | Descripción |
| --- | --- |
| `preset_docs_by_year` | Mueve PDF, DOCX, DOC, XLSX, PPTX, TXT y MD a `Documentos/{year}/{month}`. |
| `preset_images_media` | Clasifica PNG, JPG, JPEG, WEBP, GIF y SVG en `Imágenes/{year}`. |
| `preset_invoices_rename` | Detecta PDFs con nombres de facturas o recibos y los archiva con fecha. |
| `preset_old_installers` | Envía instaladores de más de 30 días a la papelera interna. Es destructivo y requiere autorización. |
| `preset_archive_logs` | Comprime archivos `.log` de más de 5120 KiB en `Archivos/Logs/{year}-{month}`. |

Los presets son reglas editables, no funciones mágicas: revisá sus condiciones y rutas antes de instalarlos. Listalos con `siftflow presets`; podés aplicarlos desde la interfaz o la API.

## Simulación, ejecución y Undo

### Dry-Run

La simulación calcula qué elementos coinciden, qué destinos se elegirían, qué colisiones se resolverían y qué acciones se omitirían. Mantiene una representación virtual de rutas ocupadas y liberadas, y registra un lote con estado `simulated`.

```bash
siftflow run --dry-run
```

Dry-Run no modifica los archivos observados, pero puede crear/actualizar la base de datos y el historial interno. Es una vista previa, no una reserva de rutas ni una garantía de que el sistema de archivos permanezca igual durante la ejecución real.

### Ejecución real

```bash
siftflow run
```

Este comando **sí modifica archivos**. El comportamiento predeterminado de la CLI es ejecución real, mientras que el cuerpo de la API utiliza `dry_run: true` por defecto.

El motor rechaza reglas con papelera o sobrescritura cuando no existe autorización. Si entendés los efectos de esas reglas, `siftflow run --yes` las autoriza para esa ejecución. No lo uses por rutina ni con configuraciones sin revisar.

### Historial de operaciones

Cada ejecución tiene un identificador `bat_...`, una fecha, contadores de elementos explorados, coincidencias, acciones ejecutadas y errores. Un mismo archivo puede generar más de una operación si tiene acciones encadenadas; por eso el contador de operaciones no equivale necesariamente a archivos únicos.

| Estado del lote | Interpretación |
| --- | --- |
| `simulated` | Vista previa sin ejecutar acciones sobre los archivos observados. |
| `in_progress` | Ejecución en curso o sin finalizar. |
| `completed` | El motor terminó de recorrer el lote; puede contener errores. |
| `interrupted` | Ejecución interrumpida. |
| `restoring` | Reversión en curso. |
| `reverted` | Reversión marcada como completa por el motor. |
| `partially_reverted` | Reversión parcial con errores. |
| `conflict` | Estado ambiguo o conflicto que requiere revisión. |

Revisá siempre los estados individuales y el contador de errores. `completed` no significa que todas las operaciones hayan tenido éxito.

### Deshacer y recuperar

```bash
siftflow undo <batch_id>
siftflow recover
```

Undo recorre las operaciones en orden inverso. Intenta restaurar movimientos y nombres, retirar copias o ZIP verificables y recuperar backups cuando corresponde. Si encuentra cambios externos, archivos faltantes o evidencia insuficiente, puede conservar los datos y señalar un conflicto.

La opción `undo --force` existe en CLI, pero no se recomienda para uso habitual. La beta 5 incorpora cuarentena para copias/ZIP modificados y mantiene la protección contra eliminación de la única versión conocida. El modo forzado tiene otras implicancias sobre la verificación; primero conservá copias independientes y revisá la situación manualmente.

`recover` intenta revertir lotes interrumpidos conocidos. No restaura automáticamente cualquier archivo eliminado fuera de SiftFlow ni equivale a una herramienta de recuperación de disco.

## Vigilancia automática

Watchdog permite reaccionar a eventos del sistema de archivos. El watcher también dispone de un backend de sondeo cuando Watchdog no está disponible.

```bash
siftflow watch --interval 1.5 --stability-seconds 0.25
```

- `--interval` controla el intervalo de supervisión/sincronización o sondeo, no necesariamente la latencia de todos los eventos.
- `--stability-seconds` define el intervalo de comprobación agrupada de tamaño y modificación. El valor predeterminado es 0,25 segundos.
- Las reglas se ejecutan realmente cuando la vigilancia está activa. `Ctrl+C` solicita el cierre desde la terminal.
- El watcher aplica debounce, sincroniza carpetas y filtra ciertos eventos propios para reducir bucles. No garantiza que se detecten todos los cambios bajo cualquier carga.
- La estabilidad por tamaño/fecha no asegura que un archivo haya terminado de descargarse. Excluí archivos `.part`, `.crdownload`, temporales y otros formatos en uso mediante condiciones adecuadas.

`watch --yes` permite papelera/sobrescritura durante la sesión de vigilancia. Usalo solo después de revisar todas las reglas, ya que puede habilitar acciones continuas sin confirmaciones individuales. El escritorio inicia vigilancia sin habilitar esas acciones destructivas por defecto.

### Inicio automático

```bash
siftflow autostart status
siftflow autostart enable
siftflow autostart disable
```

El inicio automático se integra con mecanismos de sesión del sistema operativo. El soporte efectivo del escritorio y la bandeja depende del entorno gráfico. Activarlo no es necesario para probar ni para ejecutar reglas manualmente.

## Importar y exportar configuraciones

```bash
siftflow export reglas.json
siftflow import reglas.json
```

El archivo exportado contiene carpetas, reglas y versión. **No contiene una copia de tus archivos personales, backups ni todo el historial de operaciones.** Los IDs existentes pueden actualizar registros. Revisá rutas, acciones, prioridades y destinos permitidos antes de importar configuraciones de terceros.

Ejemplo de configuración más avanzada (reemplazá la ruta absoluta por una carpeta de prueba existente):

```json
{
  "version": "1.3.0-beta.5",
  "confirm_destructive": false,
  "folders": [
    {
      "id": "entrada_01",
      "name": "Entrada",
      "path": "/home/usuario/SiftFlow-Prueba",
      "recursive": false,
      "enabled": true,
      "allowed_targets": []
    }
  ],
  "rules": [
    {
      "id": "facturas_01",
      "name": "Clasificar facturas",
      "folder_id": "entrada_01",
      "priority": 10,
      "stop_on_match": true,
      "enabled": true,
      "match_mode": "all",
      "conditions": [
        {"type": "extension", "value": "pdf"},
        {"type": "name_regex", "value": "(?i)(factura|invoice|recibo)"}
      ],
      "actions": [
        {"type": "move", "target": "Finanzas/{year}/{month}", "collision": "rename_counter"}
      ]
    },
    {
      "id": "docs_02",
      "name": "Otros documentos",
      "folder_id": "entrada_01",
      "priority": 100,
      "stop_on_match": true,
      "match_mode": "all",
      "conditions": [{"type": "extension", "value": "pdf,docx,txt,md"}],
      "actions": [{"type": "move", "target": "Documentos/{year}", "collision": "rename_counter"}]
    }
  ]
}
```

Para Windows, expresá las barras invertidas correctamente en JSON, por ejemplo `C:\\Users\\Usuario\\SiftFlow-Prueba`. Si una configuración contiene papelera o sobrescritura, el importador exige confirmación (`--yes` en CLI o el campo correspondiente en el payload); no confundas la autorización de importar una regla con la autorización para ejecutarla.

## Referencia de la CLI

![Captura de referencia de la terminal de SiftFlow](docs/screenshots/siftflow-cli.png)

| Comando | Descripción |
| --- | --- |
| `siftflow --help` | Ayuda general. |
| `siftflow --version` | Versión de la aplicación. |
| `siftflow ui --port 8765` | Servidor web local. |
| `siftflow gui` | Lanzador del escritorio (equivalente a `siftflow-gui`). |
| `siftflow presets` | Listar presets. |
| `siftflow run --dry-run` | Simular las reglas. |
| `siftflow run` | Ejecutar reglas reales no destructivas según la clasificación del motor. |
| `siftflow run --folder-id ID --dry-run` | Simular una carpeta concreta. |
| `siftflow run --yes` | Autorizar papelera y sobrescritura para una ejecución real. |
| `siftflow watch` | Vigilar carpetas y ejecutar reglas. |
| `siftflow watch --interval 2` | Ajustar intervalo de vigilancia. |
| `siftflow undo ID` | Intentar revertir un lote. |
| `siftflow recover` | Intentar recuperar lotes interrumpidos. |
| `siftflow export archivo.json` | Exportar carpetas y reglas. |
| `siftflow import archivo.json` | Importar configuración. |
| `siftflow autostart status` | Consultar inicio automático. |
| `siftflow autostart enable` | Activar inicio automático. |
| `siftflow autostart disable` | Desactivar inicio automático. |

Opciones globales, ubicadas **antes** del subcomando:

```bash
siftflow --lang en presets
siftflow --db ./prueba.db run --dry-run
```

`--db` cambia la base de datos usada por los comandos que aceptan esa configuración; el lanzador de escritorio utiliza su configuración predeterminada. `--lang` admite `es` o `en`. Para ver los argumentos de un subcomando, usá `siftflow run --help` o el equivalente. Si el script instalado no aparece en `PATH`, podés utilizar `python -m siftflow.cli` con el entorno virtual activo.

## API local

FastAPI expone una API REST destinada al mismo equipo. El servidor se vincula por defecto a `127.0.0.1:8765` y la documentación interactiva está disponible en <http://127.0.0.1:8765/docs> mientras se encuentra en ejecución.

### Autenticación

Los endpoints de administración requieren `X-SiftFlow-Token` o `Authorization: Bearer <token>`. El token se genera localmente y se guarda en `~/.siftflow/api.token` por defecto. Si se especifica una base de datos propia, el archivo de token se ubica junto a ella. También se admite la variable de entorno `SIFTFLOW_API_TOKEN`.

No compartas el token ni publiques el servidor en Internet. Evitá exponer el puerto mediante túneles, contenedores con puertos públicos o enlaces de red. Las comprobaciones de Host, Origin y Referer no sustituyen una autenticación multiusuario ni una configuración segura de red.

### Endpoints

| Método | Ruta | Función |
| --- | --- | --- |
| GET | `/api/health` | Estado y versión (sin token). |
| GET | `/api/stats` | Métricas de carpetas, reglas, lotes e interrupciones. |
| GET | `/api/folders` | Listar carpetas. |
| POST | `/api/folders` | Crear o actualizar carpeta. |
| DELETE | `/api/folders/{folder_id}` | Eliminar registro de carpeta. |
| GET | `/api/rules` | Listar reglas; admite `folder_id` como filtro. |
| POST | `/api/rules` | Crear o actualizar regla. |
| DELETE | `/api/rules/{rule_id}` | Eliminar registro de regla. |
| POST | `/api/execute` | Simular o ejecutar reglas. |
| GET | `/api/history` | Consultar historial; admite `limit` (30 por defecto). |
| POST | `/api/undo/{batch_id}` | Intentar revertir un lote. |
| POST | `/api/recovery` | Intentar recuperar lotes interrumpidos. |
| GET | `/api/presets` | Consultar presets. |
| POST | `/api/presets/install` | Crear una regla desde un preset. |
| GET | `/api/system/autostart` | Estado de inicio automático. |
| POST | `/api/system/autostart` | Cambiar inicio automático. |
| GET | `/api/export` | Exportar configuración. |
| POST | `/api/import` | Importar configuración. |
| GET | `/` | Interfaz HTML local. |

### Ejemplos de API (Bash)

Con el servidor local iniciado:

```bash
curl http://127.0.0.1:8765/api/health
```

Respuesta esperada para esta versión:

```json
{"status":"ok","version":"1.3.0-beta.5","app":"SiftFlow"}
```

Consulta protegida (ajustá la ruta si usás otra base de datos):

```bash
TOKEN=$(cat "$HOME/.siftflow/api.token")
curl -H "X-SiftFlow-Token: $TOKEN" http://127.0.0.1:8765/api/folders
```

Simulación mediante HTTP:

```bash
curl -X POST http://127.0.0.1:8765/api/execute \
  -H "X-SiftFlow-Token: $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"dry_run":true,"stability_seconds":0.25,"allow_destructive":false}'
```

El payload acepta `folder_id` opcional. La respuesta incluye información del lote y de sus operaciones. Para ejecutar realmente, `dry_run` tendría que ser `false`; no lo cambies sin revisar el plan. Al finalizar, `unset TOKEN` evita dejar esa variable en la sesión. No habilites el modo destructivo para probar la API.

### Integración desde Python

```python
import json
from urllib.request import Request, urlopen
from pathlib import Path

token = (Path.home() / ".siftflow" / "api.token").read_text().strip()
request = Request(
    "http://127.0.0.1:8765/api/execute",
    data=json.dumps({"dry_run": True, "allow_destructive": False}).encode(),
    headers={"Content-Type": "application/json", "X-SiftFlow-Token": token},
    method="POST",
)
with urlopen(request, timeout=30) as response:
    batch = json.load(response)
print(batch["batch_id"], batch["total_matched"], batch["state"])
```

Este ejemplo usa únicamente la biblioteca estándar de Python. La API puede responder con 400 por reglas/rutas inválidas, 401 por autenticación, 403 por comprobaciones de origen/host, 404 por recursos inexistentes o 422 por payload inválido. Revisá además el estado de los lotes: una respuesta HTTP exitosa no implica que todas las operaciones de archivos hayan sido exitosas.

## Arquitectura y tecnologías

```mermaid
flowchart LR
    CLI[CLI / Rich] --> Engine
    Desktop[Escritorio / pywebview] --> API[FastAPI / Uvicorn]
    Web[HTML CSS JavaScript] --> API
    API --> Engine[Executor / motor]
    Watcher[Watchdog / polling] --> Engine
    Engine --> Matcher[Matcher y planner]
    Engine --> Auth[Autorización y validación]
    Engine --> Integrity[Integridad SHA-256]
    Engine --> FS[Operaciones de archivos y backups]
    Engine --> DB[(SQLite)]
    API --> DB
    Recovery[Recovery / Undo] --> DB
    Recovery --> FS
```

| Tecnología | Uso |
| --- | --- |
| Python | Motor, CLI y componentes de escritorio. |
| FastAPI + Uvicorn | API y servidor HTTP local. |
| Pydantic | Validación de estructuras, enums y modelos. |
| SQLite | Configuraciones, historial, operaciones y migraciones. |
| Watchdog | Eventos del sistema de archivos. |
| Rich | Tablas y presentación de la CLI. |
| HTML, CSS y JavaScript | Interfaz del panel web. |
| pywebview, pystray, Pillow | Ventana, bandeja y recursos gráficos. |
| `hashlib`, `pathlib`, `shutil`, `zipfile` | Integridad y operaciones de archivos. |
| unittest, Coverage, Ruff, Bandit, pip-audit | Pruebas y controles de calidad y seguridad. |
| GitHub Actions | CI y workflows de distribución. |
| PyInstaller, Inno Setup, AppImage y dpkg | Empaquetado previsto. |

### Estructura del repositorio

```text
siftflow/
├── .github/workflows/          # CI y distribución
├── siftflow/
│   ├── __init__.py             # Nombre y versión
│   ├── cli.py                  # Comandos de terminal
│   ├── desktop.py              # Servidor local, ventana y watcher
│   ├── autostart.py            # Inicio de sesión
│   ├── tray.py                 # Bandeja del sistema
│   ├── core/
│   │   ├── models.py           # Modelos de configuración e historial
│   │   ├── matcher.py          # Evaluación de condiciones
│   │   ├── planner.py          # Destinos, plantillas y colisiones
│   │   ├── executor.py         # Coordinación de la ejecución
│   │   ├── authorization.py    # Autorizaciones y digest de reglas
│   │   ├── path_validator.py   # Validación de rutas
│   │   ├── security.py         # Interfaz de validación y seguridad
│   │   ├── integrity.py        # Hashes y manifiestos
│   │   ├── atomic_fs.py        # Copia, movimiento y staging
│   │   ├── backups.py          # Backup y restauración
│   │   ├── recovery.py         # Undo y recuperación
│   │   ├── locking.py          # Exclusión entre ejecuciones
│   │   ├── storage.py          # Acceso a SQLite
│   │   ├── migrations.py       # Migraciones de base de datos
│   │   ├── watcher.py          # Vigilancia de carpetas
│   │   ├── presets.py          # Reglas predefinidas
│   │   └── i18n.py             # Traducciones
│   └── web/
│       ├── app.py              # API y servidor de recursos
│       └── static/             # HTML, CSS, JS y logo
├── tests/                      # Pruebas funcionales y adversariales
├── packaging/                  # Scripts y archivos de empaquetado
├── website/                    # Web del producto
├── research-dashboard/         # Panel de investigación
├── docs/                       # Documentación y capturas
├── AUDIT.md
├── BENCHMARKS.md
├── TEST_REPORT.md
├── THREAT_MODEL.md
├── RECOVERY_DESIGN.md
├── RELEASE_CHECKLIST.md
├── requirements.txt
├── requirements-dev.txt
├── pyproject.toml
└── LICENSE
```

### Decisiones de diseño

- **Separación de responsabilidades:** el motor coordina; el planificador resuelve destinos; los módulos de integridad, validación, operaciones de archivos y recuperación concentran sus responsabilidades.
- **Registro anticipado de operaciones:** se persisten estados y evidencias antes de etapas relevantes de modificación de archivos. Esto es un journal de aplicación; no debe confundirse con afirmar que SQLite utilice obligatoriamente `journal_mode=WAL`.
- **Identidad e integridad:** se usan SHA-256 y, cuando están disponibles, identificadores del sistema de archivos (`st_dev`, `st_ino`) para distinguir elementos publicados por el motor de otros elementos externos.
- **Manifiestos:** los hashes de directorio incluyen tipos, rutas, tamaños y hashes individuales, con una representación explícita para enlaces y directorios vacíos. Las acciones que no conservan esos elementos de forma segura pueden rechazarlos.
- **Conservación ante incertidumbre:** el motor intenta marcar conflictos cuando la evidencia no permite una restauración segura.
- **Concurrencia:** se utiliza un bloqueo asociado a la base de datos para coordinar ejecuciones; otros programas y otras bases de datos no necesariamente respetan ese bloqueo.

## Datos locales y seguridad

### Ubicaciones habituales

Por defecto, SiftFlow utiliza `~/.siftflow` (en Windows, bajo el directorio personal del usuario):

```text
~/.siftflow/
├── siftflow.db        # Carpetas, reglas, lotes y operaciones
├── api.token          # Credencial de la API local
├── siftflow.lock      # Bloqueo de ejecución
├── backups/          # Copias de destinos sobrescritos
├── trash/            # Papelera interna
└── quarantine/       # Datos conservados durante ciertos Undo forzados
```

Las carpetas internas se crean cuando se necesitan; una instalación nueva puede no tener todas ellas. Las migraciones también pueden crear copias de seguridad de la base de datos. La ubicación de algunos componentes cambia con bases de datos personalizadas. No borres la base de datos ni los backups si necesitás conservar la capacidad de recuperación.

### Principios de seguridad

El proyecto utiliza validación de rutas, controles de destinos, comprobaciones de integridad, autorización explícita para determinadas acciones destructivas, backups de sobrescritura y mecanismos de recuperación. La API está diseñada para operar localmente, con token y comprobaciones de cabeceras. El código de automatización no requiere enviar archivos a la nube.

Estas medidas reducen riesgos, pero no eliminan todas las carreras TOCTOU, los fallos del sistema de archivos, la modificación externa, los límites de permisos ni los problemas de hardware. Los backups internos no sustituyen copias de seguridad independientes. La instalación y compilación sí pueden requerir red para descargar dependencias y herramientas.

### Recomendaciones

1. Probá primero en una carpeta temporal; mantené backups separados de los datos importantes.
2. Revisá el Dry-Run y utilizá `rename_counter` en lugar de `overwrite` cuando sea posible.
3. No vigiles la raíz de un disco, todo tu directorio personal ni carpetas del sistema. No ejecutes SiftFlow como administrador.
4. No habilites destinos externos amplios si solo necesitás una subcarpeta concreta.
5. Evitá reglas importadas sin revisar y no publiques ni compartas el token de API.
6. Ante conflictos, detené la vigilancia y conservá archivos, backups, papelera, cuarentena e historial antes de intervenir.

Para reportar vulnerabilidades, consultá [SECURITY.md](SECURITY.md) y [THREAT_MODEL.md](THREAT_MODEL.md). Si el repositorio permite reportes privados, utilizalos. No publiques tokens, información personal ni detalles explotables en un issue público.

## Desarrollo y pruebas

### Entorno de desarrollo

Desde el repositorio, con un entorno virtual activo:

```bash
python -m pip install -r requirements-dev.txt
python -m pip install -e .
python -m pip install coverage ruff bandit pip-audit
python -m unittest discover -s tests -v
```

Controles utilizados por CI:

```bash
coverage run --source=siftflow -m unittest discover -s tests -v
coverage report -m
ruff check siftflow/ tests/
bandit -r siftflow/ -ll
pip-audit -r requirements.txt
python -m siftflow.cli --version
python -m siftflow.cli presets
```

El repositorio mantiene pruebas de compatibilidad, seguridad de rutas, concurrencia, backups, fallos simulados, recuperaciones interrumpidas, integridad, migraciones, API y regresiones específicas por versión. Algunas pruebas utilizan procesos e interrupciones reales; otras simulan fallos mediante mocks. No confundas esas simulaciones con pruebas completas en discos llenos o todos los sistemas operativos reales.

### Matriz de integración continua

| Sistema | Versiones de Python |
| --- | --- |
| Ubuntu (runner `ubuntu-latest`) | 3.10, 3.11, 3.12 |
| Windows (runner `windows-latest`) | 3.10, 3.11, 3.12 |

Ruff, Bandit y `pip-audit` se ejecutan en el trabajo de Ubuntu/Python 3.11. El workflow actual se encuentra en [ci.yml](.github/workflows/ci.yml). Consultá los [resultados recientes](https://github.com/ibarrolasegundo7-sketch/siftflow/actions) para conocer el estado actualizado.

Las pruebas destructivas deben trabajar exclusivamente con directorios temporales. No elimines pruebas para conseguir un CI verde. Para nuevas acciones, incluí pruebas tanto de ejecución como de recuperación, con errores de permisos y modificaciones externas.

## Rendimiento

El motor utiliza comprobaciones agrupadas de estabilidad para evitar una espera individual por cada archivo. La base de datos registra operaciones y el motor calcula hashes cuando corresponde; el rendimiento depende del hardware, tamaño de los archivos, sistema de archivos, volumen de datos, tipo de acción y políticas de colisión.

Resultados documentados en [BENCHMARKS.md](BENCHMARKS.md) para **v1.3.0-beta.4**, Linux x86_64, Python 3.11.2 y estabilidad configurada en 0,05 s:

| Cantidad | Dry-Run | Ejecución real | Undo |
| ---: | ---: | ---: | ---: |
| 100 | 0,053 s | 0,211 s | 0,131 s |
| 1.000 | 0,524 s | 1,650 s | 1,240 s |
| 2.000 | 1,025 s | 3,122 s | 2,422 s |

Estas son mediciones históricas publicadas por el proyecto, no una promesa de rendimiento de la beta 5 ni un benchmark independiente de todas las plataformas. No representan necesariamente archivos grandes, discos lentos, carpetas de red o tareas simultáneas. El benchmark independiente del repositorio puede ejecutarse con:

```bash
python -m unittest discover -s tests -p benchmark_scale.py -v
```

## Compilación y distribución

Los scripts y el workflow se encuentran en `packaging/` y [release.yml](.github/workflows/release.yml). En esta beta están preparados, pero su ejecución y los paquetes resultantes aún necesitan validación.

### Formatos previstos

| Plataforma | Archivo esperado | Estado de referencia |
| --- | --- | --- |
| Windows x64 | `SiftFlow-Windows-x64.exe` | Compilación pendiente de verificar |
| Windows x64 | `SiftFlow-Windows-x64-Setup.exe` | Instalador Inno Setup pendiente |
| Windows x64 | `SiftFlow-Windows-x64-Portable.zip` | Pendiente |
| Linux x86_64 | `SiftFlow-x86_64.AppImage` | Pendiente |
| Debian/Ubuntu amd64 | `siftflow-amd64.deb` | Pendiente |
| Linux x64 | `siftflow-linux-x64.tar.gz` | Pendiente |
| Multiplataforma | `SHA256SUMS.txt` | Pendiente de generar con archivos reales |

### Compilación de desarrollo

El siguiente comando es un punto de partida, no un procedimiento certificado de compilación:

```bash
python -m pip install -r requirements.txt
python -m pip install pyinstaller pystray pywebview
pyinstaller packaging/siftflow.spec --noconfirm
```

En Linux, los scripts `packaging/build_appimage.sh` y `packaging/build_deb.sh` requieren el ejecutable compilado en `dist/` y herramientas del sistema. En Windows, `packaging/siftflow.iss` define la configuración de Inno Setup. Consultá los scripts antes de ejecutarlos; las descargas de herramientas de compilación y sus versiones requieren revisión.

La ejecución manual del workflow desde GitHub Actions puede producir artefactos si la compilación finaliza correctamente. La creación de una release como borrador está condicionada a una etiqueta `v*`. No publiques una release ni crees una etiqueta sin autorización del mantenedor. Los binarios deben distribuirse como artefactos o adjuntos de releases, no añadirse al historial de código fuente.

### Verificar una descarga futura

Una vez que existan una release oficial y hashes reales:

```bash
sha256sum SiftFlow-x86_64.AppImage
```

En Windows:

```powershell
Get-FileHash .\SiftFlow-Windows-x64-Setup.exe -Algorithm SHA256
```

Compará el hash con el correspondiente en `SHA256SUMS.txt` obtenido de la release oficial. Las sumas permiten detectar discrepancias con los archivos publicados, pero por sí solas no certifican la identidad de un editor ni la ausencia de software malicioso.

### Criterios de publicación

Antes de considerar una beta pública descargable: aprobar CI completo; auditar dependencias reales de cada build; compilar todos los paquetes prometidos; comprobar GUI, API, recursos estáticos, automatización, Dry-Run, Undo y cierre; verificar hashes; documentar limitaciones y compatibilidad real; preparar una release revisada. Ver [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md).

## Solución de problemas

| Problema | Qué revisar |
| --- | --- |
| `siftflow: command not found` | Activá el entorno virtual o ejecutá `python -m siftflow.cli`. |
| No se abre la interfaz web | Confirmá que el servidor esté activo y consultá la URL indicada en terminal. |
| El puerto 8765 está ocupado | Iniciá `siftflow ui --port 8766` y abrí esa dirección. |
| La ventana gráfica falla | Usá `siftflow ui` en el navegador y revisá las dependencias de pywebview. |
| No aparece la bandeja | El soporte depende de la sesión y del backend gráfico. No presupongas que un proceso terminó al cerrar la ventana. |
| No se organizan archivos | Revisá carpeta habilitada, ruta, regla, condiciones, prioridad, estabilidad, permisos y colisiones. |
| La API responde 401 | Revisá la credencial de la base de datos que usa ese servidor. |
| La API responde 403 | Usá la URL local (`127.0.0.1`, `localhost` o `[::1]`); no intentes evitar las protecciones de Host/Origin. |
| La API responde 422 | Falta un campo obligatorio o una condición tiene valor vacío; el detalle indica qué campo. |
| `siftflow import` falla | La CLI informa si el archivo no existe, no es JSON válido o no cumple el esquema, y termina con código 2. |
| El destino externo es rechazado | Configurá una raíz adicional específica en `allowed_targets` y revisá la ruta. |
| No se ejecuta papelera/sobrescritura | Requiere autorización explícita. No la otorgues hasta revisar el plan. |
| Dry-Run difiere de la ejecución | Pueden cambiar rutas, contenidos, permisos o colisiones entre ambas operaciones. |
| Undo devuelve conflicto | Conservá los archivos y backups, revisá el historial, no fuerces la eliminación. |
| El motor se interrumpió | Detené otros procesos de SiftFlow y revisá el historial antes de intentar `recover`. |
| Error al actualizar la base de datos | Conservá la base y las copias de migración; no borres registros para ocultar el problema. |
| No hay ejecutables en Releases | Usá el código fuente o consultá el workflow de distribución; no hay descargas verificadas en el estado documentado. |

## Limitaciones conocidas

- Beta experimental: no existe garantía absoluta de recuperación ni de ausencia de pérdida de datos.
- Las operaciones entre discos, directorios y procesos externos concurrentes pueden tener ventanas no atómicas. Una comprobación de integridad no bloquea a todas las aplicaciones externas.
- La estrategia de staging y publicación de directorios requiere más pruebas adversariales, incluida creación concurrente de destinos y limpieza de staging parcial.
- Los archivos históricos sin identidad persistente o con hashes antiguos ambiguos pueden requerir recuperación manual; se prioriza conservar los archivos.
- La vigilancia por eventos y la estabilidad de tamaño/mtime no detectan todas las condiciones de escritura concurrente. Las carpetas remotas, enlaces, junctions y entornos gráficos no tienen compatibilidad exhaustivamente certificada.
- El análisis de contenido no interpreta formatos binarios complejos. No hay OCR, IA semántica, nube ni sincronización remota.
- La GUI cubre condiciones, acciones, prioridad y activación, pero `allowed_targets` de una carpeta todavía se configura por JSON o API.
- Las dependencias se declaran con rangos abiertos y el análisis debe repetirse para cada build. No hay lockfile completo verificado.
- No se han verificado aún los ejecutables, instaladores, bandeja, desinstalación ni compatibilidad específica con todas las distribuciones y escritorios.

## Roadmap

Prioridades propuestas para estabilizar esta beta (no son fechas de entrega ni funcionalidades prometidas):

- [x] Motor de reglas y acciones básicas.
- [x] Interfaz web local, CLI y persistencia SQLite.
- [x] Dry-Run, historial, backups y recuperación.
- [x] Validaciones de rutas, integridad y autorización en el motor.
- [x] Vigilancia y estabilidad agrupada.
- [x] Pruebas funcionales y adversariales multiplataforma.
- [ ] Resolver Ruff sin debilitar controles de seguridad.
- [ ] Ampliar pruebas de concurrencia, recuperación, staging y sistemas de archivos.
- [ ] Fijar dependencias reproducibles y verificar las dependencias de escritorio/compilación.
- [ ] Compilar y probar los seis formatos de distribución previstos.
- [ ] Generar checksums y una release beta como borrador.
- [ ] Actualizar enlaces de descarga tras publicación autorizada.
- [ ] Probar con usuarios beta y atender reportes reproducibles.

Consultá [ROADMAP.md](ROADMAP.md) y los [issues del proyecto](https://github.com/ibarrolasegundo7-sketch/siftflow/issues) para seguimiento.

## Contribuir

Las contribuciones son bienvenidas: corrección de errores, pruebas de seguridad, traducciones, documentación, experiencia de usuario, compatibilidad y empaquetado.

1. Leé [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) y el diseño de recuperación.
2. Hacé un fork o trabajá en una rama independiente, por ejemplo `fix/nombre-del-problema`.
3. Creá un entorno virtual e instalá las dependencias de desarrollo.
4. Reproducí el problema exclusivamente con datos descartables y agregá una prueba de regresión.
5. Implementá el cambio sin debilitar protecciones existentes.
6. Ejecutá las pruebas, Ruff, Bandit y `pip-audit`. Registrá los bloqueos si alguna verificación no puede realizarse.
7. Abrí un pull request con explicación, pruebas ejecutadas, impacto sobre integridad de datos y riesgos restantes.

Para reportar un bug, incluí versión de SiftFlow, sistema operativo, versión de Python, tipo de instalación, reglas relevantes sin datos sensibles, pasos de reproducción, resultado esperado, resultado real y mensajes de error. No adjuntes bases de datos privadas, tokens, archivos personales ni rutas sensibles sin anonimizar.

## Preguntas frecuentes

**¿SiftFlow es gratuito?**  
Sí. El código está disponible con licencia MIT, sin tarifa de licencia del proyecto.

**¿Necesita conexión a Internet?**  
La automatización local no depende de un servicio en la nube. La instalación, descarga de dependencias, actualizaciones y acceso a GitHub pueden necesitar conexión.

**¿Organiza cualquier carpeta automáticamente?**  
Solo las carpetas configuradas y las reglas habilitadas. El motor puede rechazar rutas o acciones inseguras.

**¿Necesita que el programa esté abierto?**  
La vigilancia requiere que el proceso correspondiente esté activo. También podés ejecutar reglas una sola vez con CLI o mediante el panel web.

**¿Mueve los archivos a la papelera de Windows o Linux?**  
La acción `trash` utiliza la papelera interna de SiftFlow. No presupongas que los archivos aparecerán en la papelera del escritorio.

**¿Puedo comprimir archivos y borrar los originales?**  
La acción `archive_zip` conserva el origen. No encadenes una eliminación solo por haber creado un ZIP: verificá el contenido y mantené un respaldo independiente.

**¿Puedo mover archivos entre discos?**  
El motor contempla movimientos entre sistemas de archivos, sujetos a permisos, espacio, destinos autorizados e integridad. La compatibilidad no está garantizada para todos los volúmenes y sistemas de archivos.

**¿Puedo recuperar archivos eliminados por otro programa?**  
No es una herramienta de recuperación de disco. Undo trabaja sobre operaciones registradas y evidencias disponibles de SiftFlow.

**¿La API puede utilizarse desde otra computadora?**  
No es el modelo de uso recomendado: está diseñada para localhost, no como servicio remoto multiusuario.

**¿Hay versión para macOS, Android o iOS?**  
El objetivo y la matriz de CI actuales son Linux y Windows. No se declara soporte oficial verificado para esas plataformas adicionales.

**¿Puedo usarlo comercialmente?**  
La licencia MIT permite uso comercial, modificación y redistribución, sujeto a sus condiciones de conservación del aviso de copyright y licencia. Consultá el archivo LICENSE.

## Documentación adicional

| Recurso | Contenido |
| --- | --- |
| [CHANGELOG.md](CHANGELOG.md) | Historial de cambios. |
| [ROADMAP.md](ROADMAP.md) | Plan de desarrollo. |
| [docs/INSTALLATION.md](docs/INSTALLATION.md) | Guía de instalación original. |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Arquitectura técnica. |
| [RECOVERY_DESIGN.md](RECOVERY_DESIGN.md) | Diseño de recuperación. |
| [THREAT_MODEL.md](THREAT_MODEL.md) | Modelo de amenazas y limitaciones. |
| [SECURITY.md](SECURITY.md) | Política de seguridad. |
| [AUDIT.md](AUDIT.md) | Informe de auditoría del proyecto. |
| [TEST_REPORT.md](TEST_REPORT.md) | Resultados y cobertura. |
| [BENCHMARKS.md](BENCHMARKS.md) | Mediciones de rendimiento. |
| [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md) | Requisitos de lanzamiento. |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Guía de contribuciones. |
| [website/](website/) | Código fuente de la web del producto. |
| [research-dashboard/](research-dashboard/) | Material de investigación del proyecto. |

Los documentos internos pueden quedar desactualizados respecto del código y las ejecuciones de CI; para resolver discrepancias, revisá el commit correspondiente y los registros de pruebas.

## Licencia y créditos

SiftFlow se distribuye bajo la [licencia MIT](LICENSE). El software se proporciona tal como está, sin garantías, conforme a los términos de esa licencia. Las bibliotecas y herramientas de terceros conservan sus respectivas licencias.

Proyecto alojado en [ibarrolasegundo7-sketch/siftflow](https://github.com/ibarrolasegundo7-sketch/siftflow). El desarrollo se identifica en los metadatos del paquete como **SiftFlow Contributors**. Los nombres de herramientas mencionadas como referencia pertenecen a sus respectivos titulares; no implican afiliación ni aprobación.

<p align="center"><strong>SiftFlow — Automatización local, reglas transparentes y software libre.</strong></p>
