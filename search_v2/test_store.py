import tempfile
import unittest
from pathlib import Path

from store import connect, list_rows, save_decision, save_raw, save_task


class StoreTests(unittest.TestCase):
    def test_second_run_keeps_the_first_row(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            conn = connect(Path(folder) / "results.sqlite")
            raw = {
                "source_id": "greenhouse",
                "source_job_id": "1",
                "url": "https://example.test/1",
                "company": "canonical",
                "title": "QA",
                "location": "Remote",
                "description": "first",
                "run_id": "run-1",
                "fetched_at": "2026-11-30T00:00:00Z",
            }
            save_raw(conn, raw)
            save_decision(conn, {
                "source_id": "greenhouse",
                "source_job_id": "1",
                "policy_version": "cursor-policy-2",
                "decision": "uncertain",
                "work_mode": "remote",
                "reason_codes": "[]",
                "evidence": "[]",
                "sort_rank": 8,
                "decided_at": "2026-11-30T00:00:00Z",
            })
            save_task(conn, {
                "task_id": "run-1:canonical",
                "run_id": "run-1",
                "source_id": "greenhouse",
                "query": "canonical",
                "reported_total": 1,
                "pages_visited": 1,
                "cards_seen": 1,
                "unique_ids": 1,
                "details_missing": 0,
                "stop_reason": "exhausted",
                "error": "",
                "created_at": "2026-11-30T00:00:00Z",
            })
            raw["run_id"] = "run-2"
            raw["description"] = "second"
            save_raw(conn, raw)
            conn.commit()
            rows = list_rows(conn)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["description"], "second")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM search_task").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
