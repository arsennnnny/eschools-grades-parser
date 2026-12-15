#!/usr/bin/env bash
set -euo pipefail

REPO_ZIP="https://github.com/arsennnnny/eschools-grades-parser/archive/refs/heads/main.zip"
INSTALL_DIR="$HOME/.local/share/eschools-grades-parser"

echo ""
echo "============================================================"
echo " e-schools Grades Parser — Автоматическая установка (macOS)"
echo "============================================================"
echo ""

ARCH_RAW="$(uname -m)"
if [ "$ARCH_RAW" = "arm64" ] || [ "$ARCH_RAW" = "aarch64" ]; then
  MAC_ARCH="arm64"
else
  MAC_ARCH="x64"
fi
RELEASE_ZIP="https://github.com/arsennnnny/eschools-grades-parser/releases/latest/download/eschools-grades-macos-${MAC_ARCH}.zip"

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

echo "[1/3] Скачиваем готовое приложение для macOS (${MAC_ARCH}, Python не нужен)..."
if curl -fsSL "$RELEASE_ZIP" -o "$TMP_DIR/app.zip" 2>/dev/null; then
  mkdir -p "$TMP_DIR/unpacked"
  if ditto -x -k "$TMP_DIR/app.zip" "$TMP_DIR/unpacked" 2>/dev/null; then
    APP_SRC="$(find "$TMP_DIR/unpacked" -maxdepth 2 -name "*.app" -type d | head -n 1 || true)"
    if [ -n "$APP_SRC" ] && [ -d "$APP_SRC" ]; then
      if [ -w "/Applications" ]; then
        APPS_DIR="/Applications"
      else
        APPS_DIR="$HOME/Applications"
        mkdir -p "$APPS_DIR"
      fi
      TARGET_APP="$APPS_DIR/Дневник Оценки.app"
      echo "[2/3] Устанавливаем «Дневник Оценки.app» в ${APPS_DIR} и создаём ярлык на рабочем столе..."
      rm -rf "$TARGET_APP"
      ditto "$APP_SRC" "$TARGET_APP"
      xattr -dr com.apple.quarantine "$TARGET_APP" 2>/dev/null || true
      mkdir -p "$HOME/Desktop"
      ln -sfn "$TARGET_APP" "$HOME/Desktop/Дневник Оценки.app"

      echo "[3/3] Запускаем приложение!"
      echo ""
      echo "Готово! Установлено в: $TARGET_APP"
      echo "Ярлык создан на рабочем столе: $HOME/Desktop/Дневник Оценки.app"
      open "$TARGET_APP"
      sleep 1
      exit 0
    fi
  fi
fi

echo ""
echo "[!] Не удалось скачать готовую сборку — переключаемся на установку через Python..."
echo ""

find_python() {
  for cand in /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
    if command -v "$cand" >/dev/null 2>&1; then
      if "$cand" -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" 2>/dev/null; then
        echo "$cand"
        return 0
      fi
    fi
  done
  return 1
}

PY_BIN="$(find_python || true)"
if [ -z "$PY_BIN" ]; then
  echo "[1/5] Python 3.10+ не найден."
  if command -v brew >/dev/null 2>&1; then
    echo "Устанавливаем Python 3.12 через Homebrew..."
    brew install python@3.12
    PY_BIN="$(find_python || true)"
  fi
fi

if [ -z "$PY_BIN" ]; then
  echo "[ОШИБКА] Установите Python 3.10+ с https://www.python.org/downloads/macos/ и запустите этот файл снова."
  open "https://www.python.org/downloads/macos/" 2>/dev/null || true
  read -r -p "Нажмите Enter для выхода..."
  exit 1
fi

echo "[1/5] Найден Python: $PY_BIN"

echo "[2/5] Скачиваем последнюю версию парсера с GitHub..."
curl -fsSL "$REPO_ZIP" -o "$TMP_DIR/repo.zip"
unzip -q "$TMP_DIR/repo.zip" -d "$TMP_DIR/extracted"
SRC_DIR="$(find "$TMP_DIR/extracted" -mindepth 1 -maxdepth 1 -type d | head -n 1)"

mkdir -p "$INSTALL_DIR"
cp -R "$SRC_DIR"/. "$INSTALL_DIR"/
chmod +x "$INSTALL_DIR/launch.command" "$INSTALL_DIR/run.py" "$INSTALL_DIR/install_shortcut.py"

echo "[3/5] Создаём виртуальное окружение и ставим зависимости..."
cd "$INSTALL_DIR"
if [ ! -x ".venv/bin/python3" ]; then
  "$PY_BIN" -m venv .venv
fi
".venv/bin/python3" -m pip install --upgrade pip --quiet
".venv/bin/python3" -m pip install -r requirements.txt

echo "[4/5] Создаём ярлык «Дневник Оценки.command» на рабочем столе..."
".venv/bin/python3" install_shortcut.py

echo "[5/5] Запускаем приложение!"
echo ""
echo "Готово! Установлено в: $INSTALL_DIR"
nohup "$INSTALL_DIR/.venv/bin/python3" "$INSTALL_DIR/run.py" --gui >/dev/null 2>&1 &
sleep 1
