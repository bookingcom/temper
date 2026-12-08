"""The runner of the tests, tests/run.py: its progress line."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import run  # noqa: E402  (tests/run.py)


class Progress(unittest.TestCase):
    def test_the_progress_line(self):
        self.assertEqual(run.progress_line(250, 690, 0, 190), "250/690 tests done, 0 failed, 3m 10s")
        self.assertEqual(run.progress_line(50, 1043, 2, 59), "50/1043 tests done, 2 failed, 0m 59s")

    def test_a_line_every_50_tests_and_at_the_end(self):
        self.assertEqual([n for n in range(1, 121) if run.shows_progress(n, 120)], [50, 100, 120])
        self.assertEqual([n for n in range(1, 31) if run.shows_progress(n, 30)], [30])
