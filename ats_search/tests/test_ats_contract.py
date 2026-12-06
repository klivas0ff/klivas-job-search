from __future__ import annotations

import unittest

from claude_scout.channels import ats


class FakeClient:
    def __init__(self, payload):
        self.payload = payload

    def get(self, url, limit=0, headers=None):
        import json
        from claude_scout.fetch.http import Response
        if isinstance(self.payload, Exception):
            return Response(url, 503, "", "http 503")
        return Response(url, 200, json.dumps(self.payload))


class AtsContract(unittest.TestCase):
    def test_greenhouse_shape(self):
        posts, err = ats.greenhouse(FakeClient({"jobs": [{"id": 7, "title": "Senior QA Engineer",
            "absolute_url": "https://boards.greenhouse.io/acme/jobs/7", "location": {"name": "Warsaw, Poland"},
            "content": "&lt;p&gt;Manual testing.&lt;/p&gt;&lt;p&gt;Hybrid.&lt;/p&gt;", "updated_at": "2026-11-29"}]}), "acme")
        self.assertEqual(err, "")
        self.assertEqual(posts[0].job_id, "7")
        self.assertEqual(posts[0].text, "Manual testing.\nHybrid.")

    def test_ashby_remote_flag(self):
        posts, _ = ats.ashby(FakeClient({"jobs": [{"id": "a", "title": "QA Lead", "jobUrl": "u", "location": "Remote",
                                                   "isRemote": True, "descriptionPlain": "x"}]}), "acme")
        self.assertEqual(posts[0].workplace, "remote")

    def test_error_is_not_empty(self):
        posts, err = ats.lever(FakeClient(Exception()), "acme")
        self.assertEqual(posts, [])
        self.assertEqual(err, "http 503")

    def test_large_board_is_not_cut_off(self):
        import json
        from claude_scout.fetch.http import Response
        body = json.dumps({"jobs": [{"id": 1, "title": "QA", "absolute_url": "u", "content": "x" * 3_000_000}]})

        class Truncating:
            def get(self, url, limit=2_000_000, headers=None):
                return Response(url, 200, body[:limit])

        posts, err = ats.greenhouse(Truncating(), "big")
        self.assertEqual((len(posts), err), (1, ""))

    def test_boards_in_apply_links(self):
        text = ("Apply at https://jobs.ashbyhq.com/acme/123 or https://boards.greenhouse.io/beta/jobs/9 "
                "or https://apply.workable.com/gamma/j/ABC and https://jobs.lever.co/delta/uuid")
        self.assertEqual(ats.boards_in(text), {("ashby", "acme"), ("greenhouse", "beta"), ("workable", "gamma"), ("lever", "delta")})


if __name__ == "__main__":
    unittest.main()
