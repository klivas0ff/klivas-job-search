"""SQLite store (architecture.md §7). Raw is append-only; decisions are versioned."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from claude_scout.core.contracts import Decision, Document, RawCandidate, SearchTask

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS run (
        run_id TEXT PRIMARY KEY, started_at TEXT NOT NULL, finished_at TEXT, status TEXT NOT NULL DEFAULT 'running',
        policy_version TEXT, note TEXT)""",
    """CREATE TABLE IF NOT EXISTS search_task (
        id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES run(run_id), channel TEXT NOT NULL, place TEXT,
        query TEXT, workplace_filter TEXT, reported_total INTEGER, pages_visited INTEGER, cards_seen INTEGER,
        unique_ids INTEGER, stop_reason TEXT NOT NULL, error TEXT, recorded_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS raw_candidate (
        id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES run(run_id), source TEXT NOT NULL,
        source_job_id TEXT NOT NULL, url TEXT NOT NULL, title TEXT, company TEXT, location TEXT, kind TEXT NOT NULL,
        meta_json TEXT, seen_at TEXT NOT NULL, UNIQUE(run_id, source, source_job_id))""",
    """CREATE TABLE IF NOT EXISTS document (
        id INTEGER PRIMARY KEY, url TEXT NOT NULL, sha256 TEXT NOT NULL, title TEXT, company TEXT, location TEXT,
        kind TEXT, source TEXT, text TEXT, structured_json TEXT, http_status INTEGER, fetched_at TEXT NOT NULL,
        UNIQUE(url, sha256))""",
    """CREATE TABLE IF NOT EXISTS decision (
        id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL REFERENCES document(id), policy_version TEXT NOT NULL,
        decision TEXT NOT NULL, reason_codes TEXT NOT NULL, evidence_json TEXT NOT NULL, workplace TEXT, country TEXT,
        decided_at TEXT NOT NULL, UNIQUE(document_id, policy_version))""",
    """CREATE TABLE IF NOT EXISTS ats_board (
        platform TEXT NOT NULL, slug TEXT NOT NULL, status TEXT NOT NULL, discovered_via TEXT, first_seen TEXT NOT NULL,
        last_checked TEXT, jobs_seen INTEGER DEFAULT 0, error TEXT, PRIMARY KEY(platform, slug))""",
    "CREATE TRIGGER IF NOT EXISTS raw_no_delete BEFORE DELETE ON raw_candidate BEGIN SELECT RAISE(ABORT, 'raw is append-only'); END",
    "CREATE TRIGGER IF NOT EXISTS raw_no_update BEFORE UPDATE ON raw_candidate BEGIN SELECT RAISE(ABORT, 'raw is append-only'); END",
]


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class Store:
    def __init__(self, path: Path | str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)  # state/ is not in Git
        self.conn = sqlite3.connect(str(path), timeout=60, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        with self.conn:
            for stmt in SCHEMA:
                self.conn.execute(stmt)

    def start_run(self, run_id: str, policy_version: str, note: str = "") -> None:
        with self.conn:
            self.conn.execute("INSERT INTO run(run_id, started_at, policy_version, note) VALUES (?,?,?,?)",
                              (run_id, now(), policy_version, note))

    def finish_run(self, run_id: str) -> str:
        incomplete = self.conn.execute(
            "SELECT COUNT(*) FROM search_task WHERE run_id=? AND stop_reason NOT IN ('exhausted','repeated')",
            (run_id,)).fetchone()[0]
        status = "partial" if incomplete else "complete"
        with self.conn:
            self.conn.execute("UPDATE run SET finished_at=?, status=? WHERE run_id=?", (now(), status, run_id))
        return status

    def record_task(self, t: SearchTask) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO search_task(run_id, channel, place, query, workplace_filter, reported_total, pages_visited,"
                " cards_seen, unique_ids, stop_reason, error, recorded_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (t.run_id, t.channel, t.place, t.query, t.workplace_filter, t.reported_total, t.pages_visited,
                 t.cards_seen, t.unique_ids, t.stop_reason, t.error, now()))

    def add_raw(self, r: RawCandidate) -> bool:
        with self.conn:
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO raw_candidate(run_id, source, source_job_id, url, title, company, location, kind,"
                " meta_json, seen_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (r.run_id, r.source, r.source_job_id, r.url, r.title, r.company, r.location, r.kind,
                 json.dumps(r.meta, ensure_ascii=False), now()))
        return cur.rowcount == 1

    def add_raw_many(self, rows) -> int:
        """Append one board's raw listings with a single durable commit."""
        stamp = now()
        values = [(r.run_id, r.source, r.source_job_id, r.url, r.title, r.company,
                   r.location, r.kind, json.dumps(r.meta, ensure_ascii=False), stamp) for r in rows]
        before = self.conn.total_changes
        with self.conn:
            self.conn.executemany(
                "INSERT OR IGNORE INTO raw_candidate(run_id, source, source_job_id, url, title, company, location, kind,"
                " meta_json, seen_at) VALUES (?,?,?,?,?,?,?,?,?,?)", values)
        return self.conn.total_changes - before

    def add_document(self, d: Document) -> int:
        digest = hashlib.sha256(f"{d.title}\n{d.location}\n{d.text}".encode("utf-8")).hexdigest()
        with self.conn:
            self.conn.execute(
                "INSERT OR IGNORE INTO document(url, sha256, title, company, location, kind, source, text, structured_json,"
                " http_status, fetched_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (d.url, digest, d.title, d.company, d.location, d.kind, d.source, d.text,
                 json.dumps(d.structured, ensure_ascii=False), d.http_status, now()))
        return self.conn.execute("SELECT id FROM document WHERE url=? AND sha256=?", (d.url, digest)).fetchone()[0]

    def add_decision(self, document_id: int, dec: Decision) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO decision(document_id, policy_version, decision, reason_codes, evidence_json,"
                " workplace, country, decided_at) VALUES (?,?,?,?,?,?,?,?)",
                (document_id, dec.policy_version, dec.decision, json.dumps(dec.reason_codes),
                 json.dumps([e.__dict__ for e in dec.evidence], ensure_ascii=False), dec.workplace, dec.country, now()))

    def upsert_board(self, platform: str, slug: str, status: str, discovered_via: str = "", jobs_seen: int = 0,
                     error: str = "") -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO ats_board(platform, slug, status, discovered_via, first_seen, last_checked, jobs_seen, error)"
                " VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(platform, slug) DO UPDATE SET status=excluded.status,"
                " last_checked=excluded.last_checked, jobs_seen=excluded.jobs_seen, error=excluded.error",
                (platform, slug, status, discovered_via, now(), now(), jobs_seen, error))
