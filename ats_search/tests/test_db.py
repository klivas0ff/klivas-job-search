from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from claude_scout.core.contracts import Document, RawCandidate, SearchTask
from claude_scout.core.db import Store
from claude_scout.policy.decide import POLICY_VERSION, decide


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "t.sqlite")
        self.store.start_run("r1", POLICY_VERSION)

    def tearDown(self):
        self.store.conn.close()
        self.tmp.cleanup()

    def test_raw_is_append_only(self):
        self.assertTrue(self.store.add_raw(RawCandidate("r1", "ats", "42", "https://x/42", "Junior QA")))
        self.assertFalse(self.store.add_raw(RawCandidate("r1", "ats", "42", "https://x/42")))
        with self.assertRaises(sqlite3.DatabaseError):
            with self.store.conn:
                self.store.conn.execute("DELETE FROM raw_candidate")
        with self.assertRaises(sqlite3.DatabaseError):
            with self.store.conn:
                self.store.conn.execute("UPDATE raw_candidate SET title='x'")

    def test_batch_keeps_deduplication_and_existing_evidence(self):
        rows = [RawCandidate('r1', 'ats', '1', 'https://x/1', 'Original'),
                RawCandidate('r1', 'ats', '2', 'https://x/2', 'Second')]
        self.assertEqual(self.store.add_raw_many(rows), 2)
        self.assertEqual(self.store.add_raw_many([RawCandidate('r1', 'ats', '1', 'https://x/1', 'Replacement')]), 0)
        saved = self.store.conn.execute('SELECT title FROM raw_candidate ORDER BY source_job_id').fetchall()
        self.assertEqual([r['title'] for r in saved], ['Original', 'Second'])
        with self.assertRaises(sqlite3.DatabaseError):
            self.store.conn.execute('DELETE FROM raw_candidate')

    def test_partial_run_when_task_not_exhausted(self):
        self.store.record_task(SearchTask("r1", "ats", "Poland", "QA", stop_reason="exhausted"))
        self.store.record_task(SearchTask("r1", "ats", "Norway", "QA", stop_reason="rate_limited"))
        self.assertEqual(self.store.finish_run("r1"), "partial")

    def test_complete_run(self):
        self.store.record_task(SearchTask("r1", "ats", "greenhouse:acme", stop_reason="exhausted"))
        self.assertEqual(self.store.finish_run("r1"), "complete")

    def test_document_and_decision_roundtrip(self):
        doc = Document("https://x/1", "Senior QA Engineer", location="Remote, Poland", text="Manual testing. Remote.")
        doc_id = self.store.add_document(doc)
        self.assertEqual(doc_id, self.store.add_document(doc))
        self.store.add_decision(doc_id, decide(doc))
        row = self.store.conn.execute("SELECT decision, reason_codes FROM decision").fetchone()
        self.assertEqual(row["decision"], "accepted")


if __name__ == "__main__":
    unittest.main()
