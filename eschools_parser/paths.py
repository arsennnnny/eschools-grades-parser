"""Кроссплатформенные пути (Windows, macOS, Linux) для конфигурации, экспорта и ресурсов."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "eschools-grades-parser"


def get_config_dir() -> Path:
    """Возвращает стандартную папку настроек текущей ОС."""
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base / APP_DIR_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR_NAME
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / APP_DIR_NAME


def get_session_path() -> Path:
    return get_config_dir() / "session.json"


def get_package_root() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass) / "eschools_parser"
    return Path(__file__).resolve().parent


def get_project_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_icon_path() -> Path | None:
    """Находит иконку приложения при запуске из исходников, пакета или PyInstaller-сборки."""
    candidates: list[Path] = [
        get_package_root() / "assets" / "icon.svg",
        get_project_root() / "assets" / "icon.svg",
        get_project_root() / "icon.svg",
    ]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.insert(0, Path(meipass) / "eschools_parser" / "assets" / "icon.svg")
        candidates.insert(1, Path(meipass) / "assets" / "icon.svg")
    for path in candidates:
        if path.exists():
            return path
    return None


def get_default_export_dir() -> Path:
    """Возвращает удобную папку по умолчанию для сохранения таблиц."""
    if not getattr(sys, "frozen", False) and (get_project_root() / "run.py").exists():
        proj_out = get_project_root() / "output"
        proj_out.mkdir(parents=True, exist_ok=True)
        return proj_out
    downloads = Path.home() / "Downloads"
    if downloads.exists():
        return downloads
    fallback = get_config_dir() / "output"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback
