#!/bin/sh
# Draftworks launcher for macOS and Linux. Keep this terminal open while you use the app.
cd "$(dirname "$0")" || exit 1
PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Draftworks needs Python 3.10 or newer. Install it from https://www.python.org/downloads/ or your package manager."
  exit 1
fi
exec "$PY" "server/server.py" "$@"
