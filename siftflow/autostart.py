from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "SiftFlow"
WIN_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _linux_desktop_file(config_dir: Path | None = None) -> Path:
    base = config_dir or (Path.home() / ".config" / "autostart")
    return base / "siftflow.desktop"


def is_autostart_enabled(config_dir: Path | None = None) -> bool:
    if sys.platform.startswith("win"):
        try:
            import winreg  # type: ignore

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                WIN_RUN_KEY,
                0,
                winreg.KEY_READ,
            ) as key:
                winreg.QueryValueEx(key, APP_NAME)
                return True
        except OSError:
            return False
    return _linux_desktop_file(config_dir).exists()


def set_autostart(enabled: bool, exec_cmd: str | None = None, config_dir: Path | None = None) -> bool:
    if exec_cmd is None:
        if getattr(sys, "frozen", False):
            exec_cmd = f'"{sys.executable}"'
        else:
            exec_cmd = f'"{sys.executable}" -m siftflow.desktop'

    if sys.platform.startswith("win"):
        import winreg  # type: ignore

        if enabled:
            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER,
                WIN_RUN_KEY,
                0,
                winreg.KEY_SET_VALUE,
            ) as key:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, exec_cmd)
        else:
            try:
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    WIN_RUN_KEY,
                    0,
                    winreg.KEY_SET_VALUE,
                ) as key:
                    try:
                        winreg.DeleteValue(key, APP_NAME)
                    except FileNotFoundError:
                        pass
            except FileNotFoundError:
                pass
        return is_autostart_enabled()

    desktop_file = _linux_desktop_file(config_dir)
    if enabled:
        desktop_file.parent.mkdir(parents=True, exist_ok=True)
        desktop_file.write_text(
            f"""[Desktop Entry]
Type=Application
Name=SiftFlow
Comment=Local-first visual file automation
Exec={exec_cmd}
Terminal=false
X-GNOME-Autostart-enabled=true
""",
            encoding="utf-8",
        )
        os.chmod(desktop_file, 0o700)
    else:
        if desktop_file.exists():
            desktop_file.unlink()
    return is_autostart_enabled(config_dir=config_dir)
