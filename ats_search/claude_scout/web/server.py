"""Viewer for the ATS-boards and aggregator results.

Standalone, read-only on the sqlite database:
  SCOUT_DB    path to scout.sqlite   (default: state/scout.sqlite next to the package)
  SCOUT_PORT  port on 127.0.0.1      (default: 8780)

/vacancies/ — tabs "Агрегаторы" (non-ATS sources) and "ATS boards" (employer ATS rows)
/decisions/ — every decision with reason and quote
/review/    — marks on the ATS-tab verdicts (kept in runs/audit/review-marks.json)
"""

from __future__ import annotations

import html
import json
import os
import sqlite3
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from claude_scout.channels.ats import ADAPTERS
from claude_scout.publish.group import apply_r7, merge_copies
from claude_scout.web import review

ROOT = Path(__file__).resolve().parents[2]
WEB = Path(__file__).resolve().parent
DB = Path(os.environ.get("SCOUT_DB") or ROOT / "state" / "scout.sqlite")
MARKS = ROOT / "state" / "board-marks.json"
HOST = "127.0.0.1"
PORT = int(os.environ.get("SCOUT_PORT") or 8780)


def latest_decisions() -> list[dict]:
    if not Path(DB).is_file():
        return []  # nothing searched yet: an empty page, not an error
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        """SELECT d.url, d.title, d.company, d.location, d.source, d.fetched_at, d.kind, dc.decision, dc.reason_codes,
                  dc.evidence_json, d.text, d.structured_json, dc.workplace, dc.country, dc.policy_version, dc.decided_at
           FROM decision dc JOIN document d ON d.id = dc.document_id
           -- per document: a collector still running an older policy must not switch the whole board back to it
           WHERE (d.source LIKE '%:%' OR d.id = (SELECT MAX(n.id) FROM document n WHERE n.url = d.url))
             AND dc.id = (SELECT x.id FROM decision x WHERE x.document_id = dc.document_id ORDER BY x.decided_at DESC, x.id DESC LIMIT 1)"""
    ).fetchall()
    con.close()
    return [dict(r) for r in rows]


def board_payload() -> dict:
    accepted = []
    for r in latest_decisions():
        if r["decision"] != "accepted":
            continue
        code = json.loads(r["reason_codes"])[0]
        accepted.append({
            "title": r["title"], "url": r["url"], "company": r["company"], "location": r["location"],
            "workplace": r["workplace"] if r["workplace"] in ("remote", "hybrid", "onsite") else "unknown",
            "kind": "qa", "sources": [r["source"].split(":")[0] if r["source"] else "scout"],
            "geo": r["country"] or "", "foundAt": r["fetched_at"], "country": r["country"], "reason": code,
        })
    jobs = apply_r7(merge_copies(accepted, frozenset(ADAPTERS)))
    return {"generated": date.today().isoformat(), "jobs": jobs, "companies": [], "boards": [], "sources": [], "playtests": []}


def split_ats(jobs: list[dict]) -> tuple[list[dict], list[dict]]:
    """(aggregator rows, employer ATS rows): shown on separate tabs."""
    other = [j for j in jobs if j["sources"][0] not in ADAPTERS]
    ats = [dict(j, ats=j["sources"][0]) for j in jobs if j["sources"][0] in ADAPTERS]
    return other, ats


def render_vacancies() -> str:
    shell = (WEB / "v2_shell.html").read_text(encoding="utf-8")
    payload = board_payload()
    payload["jobs"] = split_ats(payload["jobs"])[0]
    data = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    return shell.replace("/*DATA*/", data).replace("/*NOTE*/", "ATS boards · " + date.today().isoformat())


def render_decisions() -> str:
    rows = sorted(latest_decisions(), key=lambda r: (r["decision"] != "accepted", r["decision"], r["company"] or ""))
    trs = []
    for r in rows:
        ev = json.loads(r["evidence_json"])[0]
        trs.append(f"<tr class='{r['decision']}'><td>{html.escape(r['decision'])}</td><td>{html.escape(json.loads(r['reason_codes'])[0])}</td>"
                   f"<td><a href='{html.escape(r['url'])}' target=_blank rel=noreferrer>{html.escape(r['title'] or '?')}</a></td>"
                   f"<td>{html.escape(r['company'] or '')}</td><td>{html.escape(r['location'] or '')}</td>"
                   f"<td>{html.escape(ev['quote'][:220])}</td></tr>")
    return ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>decisions</title>"
            "<style>body{font:13px system-ui;margin:16px;background:#fff;color:#222}table{border-collapse:collapse;width:100%}"
            "td{border-bottom:1px solid #eee;padding:4px 6px;vertical-align:top}.accepted td:first-child{color:#0a7d32;font-weight:600}"
            ".uncertain td:first-child{color:#b26b00;font-weight:600}.rejected td:first-child{color:#999}</style>"
            f"<h3>решения ({len(rows)})</h3><table>{''.join(trs)}</table>")


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj):
        self._send(200, json.dumps(obj, ensure_ascii=False).encode(), "application/json")

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/vacancies", "/vacancies/"):
            return self._send(200, render_vacancies().encode(), "text/html; charset=utf-8")
        if path.endswith("/v3-jobs.json"):
            return self._json({"jobs": split_ats(board_payload()["jobs"])[1]})
        if path in ("/decisions", "/decisions/"):
            return self._send(200, render_decisions().encode(), "text/html; charset=utf-8")
        if path in ("/review", "/review/"):
            return self._send(200, (WEB / "static" / "review.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/api/review":
            return self._json(review.data())
        if path.startswith("/static/"):
            f = WEB / "static" / Path(path).name
            if f.is_file():
                ctype = {".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml", ".png": "image/png"}.get(f.suffix, "application/octet-stream")
                return self._send(200, f.read_bytes(), ctype)
        if path == "/api/board-marks":
            return self._send(200, MARKS.read_bytes() if MARKS.is_file() else b"{}", "application/json")
        if path.endswith("/source-triage.json"):
            return self._json({"sites": {}})
        if path == "/api/applied":
            return self._json({"applications": []})
        if path == "/api/company-suppress":
            return self._json({"version": 1, "companies": {}})
        if path == "/api/closed-urls":
            return self._json({"urls": {}})
        self._send(404, b"not found", "text/plain")

    def do_POST(self):
        path = self.path.split("?")[0]
        size = int(self.headers.get("Content-Length") or 0)
        if size > 1_000_000:
            return self._send(413, b"{}", "application/json")
        body = self.rfile.read(size)
        # a page from another site cannot send this content type or this origin without being refused here
        if self.headers.get("Content-Type") != "application/json" or self.headers.get("Origin") not in (None, f"http://{HOST}:{PORT}"):
            return self._send(403, b"{}", "application/json")
        if path == "/api/review":
            code, answer = review.save(body)
            return self._send(code, json.dumps(answer).encode(), "application/json")
        if path == "/api/board-marks":
            try:
                json.loads(body or b"{}")
            except ValueError:
                return self._send(400, b"{}", "application/json")
            MARKS.parent.mkdir(parents=True, exist_ok=True)
            MARKS.write_bytes(body or b"{}")
            return self._send(200, b"{}", "application/json")
        self._send(404, b"{}", "application/json")

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
