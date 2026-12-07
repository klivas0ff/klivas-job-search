import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scout.http_client import HttpClient


class SearchRuntime(unittest.TestCase):
    def test_saved_page_can_be_loaded_by_merge(self):
        from scout.jobs_fresh import load_page
        from scout.v2_page import write_v2
        payload = {'jobs': [], 'posts': [], 'boards': [], 'companies': []}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            write_v2(path / 'v2.html', payload)
            with mock.patch('scout.jobs_fresh.OUT', path):
                self.assertEqual(load_page(), payload)

    def test_intermittent_linkedin_rate_limits_end_the_channel(self):
        from scout.search_b import collect_linkedin
        with mock.patch('scout.search_b.li_search', side_effect=[([], 429), ([], 200), ([], 429)]) as search, mock.patch('scout.search_b.time.sleep'):
            rows, report = collect_linkedin(HttpClient(), {}, places=['Poland'], words=['Product Manager', 'Project Manager'])
        self.assertEqual(search.call_count, 3)
        self.assertEqual(report[-1]['stop_reason'], 'rate_limited')

    def test_pm_feed_candidates_are_retained(self):
        from scout.v2_live import feeds
        role = {'exclude': [], 'phrases': ['program manager'], 'tokens': [], 'stubs': []}
        with mock.patch('scout.role_filter.is_qa_mode', return_value=False):
            client = mock.Mock()
            client.get.return_value = {'status': 200, 'body': json.dumps([{'position': 'Program Manager', 'url': 'https://example.com/job/1', 'location': 'Remote, Poland', 'company': 'Example'}])}
            rows, _ = feeds(client, role)
        self.assertEqual(len(rows), 3)
        self.assertTrue(all('search=qa' not in call.args[0] for call in client.get.call_args_list))


if __name__ == '__main__':
    unittest.main()
