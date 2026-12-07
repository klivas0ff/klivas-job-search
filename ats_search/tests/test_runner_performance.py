from collections import deque
from pathlib import Path
from threading import Event
import sqlite3
import tempfile
import unittest
from unittest import mock

from claude_scout.runner import run_ats
from claude_scout.channels.ats import Posting


class StreamingRunner(unittest.TestCase):
    def test_resume_defers_errors_without_losing_them(self):
        from claude_scout.core.db import Store
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'state.sqlite'
            store = Store(path)
            store.upsert_board('fake', 'failed', 'error')
            store.conn.close()
            seeds = [('fake', 'failed', 'seed'), ('fake', 'new', 'seed')]
            self.assertEqual(run_ats.prioritize_unread(seeds, path), [seeds[1], seeds[0]])

    def test_slow_board_does_not_block_later_boards(self):
        release = Event()
        def reader(item):
            if item == 'slow' and not release.wait(2):
                raise AssertionError('Later boards were blocked behind the slow board')
            return item
        queue = deque(['slow', 1, 2, 3, 4, 5])
        results = run_ats.completed_boards(queue, reader, workers=2, limit=6)
        try:
            fast = [next(results) for _ in range(5)]
            self.assertEqual(set(fast), {1, 2, 3, 4, 5})
        finally:
            release.set()
        self.assertEqual(list(results), ['slow'])

    def test_discovered_boards_and_cap_are_respected(self):
        queue = deque([1, 2])
        results = run_ats.completed_boards(queue, lambda item: item, workers=1, limit=3)
        first = next(results)
        queue.extend([3, 4, 5])
        self.assertEqual(set([first] + list(results)), {1, 2, 3})
        self.assertEqual(list(queue), [4, 5])

    def test_failed_decision_does_not_mark_board_complete(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            posting = Posting('fake', 'acme', '1', 'QA Engineer', 'https://example.test/1', text='Manual testing.')
            with mock.patch.object(run_ats, 'ROOT', root), mock.patch.object(run_ats, 'ADAPTERS', {'fake': lambda *args: ([posting], '')}), mock.patch.object(run_ats, 'qa_family', return_value=True), mock.patch.object(run_ats, 'decide', side_effect=ValueError('interrupted')):
                with self.assertRaises(ValueError):
                    run_ats.run([('fake', 'acme', 'seed')], root / 'state.sqlite', 1, workers=1, pause=0)
            with sqlite3.connect(root / 'state.sqlite') as conn:
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM ats_board').fetchone()[0], 0)
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM raw_candidate').fetchone()[0], 1)
