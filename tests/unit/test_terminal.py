"""terminal.py: the stage count of a route (SPEC 9: a summary counts the stages of its route)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "plugin", "scripts"))
from temper_lib import terminal  # noqa: E402


class Terminal(unittest.TestCase):
    def test_stage_count(self):
        self.assertEqual(terminal.stage_number({"route": "full"}, "review"), (4, 6))
        self.assertEqual(terminal.stage_number({"route": "bug"}, "rca"), (1, 5))
        self.assertEqual(terminal.stage_number({"route": "bug"}, "fix"), (2, 5))
        self.assertEqual(terminal.stage_number({"route": "bug"}, "finish"), (5, 5))
        self.assertEqual(terminal.stage_number({}, "intent"), (1, 6))

    def test_a_word_longer_than_a_line_breaks_after_a_dot_or_a_slash(self):
        lines = terminal.wrap("test: %s" % "python3 -m unittest tests.test_cart.CartTest.test_the_same_code_two_times_counts_one_time", 2)
        self.assertEqual(lines, ["test: python3 -m unittest", "  tests.test_cart.CartTest.",
                                 "  test_the_same_code_two_times_counts_one_time"])
        self.assertTrue(all(len(line) <= terminal.WIDTH for line in lines))

    def test_a_box_names_its_stage_and_count(self):
        box = terminal.summary("Fix", 2, 5, "fix", "sonnet", 70, "commit abc: 1 file", [("pass", "x")], [], "Review")
        self.assertTrue(box.startswith("━━ Temper · Fix · done ━━\n Stage 2 of 5      agent: fix (sonnet)      1 min"))


if __name__ == "__main__":
    unittest.main()
