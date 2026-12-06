import tempfile
import unittest
from pathlib import Path

from catalog import discover_boards
from discover import from_apply_url, from_career_html, from_index
from groupkey import prefer_poland, role_key
from showcase import showcase
from store import connect, save_pipeline_candidate, save_pipeline_task


class StageTests(unittest.TestCase):
    def test_three_discovery_paths_find_ashby(self) -> None:
        url = "https://jobs.ashbyhq.com/acme/123"
        self.assertEqual(from_apply_url(url), ("ashby", "acme"))
        self.assertIn(("ashby", "acme"), from_career_html('<a href="https://jobs.ashbyhq.com/acme">jobs</a>'))
        self.assertIn(("ashby", "acme"), from_index(url))
        self.assertEqual(role_key("Acme", "QA Engineer (Banking)"), role_key("Acme", "QA Engineer (Banking)"))
        self.assertNotEqual(role_key("Acme", "QA Engineer (Banking)"), role_key("Acme", "QA Engineer (Fin DB)"))

    def test_poland_variant_hides_other_countries_on_the_page_only(self) -> None:
        rows = [
            {"company": "acme", "title": "Senior QA", "location": "Warsaw"},
            {"company": "acme", "title": "Senior QA", "location": "Madrid"},
            {"company": "beta", "title": "QA Engineer (Banking)", "location": "Berlin"},
            {"company": "beta", "title": "QA Engineer (Fin DB)", "location": "Paris"},
        ]
        kept = prefer_poland(rows)
        self.assertEqual([row["location"] for row in kept if row["company"] == "acme"], ["Warsaw"])
        self.assertEqual(len([row for row in kept if row["company"] == "beta"]), 2)

    def test_failed_board_keeps_the_published_row(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            conn = connect(Path(folder) / "results.sqlite")
            save_pipeline_task(conn, {
                "task_id": "old:g", "run_id": "old", "query_id": "greenhouse", "query": "acme",
                "requested_country": "unscoped", "source": "greenhouse", "coverage": "SUCCESS",
                "stop_reason": "exhausted", "reported_total": 1, "pages_visited": 1, "cards_seen": 1,
                "unique_ids": 1, "details_missing": 0, "http_ok": 1, "http_429": 0, "created_at": "2026-11-30T00:00:00Z",
            })
            save_pipeline_candidate(conn, {
                "run_id": "old", "source": "greenhouse", "source_job_id": "1", "canonical_url": "https://example.test/1",
                "company": "acme", "title": "Senior QA", "raw_location": "Warsaw", "raw_description": "Remote from Poland.",
                "matched_queries": '["Q01"]', "decision": "accepted", "workplace": "remote",
                "reason_codes": '["accepted:remote_europe"]', "evidence": "[]", "published": 1, "hold_reason": "accept",
            })
            save_pipeline_task(conn, {
                "task_id": "new:li", "run_id": "new", "query_id": "Q01-Q05", "query": "linkedin",
                "requested_country": "Poland", "source": "linkedin", "coverage": "BLOCKED",
                "stop_reason": "lease_holder_claude", "reported_total": 0, "pages_visited": 0, "cards_seen": 0,
                "unique_ids": 0, "details_missing": 0, "http_ok": 0, "http_429": 0, "created_at": "2026-11-30T01:00:00Z",
            })
            conn.execute(
                """
                INSERT INTO ats_board (platform, slug, status, error_code, last_checked, last_ok_at, jobs_seen, first_run_id, discovered_via)
                VALUES ('greenhouse', 'acme', 'error', 'URLError', '2026-11-30T01:00:00Z', '2026-11-30T00:00:00Z', 0, 'old', 'apply')
                """
            )
            conn.commit()
            tasks, rows = showcase(conn)
            self.assertTrue(any(task["coverage"] == "BLOCKED" for task in tasks))
            self.assertEqual(rows[0]["title"], "Senior QA")
            self.assertTrue(rows[0]["carried"])
            self.assertTrue(discover_boards("https://jobs.ashbyhq.com/acme/1"))


if __name__ == "__main__":
    unittest.main()
