#!/bin/bash
# Поиск по расписанию отдельным процессом. Запуск из любой папки: scout/run-schedule.sh
cd "$(dirname "$0")/.." || exit 1
if [ -d .venv ]; then PY=.venv/bin/python3; else PY=python3; fi
PYTHONPATH="$PWD" exec "$PY" -m scout.schedule
