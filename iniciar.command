#!/bin/sh
cd "$(dirname "$0")" || exit 1
for PY in /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
  if command -v "$PY" >/dev/null 2>&1; then exec "$PY" -m app "$@"; fi
done
echo "No encuentro Python 3.10 o superior"; exit 1
