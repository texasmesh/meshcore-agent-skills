#!/usr/bin/env sh
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
if command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="python3"
elif command -v python >/dev/null 2>&1; then
  PYTHON_BIN="python"
else
  echo "Error: python3 or python is required." >&2
  exit 1
fi

if [ "$#" -eq 0 ]; then
  exec "$PYTHON_BIN" "$SCRIPT_DIR/install.py" --target antigravity-plugin
fi

exec "$PYTHON_BIN" "$SCRIPT_DIR/install.py" "$@"
