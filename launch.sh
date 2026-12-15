#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"
if [ -x "$SCRIPT_DIR/.venv/bin/python3" ]; then
  exec "$SCRIPT_DIR/.venv/bin/python3" "$SCRIPT_DIR/run.py" --gui "$@"
fi
exec python3 "$SCRIPT_DIR/run.py" --gui "$@"
