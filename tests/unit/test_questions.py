"""The rules of each question: two to four options, and a question that waits stays."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import sys
import unittest

from clihelp import ROOT, Project
from test_cli import INTENT

sys.path.insert(0, os.path.join(ROOT, "tests", "e2e"))
from conversation import Unexpected, check_ask  # noqa: E402


def options(n):
    """n options, the first one a way on (tests/unit/forward.py)."""
    return [{"label": "Go on" if i == 0 else "Stop", "description": "d"} for i in range(n)]


class Questions(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.assertEqual(self.p.run("start", "--stdin", stdin="hello").returncode, 0)
        self.p.next()
        self.p.write(".temper/specs/hello/intent.md", INTENT)
        self.assertEqual(self.p.run("agent-done", "intent").returncode, 0)

    def tearDown(self):
        self.p.remove()

    def test_each_question_has_two_to_four_options(self):
        """The player of each scenario of tests/e2e/ checks each question with check_ask; here, its rule, and the
        two menus of an approval."""
        for n in (2, 3, 4):
            check_ask({"id": "x", "free_text": False, "options": options(n)})
        for n in (0, 1, 5):
            with self.assertRaises(Unexpected):
                check_ask({"id": "x", "free_text": False, "options": options(n)})
        with self.assertRaises(Unexpected):
            check_ask({"id": "x", "questions": [{"options": options(2)}, {"options": options(5)}]})
        check_ask({"id": "x", "free_text": True, "options": []})
        first = self.p.next()["ask"]
        check_ask(first)
        self.assertEqual(self.p.run("answer", "approval-1", str(len(first["options"]))).returncode, 0)
        check_ask(self.p.next()["ask"])

    def test_a_waiting_question_stays(self):
        ask = self.p.next()["ask"]
        self.assertEqual(self.p.next()["ask"], ask)
        refused = self.p.run("answer", "approval-2", "1")
        self.assertNotEqual(refused.returncode, 0)
        self.assertNotEqual(self.p.run("agent-done", "plan").returncode, 0)
        self.assertEqual(self.p.next()["ask"], ask)


if __name__ == "__main__":
    unittest.main()
