import unittest
from unittest import mock

from claude_scout import bridge
from claude_scout.channels.ats import ADAPTERS, Posting
from claude_scout.fetch.http import HttpClient, Response


class Bridge(unittest.TestCase):
    def test_all_sixteen_platforms_are_exposed(self):
        self.assertEqual(len(bridge.PLATFORMS), 16)
        self.assertEqual(set(bridge.fetchers()), set(ADAPTERS))

    def test_rows_have_the_flat_shape(self):
        posting = Posting("greenhouse", "acme", "7", "QA Engineer", "https://x.test/7", location="Warsaw", text="Manual testing")
        with mock.patch.dict(ADAPTERS, {"greenhouse": lambda client, slug, *extra: ([posting], "")}):
            rows, error = bridge.fetchers()["greenhouse"]("acme")
        self.assertEqual((rows, error), ([{"id": "7", "title": "QA Engineer", "location": "Warsaw",
                                           "description": "Manual testing", "url": "https://x.test/7"}], ""))

    def test_error_is_not_an_empty_board(self):
        with mock.patch.dict(ADAPTERS, {"lever": lambda client, slug, *extra: ([], "http 500")}):
            self.assertEqual(bridge.fetch_board("lever", "acme"), ([], "http 500"))

    def test_unknown_platform(self):
        self.assertEqual(bridge.fetch_board("nope", "x")[1], "unknown platform nope")


class HostGuard(unittest.TestCase):
    def test_excluded_host_is_never_requested(self):
        r = HttpClient().get("https://acme.peopleforce.io/careers")
        self.assertEqual((r.status, r.attempts), (0, 0))
        self.assertIn("not asked", r.error)
