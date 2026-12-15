#!/usr/bin/env python3
"""Кроссплатформенный установщик ярлыка на рабочий стол (Windows / macOS / Linux)."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
APP_NAME = "Дневник Оценки"


def _desktop_dir() -> Path:
    if sys.platform == "linux":
        try:
            res = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True, check=True)
            out = res.stdout.strip()
            if out:
                return Path(out)
        except Exception:
            pass
    if sys.platform == "win32":
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Desktop')"],
                capture_output=True,
                text=True,
                check=True,
            )
            out = res.stdout.strip()
            if out:
                return Path(out)
        except Exception:
            pass
    for candidate in (Path.home() / "Desktop", Path.home() / "Рабочий стол"):
        if candidate.exists():
            return candidate
    return Path.home() / "Desktop"


def _install_linux() -> None:
    desktop = _desktop_dir()
    desktop.mkdir(parents=True, exist_ok=True)
    launch = PROJECT_DIR / "launch.sh"
    launch.chmod(0o755)
    icon = PROJECT_DIR / "assets" / "icon.svg"
    if not icon.exists():
        icon = PROJECT_DIR / "eschools_parser" / "assets" / "icon.svg"

    entry = (
        "[Desktop Entry]\n"
        "Version=1.0\n"
        "Type=Application\n"
        f"Name={APP_NAME}\n"
        "GenericName=Парсер оценок diary.e-schools.by\n"
        "Comment=Минималистичная таблица оценок по предметам и четвертям (diary.e-schools.by)\n"
        f"Exec={launch}\n"
        f"Icon={icon}\n"
        "Terminal=false\n"
        "Categories=Education;\n"
        "StartupWMClass=eschools-grades\n"
        "StartupNotify=false\n"
    )

    desktop_file = desktop / f"{APP_NAME}.desktop"
    desktop_file.write_text(entry, encoding="utf-8")
    desktop_file.chmod(0o755)

    apps_dir = Path.home() / ".local" / "share" / "applications"
    apps_dir.mkdir(parents=True, exist_ok=True)
    menu_file = apps_dir / "eschools-grades-parser.desktop"
    menu_file.write_text(entry, encoding="utf-8")
    menu_file.chmod(0o755)

    if shutil.which("gio"):
        subprocess.run(["gio", "set", str(desktop_file), "metadata::trusted", "true"], check=False)
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", str(apps_dir)], check=False)

    print(f"Ярлык создан: {desktop_file}")
    print(f"Добавлено в меню приложений: {menu_file}")


def _install_windows() -> None:
    desktop = _desktop_dir()
    desktop.mkdir(parents=True, exist_ok=True)
    venv_pythonw = PROJECT_DIR / ".venv" / "Scripts" / "pythonw.exe"
    venv_python = PROJECT_DIR / ".venv" / "Scripts" / "python.exe"
    sys_pythonw = Path(sys.executable).with_name("pythonw.exe")
    if venv_pythonw.exists():
        target = str(venv_pythonw)
    elif venv_python.exists():
        target = str(venv_python)
    elif sys_pythonw.exists():
        target = str(sys_pythonw)
    else:
        target = str(Path(sys.executable))

    run_py = str(PROJECT_DIR / "run.py")
    lnk_path = desktop / f"{APP_NAME}.lnk"
    ico = PROJECT_DIR / "assets" / "icon.ico"

    ps = (
        "$WshShell = New-Object -ComObject WScript.Shell; "
        f"$Shortcut = $WshShell.CreateShortcut('{lnk_path}'); "
        f"$Shortcut.TargetPath = '{target}'; "
        f"$Shortcut.Arguments = '\"{run_py}\" --gui'; "
        f"$Shortcut.WorkingDirectory = '{PROJECT_DIR}'; "
        + (f"$Shortcut.IconLocation = '{ico}'; " if ico.exists() else "")
        + "$Shortcut.Save()"
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
        print(f"Ярлык Windows создан: {lnk_path}")
    except Exception:
        bat = desktop / f"{APP_NAME}.bat"
        bat.write_text(f'@echo off\nstart "" "{target}" "{run_py}" --gui\n', encoding="utf-8")
        print(f"Создан файл запуска на рабочем столе: {bat}")


def _install_macos() -> None:
    desktop = _desktop_dir()
    desktop.mkdir(parents=True, exist_ok=True)
    cmd = desktop / f"{APP_NAME}.command"
    venv_py = PROJECT_DIR / ".venv" / "bin" / "python3"
    py = str(venv_py if venv_py.exists() else (sys.executable or "python3"))
    cmd.write_text(
        f"#!/usr/bin/env bash\ncd \"{PROJECT_DIR}\"\nexec \"{py}\" \"{PROJECT_DIR / 'run.py'}\" --gui\n",
        encoding="utf-8",
    )
    cmd.chmod(0o755)
    print(f"Ярлык macOS создан: {cmd}")


def main() -> int:
    if sys.platform == "win32":
        _install_windows()
    elif sys.platform == "darwin":
        _install_macos()
    else:
        _install_linux()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
