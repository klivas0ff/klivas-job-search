import json
import tempfile
import unittest
from pathlib import Path

from claude_scout.web import review


class Review(unittest.TestCase):
    def test_mark_is_saved_changed_and_cleared(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self.assertEqual(review.save(json.dumps({"url": "https://x/1", "mark": "wrong", "comment": "remote"}).encode(), d)[0], 200)
            self.assertEqual(review.data(d)["marks"]["https://x/1"]["mark"], "wrong")
            review.save(json.dumps({"url": "https://x/1", "mark": "", "comment": ""}).encode(), d)
            self.assertEqual(review.data(d)["marks"], {})

    def test_bad_input_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            for body in (b"x", b'{"url":"javascript:1","mark":"ok"}', b'{"url":"https://x","mark":"delete"}'):
                self.assertEqual(review.save(body, Path(d))[0], 400)
