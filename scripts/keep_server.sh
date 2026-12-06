#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
LOG=/tmp/klivas-8765.log
PIDF=/tmp/klivas-8765.pid

alive() {
  curl -s -o /dev/null -w "%{http_code}" --max-time 2 http://127.0.0.1:8765/app/ 2>/dev/null || echo 000
}

if [[ "$(alive)" == "200" ]]; then
  echo "already up"
  exit 0
fi

for pid in $(lsof -tiTCP:8765 -sTCP:LISTEN 2>/dev/null || true); do
  kill "$pid" 2>/dev/null || true
done
sleep 0.4
nohup ./run.sh >>"$LOG" 2>&1 &
echo $! >"$PIDF"
sleep 1.2
code="$(alive)"
echo "started pid=$(cat "$PIDF") code=$code"
[[ "$code" == "200" ]]
