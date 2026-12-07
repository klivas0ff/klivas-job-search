#!/bin/bash
# Один порт: хаб + вакансии + отклики. Нужен только python3.
cd "$(dirname "$0")"
if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  . ./.env
  set +a
fi
if [ -d .venv ]; then PY=.venv/bin/python3; else PY=python3; fi
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || { echo "Нужен Python 3.11 или новее (https://www.python.org/downloads/ или: brew install python)"; exit 1; }
exec "$PY" app/server.py
