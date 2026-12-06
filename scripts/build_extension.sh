#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIST="$ROOT/extension/dist"
rm -rf "$DIST"
mkdir -p "$DIST/chrome" "$DIST/firefox"
rsync -a --exclude dist --exclude '*.firefox.json' "$ROOT/extension/" "$DIST/chrome/"
rsync -a --exclude dist "$ROOT/extension/" "$DIST/firefox/"
cp "$ROOT/extension/manifest.firefox.json" "$DIST/firefox/manifest.json"
(cd "$DIST/chrome" && zip -qr ../klivas-chrome.zip .)
(cd "$DIST/firefox" && zip -qr ../klivas-firefox.zip .)
echo "Built $DIST/klivas-chrome.zip and $DIST/klivas-firefox.zip"
