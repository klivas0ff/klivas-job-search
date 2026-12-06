#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import signal
from pathlib import Path

SANDBOX = Path(__file__).resolve().parents[1] / "sandbox"


def main():
    if not SANDBOX.exists():
        print("no sandbox dir")
        return
    for meta in SANDBOX.glob("*/server.pid"):
        try:
            data = json.loads(meta.read_text())
            pid = int(data.get("pid") or 0)
            if pid:
                os.kill(pid, signal.SIGTERM)
                print("stopped", pid, meta.parent.name)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print("skip", meta, exc)


if __name__ == "__main__":
    main()
