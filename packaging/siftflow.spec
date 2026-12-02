# -*- mode: python ; coding: utf-8 -*-

a = Analysis(
    ["entry_gui.py"],
    pathex=[".."],
    binaries=[],
    datas=[("../siftflow/web/static", "siftflow/web/static")],
    hiddenimports=[
        "uvicorn.logging",
        "uvicorn.loops.auto",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan.on",
        "siftflow.desktop",
        "pystray",
        "PIL.Image",
        "watchdog.observers",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="siftflow-gui",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
)
