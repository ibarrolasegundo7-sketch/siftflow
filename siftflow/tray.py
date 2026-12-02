from __future__ import annotations

import webbrowser
from typing import Callable

from PIL import Image, ImageDraw

try:
    import pystray  # type: ignore

    HAS_TRAY = True
except ImportError:
    HAS_TRAY = False


def create_tray_image() -> Image.Image:
    img = Image.new("RGBA", (64, 64), (15, 17, 21, 255))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([4, 4, 60, 60], radius=12, fill="#171A21", outline="#F59E0B", width=3)
    d.polygon([(16, 18), (48, 18), (37, 34), (37, 48), (27, 51), (27, 34)], fill="#D97706", outline="#F59E0B")
    d.ellipse([42, 40, 56, 54], fill="#10B981")
    return img


def run_tray(
    url: str,
    on_toggle_pause: Callable[[], bool] | None = None,
    on_quit: Callable[[], None] | None = None,
) -> bool:
    if not HAS_TRAY:
        return False

    paused_state = {"paused": False}

    def _open(icon, item):
        webbrowser.open(url)

    def _toggle(icon, item):
        if on_toggle_pause:
            paused_state["paused"] = on_toggle_pause()

    def _exit(icon, item):
        icon.stop()
        if on_quit:
            on_quit()

    menu = pystray.Menu(
        pystray.MenuItem("Open SiftFlow / Abrir SiftFlow", _open, default=True),
        pystray.MenuItem(
            lambda item: "Resume Watcher / Reanudar" if paused_state["paused"] else "Pause Watcher / Pausar",
            _toggle,
        ),
        pystray.MenuItem("Quit / Salir", _exit),
    )
    icon = pystray.Icon("SiftFlow", create_tray_image(), "SiftFlow", menu)
    icon.run()
    return True
