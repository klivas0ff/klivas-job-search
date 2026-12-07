#!/bin/bash
# Ставит единственную опциональную зависимость — парсер PDF (для проверки готовых файлов).
cd "$(dirname "$0")"
set -e
command -v python3 >/dev/null || { echo "Нужен python3. Установи Xcode Command Line Tools: xcode-select --install"; exit 1; }
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || { echo "Нужен Python 3.11 или новее (https://www.python.org/downloads/ или: brew install python)"; exit 1; }
python3 -m venv .venv 2>/dev/null || true
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet pdfminer.six pdfplumber
echo "Готово. Запуск: ./run.sh  ->  http://localhost:8765"
