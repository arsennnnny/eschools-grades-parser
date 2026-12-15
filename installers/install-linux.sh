#!/usr/bin/env bash
set -euo pipefail

RELEASE_TGZ="https://github.com/arsennnnny/eschools-grades-parser/releases/latest/download/eschools-grades-linux-x86_64.tar.gz"
REPO_ZIP="https://github.com/arsennnnny/eschools-grades-parser/archive/refs/heads/main.zip"
INSTALL_DIR="$HOME/.local/share/eschools-grades-parser"

echo ""
echo "============================================================"
echo " e-schools Grades Parser — Автоматическая установка (Linux)"
echo "============================================================"
echo ""

download_file() {
  local url="$1"
  local out="$2"
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL "$url" -o "$out"
  elif command -v wget >/dev/null 2>&1; then
    wget -qO "$out" "$url"
  elif command -v python3 >/dev/null 2>&1; then
    python3 -c 'import sys, urllib.request; urllib.request.urlretrieve(sys.argv[1], sys.argv[2])' "$url" "$out"
  else
    return 1
  fi
}

ARCH_RAW="$(uname -m)"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

if [ "$ARCH_RAW" = "x86_64" ] || [ "$ARCH_RAW" = "amd64" ]; then
  echo "[1/3] Скачиваем готовую сборку для Linux x86_64 (Python не нужен)..."
  if download_file "$RELEASE_TGZ" "$TMP_DIR/linux.tar.gz" 2>/dev/null; then
    if tar -xzf "$TMP_DIR/linux.tar.gz" -C "$TMP_DIR" 2>/dev/null; then
      PKG_DIR="$TMP_DIR/eschools-grades-linux"
      if [ -x "$PKG_DIR/eschools-grades" ] && "$PKG_DIR/eschools-grades" --help >/dev/null 2>&1; then
        echo "[2/3] Устанавливаем и создаём ярлык «Дневник Оценки» на рабочем столе..."
        bash "$PKG_DIR/install-desktop.sh"
        echo "[3/3] Запускаем приложение!"
        echo ""
        echo "Готово! Установлено в: $HOME/.local/share/eschools-grades-bin"
        if [ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ]; then
          nohup "$HOME/.local/share/eschools-grades-bin/eschools-grades" >/dev/null 2>&1 &
          sleep 1
        else
          echo "Графический дисплей не обнаружен — запускайте CLI: $HOME/.local/share/eschools-grades-bin/eschools-grades --cli"
        fi
        exit 0
      fi
    fi
  fi
  echo ""
  echo "[!] Готовый бинарник не подошёл для этой системы — переключаемся на установку через Python..."
  echo ""
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "[ОШИБКА] python3 не найден. Установите Python 3.10+ через пакетный менеджер вашей системы."
  exit 1
fi

if ! python3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)"; then
  echo "[ОШИБКА] Нужен Python 3.10 или новее (текущая: $(python3 --version))."
  exit 1
fi

echo "[1/5] Найден $(python3 --version)"

echo "[2/5] Скачиваем последнюю версию парсера с GitHub..."
python3 - "$REPO_ZIP" "$INSTALL_DIR" <<'PY'
import shutil, sys, tempfile, urllib.request, zipfile
from pathlib import Path

url, dest_str = sys.argv[1], sys.argv[2]
dest = Path(dest_str)
with tempfile.TemporaryDirectory() as tmp:
    zip_path = Path(tmp) / "repo.zip"
    urllib.request.urlretrieve(url, zip_path)
    ext_dir = Path(tmp) / "extracted"
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(ext_dir)
    src = next(p for p in ext_dir.iterdir() if p.is_dir())
    dest.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        target = dest / item.name
        if item.is_dir():
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(item, target)
        else:
            shutil.copy2(item, target)
PY

chmod +x "$INSTALL_DIR/launch.sh" "$INSTALL_DIR/run.py" "$INSTALL_DIR/install_shortcut.py"

echo "[3/5] Настраиваем виртуальное окружение и ставим зависимости..."
cd "$INSTALL_DIR"
USE_VENV=0
if [ ! -x ".venv/bin/python3" ]; then
  if python3 -m venv --system-site-packages .venv 2>/dev/null; then
    USE_VENV=1
  else
    echo "Внимание: python3-venv недоступен, пробуем установку через --user..."
  fi
else
  USE_VENV=1
fi

if [ "$USE_VENV" -eq 1 ]; then
  ".venv/bin/python3" -m pip install --upgrade pip --quiet || true
  ".venv/bin/python3" -m pip install -r requirements.txt
  PY_RUN="$INSTALL_DIR/.venv/bin/python3"
else
  python3 -m pip install --user --break-system-packages -r requirements.txt 2>/dev/null \
    || python3 -m pip install --user -r requirements.txt
  PY_RUN="python3"
fi

echo "[4/5] Создаём ярлык «Дневник Оценки» на рабочем столе и в меню приложений..."
"$PY_RUN" "$INSTALL_DIR/install_shortcut.py"

echo "[5/5] Запускаем приложение!"
echo ""
echo "Готово! Установлено в: $INSTALL_DIR"
if [ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ]; then
  nohup "$INSTALL_DIR/launch.sh" >/dev/null 2>&1 &
  sleep 1
else
  echo "Графический дисплей не обнаружен — запускайте CLI командой: $PY_RUN $INSTALL_DIR/run.py --cli"
fi
