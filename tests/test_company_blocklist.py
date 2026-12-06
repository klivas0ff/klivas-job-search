"""Regression: permanent blocklist survives wipe and blocks Hitmarker re-add."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scout.company_suppress import (  # noqa: E402
    BLOCKLIST,
    PATH,
    apply_blocklist,
    is_suppressed,
    load,
)


def test_blocklist_file_has_cdpr():
    rows = json.loads(BLOCKLIST.read_text(encoding="utf-8")).get("companies") or {}
    assert "cdprojektred" in rows


def test_load_restores_cdpr_after_wipe(tmp_path, monkeypatch):
    monkeypatch.setattr("scout.company_suppress.PATH", tmp_path / "company-suppress.json")
    empty = {"version": 1, "companies": {}}
    (tmp_path / "company-suppress.json").write_text(json.dumps(empty), encoding="utf-8")
    payload = load()
    assert "cdprojektred" in payload["companies"]
    assert is_suppressed("CD PROJEKT RED", payload)
    assert is_suppressed("SOFTSWISS", payload)


def test_is_suppressed_reads_blocklist_even_if_payload_empty():
    assert is_suppressed("CD PROJEKT RED", {"version": 1, "companies": {}})
    assert is_suppressed("CD Projekt", {"version": 1, "companies": {}})


def test_apply_blocklist_idempotent():
    payload = load()
    again, changed = apply_blocklist(payload, persist=False)
    assert changed is False
    assert "cdprojektred" in again["companies"]


if __name__ == "__main__":
    import tempfile
    from unittest.mock import patch

    test_blocklist_file_has_cdpr()
    test_is_suppressed_reads_blocklist_even_if_payload_empty()
    test_apply_blocklist_idempotent()
    with tempfile.TemporaryDirectory() as tmp:
        suppress_path = Path(tmp) / "company-suppress.json"
        suppress_path.write_text(json.dumps({"version": 1, "companies": {}}), encoding="utf-8")
        with patch("scout.company_suppress.PATH", suppress_path):
            payload = load()
            assert "cdprojektred" in payload["companies"]
            assert is_suppressed("CD PROJEKT RED", payload)
    print("ok", PATH.exists(), is_suppressed("CD PROJEKT RED"))
