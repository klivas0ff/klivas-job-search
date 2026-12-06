import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "data" / "results.sqlite"


def connect(path: Path | None = None) -> sqlite3.Connection:
    target = path or DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS raw_candidate (
            source_id TEXT NOT NULL,
            source_job_id TEXT NOT NULL,
            url TEXT,
            company TEXT,
            title TEXT,
            location TEXT,
            description TEXT,
            run_id TEXT,
            fetched_at TEXT,
            PRIMARY KEY (source_id, source_job_id)
        );
        CREATE TABLE IF NOT EXISTS decision (
            source_id TEXT NOT NULL,
            source_job_id TEXT NOT NULL,
            policy_version TEXT,
            decision TEXT,
            work_mode TEXT,
            reason_codes TEXT,
            evidence TEXT,
            sort_rank INTEGER,
            decided_at TEXT,
            PRIMARY KEY (source_id, source_job_id)
        );
        CREATE TABLE IF NOT EXISTS pipeline_task (
            task_id TEXT PRIMARY KEY,
            run_id TEXT,
            query_id TEXT,
            query TEXT,
            requested_country TEXT,
            source TEXT,
            coverage TEXT,
            stop_reason TEXT,
            reported_total INTEGER,
            pages_visited INTEGER,
            cards_seen INTEGER,
            unique_ids INTEGER,
            details_missing INTEGER,
            http_ok INTEGER,
            http_429 INTEGER,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS pipeline_candidate (
            run_id TEXT NOT NULL,
            source TEXT NOT NULL,
            source_job_id TEXT NOT NULL,
            canonical_url TEXT,
            company TEXT,
            title TEXT,
            raw_location TEXT,
            raw_description TEXT,
            matched_queries TEXT,
            decision TEXT,
            workplace TEXT,
            reason_codes TEXT,
            evidence TEXT,
            published INTEGER,
            hold_reason TEXT,
            PRIMARY KEY (run_id, source, source_job_id)
        );
        CREATE TABLE IF NOT EXISTS ats_board (
            platform TEXT NOT NULL,
            slug TEXT NOT NULL,
            status TEXT,
            error_code TEXT,
            last_checked TEXT,
            last_ok_at TEXT,
            jobs_seen INTEGER,
            first_run_id TEXT,
            discovered_via TEXT,
            PRIMARY KEY (platform, slug)
        );
        CREATE TABLE IF NOT EXISTS search_task (
            task_id TEXT PRIMARY KEY,
            run_id TEXT,
            source_id TEXT,
            query TEXT,
            reported_total INTEGER,
            pages_visited INTEGER,
            cards_seen INTEGER,
            unique_ids INTEGER,
            details_missing INTEGER,
            stop_reason TEXT,
            error TEXT,
            created_at TEXT
        );
        """
    )
    return conn


def save_raw(conn: sqlite3.Connection, row: dict) -> None:
    conn.execute(
        """
        INSERT INTO raw_candidate (
            source_id, source_job_id, url, company, title, location, description, run_id, fetched_at
        ) VALUES (
            :source_id, :source_job_id, :url, :company, :title, :location, :description, :run_id, :fetched_at
        )
        ON CONFLICT(source_id, source_job_id) DO UPDATE SET
            url=excluded.url, company=excluded.company, title=excluded.title,
            location=excluded.location, description=excluded.description,
            run_id=excluded.run_id, fetched_at=excluded.fetched_at
        """,
        row,
    )


def save_decision(conn: sqlite3.Connection, row: dict) -> None:
    conn.execute(
        """
        INSERT INTO decision (
            source_id, source_job_id, policy_version, decision, work_mode,
            reason_codes, evidence, sort_rank, decided_at
        ) VALUES (
            :source_id, :source_job_id, :policy_version, :decision, :work_mode,
            :reason_codes, :evidence, :sort_rank, :decided_at
        )
        ON CONFLICT(source_id, source_job_id) DO UPDATE SET
            policy_version=excluded.policy_version, decision=excluded.decision,
            work_mode=excluded.work_mode, reason_codes=excluded.reason_codes,
            evidence=excluded.evidence, sort_rank=excluded.sort_rank, decided_at=excluded.decided_at
        """,
        row,
    )


def save_task(conn: sqlite3.Connection, row: dict) -> None:
    conn.execute(
        """
        INSERT INTO search_task (
            task_id, run_id, source_id, query, reported_total, pages_visited, cards_seen,
            unique_ids, details_missing, stop_reason, error, created_at
        ) VALUES (
            :task_id, :run_id, :source_id, :query, :reported_total, :pages_visited, :cards_seen,
            :unique_ids, :details_missing, :stop_reason, :error, :created_at
        )
        ON CONFLICT(task_id) DO UPDATE SET
            reported_total=excluded.reported_total, pages_visited=excluded.pages_visited,
            cards_seen=excluded.cards_seen, unique_ids=excluded.unique_ids,
            details_missing=excluded.details_missing, stop_reason=excluded.stop_reason,
            error=excluded.error
        """,
        row,
    )


def list_rows(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            """
            SELECT raw_candidate.*, decision.policy_version, decision.decision, decision.work_mode,
                   decision.reason_codes, decision.evidence, decision.sort_rank
            FROM raw_candidate
            LEFT JOIN decision USING (source_id, source_job_id)
            ORDER BY COALESCE(decision.sort_rank, 9), raw_candidate.company, raw_candidate.title
            """
        )
    )


def list_tasks(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return list(conn.execute("SELECT * FROM search_task ORDER BY created_at"))


def save_pipeline_task(conn: sqlite3.Connection, row: dict) -> None:
    conn.execute(
        """
        INSERT INTO pipeline_task (
            task_id, run_id, query_id, query, requested_country, source, coverage, stop_reason,
            reported_total, pages_visited, cards_seen, unique_ids, details_missing, http_ok, http_429, created_at
        ) VALUES (
            :task_id, :run_id, :query_id, :query, :requested_country, :source, :coverage, :stop_reason,
            :reported_total, :pages_visited, :cards_seen, :unique_ids, :details_missing, :http_ok, :http_429, :created_at
        )
        """,
        row,
    )


def save_pipeline_candidate(conn: sqlite3.Connection, row: dict) -> None:
    conn.execute(
        """
        INSERT INTO pipeline_candidate (
            run_id, source, source_job_id, canonical_url, company, title, raw_location, raw_description,
            matched_queries, decision, workplace, reason_codes, evidence, published, hold_reason
        ) VALUES (
            :run_id, :source, :source_job_id, :canonical_url, :company, :title, :raw_location, :raw_description,
            :matched_queries, :decision, :workplace, :reason_codes, :evidence, :published, :hold_reason
        )
        """,
        row,
    )


def remember_board(conn: sqlite3.Connection, row: dict) -> bool:
    existing = conn.execute(
        "SELECT first_run_id FROM ats_board WHERE platform = ? AND slug = ?",
        (row["platform"], row["slug"]),
    ).fetchone()
    first = existing["first_run_id"] if existing else row["run_id"]
    conn.execute(
        """
        INSERT INTO ats_board (
            platform, slug, status, error_code, last_checked, last_ok_at, jobs_seen, first_run_id, discovered_via
        ) VALUES (
            :platform, :slug, :status, :error_code, :last_checked, :last_ok_at, :jobs_seen, :first_run_id, :discovered_via
        )
        ON CONFLICT(platform, slug) DO UPDATE SET
            status=excluded.status, error_code=excluded.error_code, last_checked=excluded.last_checked,
            last_ok_at=COALESCE(excluded.last_ok_at, ats_board.last_ok_at),
            jobs_seen=excluded.jobs_seen, discovered_via=excluded.discovered_via
        """,
        {**row, "first_run_id": first},
    )
    return existing is None


def board_counts(conn: sqlite3.Connection, run_id: str) -> dict:
    known = conn.execute("SELECT COUNT(*) AS n FROM ats_board").fetchone()["n"]
    fresh = conn.execute("SELECT COUNT(*) AS n FROM ats_board WHERE first_run_id = ?", (run_id,)).fetchone()["n"]
    failed = conn.execute("SELECT COUNT(*) AS n FROM ats_board WHERE status = 'error'").fetchone()["n"]
    return {"boards_known": known, "boards_new": fresh, "boards_error": failed}


def latest_pipeline(conn: sqlite3.Connection) -> tuple[list[sqlite3.Row], list[sqlite3.Row]]:
    run_id = conn.execute("SELECT run_id FROM pipeline_task ORDER BY created_at DESC LIMIT 1").fetchone()
    if run_id is None:
        return [], []
    tasks = list(conn.execute("SELECT * FROM pipeline_task WHERE run_id = ? ORDER BY query_id", (run_id["run_id"],)))
    rows = list(
        conn.execute(
            "SELECT * FROM pipeline_candidate WHERE run_id = ? ORDER BY published DESC, company, title",
            (run_id["run_id"],),
        )
    )
    return tasks, rows
