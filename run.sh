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
exec "$PY" app/server.py
