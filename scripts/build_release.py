#!/usr/bin/env python3
"""Сборка готовых релизных пакетов (Windows / macOS / Linux / Portable) через PyInstaller."""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "dist-release"


def _generate_icons() -> tuple[Path | None, Path | None, Path | None]:
    """Генерирует PNG (256x256), ICO и ICNS из assets/icon.svg с помощью PyQt6 + Pillow."""
    svg = ROOT / "assets" / "icon.svg"
    if not svg.exists():
        return None, None, None
    png = ROOT / "assets" / "icon.png"
    ico = ROOT / "assets" / "icon.ico"
    icns = ROOT / "assets" / "icon.icns"

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        from PyQt6.QtCore import QSize
        from PyQt6.QtGui import QIcon
        from PyQt6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication([])
        pix = QIcon(str(svg)).pixmap(QSize(256, 256))
        if not pix.isNull():
            pix.save(str(png))
        del app
    except Exception as exc:
        print(f"[warn] Could not render PNG icon via PyQt6: {exc}")

    if png.exists():
        try:
            from PIL import Image

            img = Image.open(png)
            sizes = [(256, 256), (128, 128), (64, 64), (32, 32), (16, 16)]
            try:
                img.save(ico, format="ICO", sizes=sizes)
            except Exception as exc:
                print(f"[warn] Could not render ICO icon via Pillow: {exc}")
            if sys.platform == "darwin":
                try:
                    img.save(icns, format="ICNS", sizes=sizes)
                except Exception as exc:
                    print(f"[warn] Could not render ICNS icon via Pillow: {exc}")
        except Exception as exc:
            print(f"[warn] Could not open PNG icon via Pillow: {exc}")

    return (
        png if png.exists() else None,
        ico if ico.exists() else None,
        icns if icns.exists() else None,
    )


def _run(cmd: list[str]) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True)


def build_portable() -> Path:
    """Собирает универсальный portable ZIP (работает на любой ОС/архитектуре с Python 3.10+)."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    archive = OUT_DIR / "eschools-grades-portable-all-os.zip"
    include_paths = [
        "LICENSE",
        "README.md",
        "pyproject.toml",
        "requirements.txt",
        "run.py",
        "install_shortcut.py",
        "launch.sh",
        "launch.bat",
        "launch.command",
        "assets/icon.svg",
        "assets/preview.svg",
        "assets/preview-menu.svg",
        "installers/install-windows.bat",
        "installers/install-macos.command",
        "installers/install-linux.sh",
    ]
    for py_file in sorted((ROOT / "eschools_parser").rglob("*")):
        if py_file.is_file() and "__pycache__" not in py_file.parts and not py_file.name.endswith(".pyc"):
            include_paths.append(py_file.relative_to(ROOT).as_posix())

    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in include_paths:
            full = ROOT / rel
            if full.exists():
                zf.write(full, arcname=f"eschools-grades-parser/{rel}")
    print(f"Built portable archive: {archive}")
    return archive


def build_binary() -> Path:
    """Собирает standalone-бинарник для текущей ОС (Windows / macOS / Linux)."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    _png, ico, icns = _generate_icons()

    sep = os.pathsep
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        "eschools-grades",
        "--add-data",
        f"eschools_parser/assets/icon.svg{sep}eschools_parser/assets",
        "--collect-submodules",
        "eschools_parser",
        "--hidden-import",
        "PyQt6.QtSvg",
        "--hidden-import",
        "bs4",
        "--hidden-import",
        "openpyxl",
        "--hidden-import",
        "rich",
    ]

    if sys.platform == "darwin":
        cmd.extend(["--onedir", "--osx-bundle-identifier", "by.eschools.gradesparser"])
        if icns and icns.exists():
            cmd.extend(["--icon", str(icns)])
    else:
        cmd.append("--onefile")
        if sys.platform == "win32" and ico and ico.exists():
            cmd.extend(["--icon", str(ico)])

    cmd.append("run.py")
    _run(cmd)

    dist = ROOT / "dist"

    if sys.platform == "win32":
        exe = dist / "eschools-grades.exe"
        if not exe.exists():
            raise FileNotFoundError(f"Expected {exe}")
        pkg_dir = ROOT / "build" / "pkg-windows"
        if pkg_dir.exists():
            shutil.rmtree(pkg_dir)
        pkg_dir.mkdir(parents=True)
        shutil.copy2(exe, pkg_dir / "eschools-grades.exe")
        shortcut_bat = (
            "@echo off\r\n"
            "setlocal\r\n"
            "chcp 65001 >nul\r\n"
            'set "ES_EXE=%~dp0eschools-grades.exe"\r\n'
            'set "ES_DIR=%~dp0"\r\n'
            'powershell -NoProfile -ExecutionPolicy Bypass -Command "'
            "$ws = New-Object -ComObject WScript.Shell; "
            "$desk = [Environment]::GetFolderPath('Desktop'); "
            "$s = $ws.CreateShortcut((Join-Path $desk 'Дневник Оценки.lnk')); "
            "$s.TargetPath = $env:ES_EXE; "
            "$s.WorkingDirectory = $env:ES_DIR; "
            "$s.IconLocation = $env:ES_EXE + ',0'; "
            '$s.Save()"\r\n'
            "echo Ярлык «Дневник Оценки» создан на рабочем столе!\r\n"
            "pause\r\n"
        )
        (pkg_dir / "create-desktop-shortcut.bat").write_bytes(shortcut_bat.encode("utf-8"))
        archive = OUT_DIR / "eschools-grades-windows-x64.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for item in pkg_dir.iterdir():
                zf.write(item, arcname=f"eschools-grades-windows/{item.name}")
        print(f"Built Windows release: {archive}")
        return archive

    if sys.platform == "darwin":
        app_bundle = dist / "eschools-grades.app"
        if not app_bundle.exists():
            raise FileNotFoundError(f"Expected {app_bundle}")
        arch = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
        archive = OUT_DIR / f"eschools-grades-macos-{arch}.zip"
        _run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(app_bundle), str(archive)])
        print(f"Built macOS ({arch}) release: {archive}")
        return archive

    # Linux x86_64
    bin_path = dist / "eschools-grades"
    if not bin_path.exists():
        raise FileNotFoundError(f"Expected {bin_path}")
    pkg_dir = ROOT / "build" / "pkg-linux"
    if pkg_dir.exists():
        shutil.rmtree(pkg_dir)
    pkg_dir.mkdir(parents=True)
    shutil.copy2(bin_path, pkg_dir / "eschools-grades")
    (pkg_dir / "eschools-grades").chmod(0o755)
    shutil.copy2(ROOT / "assets" / "icon.svg", pkg_dir / "icon.svg")

    install_desktop = """#!/usr/bin/env bash
set -euo pipefail
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$HOME/.local/share/eschools-grades-bin"
mkdir -p "$APP_DIR" "$HOME/.local/share/applications"
cp -f "$SRC_DIR/eschools-grades" "$APP_DIR/eschools-grades"
cp -f "$SRC_DIR/icon.svg" "$APP_DIR/icon.svg"
chmod +x "$APP_DIR/eschools-grades"

DESK="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
mkdir -p "$DESK"

cat > "$DESK/Дневник Оценки.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Дневник Оценки
GenericName=Парсер оценок diary.e-schools.by
Comment=Минималистичная таблица оценок по предметам и четвертям (diary.e-schools.by)
Exec=$APP_DIR/eschools-grades
Icon=$APP_DIR/icon.svg
Terminal=false
Categories=Education;
StartupWMClass=eschools-grades
StartupNotify=false
EOF

chmod +x "$DESK/Дневник Оценки.desktop"
cp -f "$DESK/Дневник Оценки.desktop" "$HOME/.local/share/applications/eschools-grades-parser.desktop"
command -v gio >/dev/null 2>&1 && gio set "$DESK/Дневник Оценки.desktop" metadata::trusted true 2>/dev/null || true
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
echo "Готово! Ярлык «Дневник Оценки» создан на рабочем столе."
"""
    sh_path = pkg_dir / "install-desktop.sh"
    sh_path.write_text(install_desktop, encoding="utf-8")
    sh_path.chmod(0o755)

    archive = OUT_DIR / "eschools-grades-linux-x86_64.tar.gz"
    with tarfile.open(archive, "w:gz") as tf:
        tf.add(pkg_dir, arcname="eschools-grades-linux")
    print(f"Built Linux release: {archive}")
    return archive


def main() -> int:
    parser = argparse.ArgumentParser(description="Build release artifacts for eschools-grades-parser.")
    parser.add_argument("--portable", action="store_true", help="Build universal portable-all-os ZIP only")
    args = parser.parse_args()
    if args.portable:
        build_portable()
    else:
        build_binary()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
