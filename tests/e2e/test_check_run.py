"""Scenarios of the Check stage, in each of the three samples."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import unittest

from conversation import SAMPLES, git_log, make_sample, play, remove, write
from test_review_run import OPTIONS, TO_REVIEW, builder, fixtures, git, reviewer
from test_start_run import REQUEST, SLUG

LINT = "test -f cart/lint.txt"
FAILED = "#1 [check]  the command lint failed (test -f cart/lint.txt, exit 1)"


class Check(object):
    kind = None

    def setUp(self):
        self.base, self.path = make_sample(self.kind)

    def tearDown(self):
        remove(self.base)

    def config(self, text):
        write(self.path, ".claude/temper.config.yaml", text)
        git(self.path, "add", ".claude/temper.config.yaml")
        git(self.path, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "config")

    def play(self, answers, build=None, review=None):
        self.questions = []
        return play(self.path, fixtures(review or reviewer(), build), TO_REVIEW + list(answers) + [("approval-3", 1)], request=REQUEST,
                    questions=self.questions)

    def box(self, t, which=-1):
        shows = [e[1] for e in t if e[0] == "show" and "━━ Temper · Check · done ━━" in e[1]]
        text = shows[which][shows[which].index("━━ Temper · Check · done ━━"):]
        return text[:text.index("\n━━━━━━") + 7]

    def ledger(self):
        with open(os.path.join(self.path, ".temper", "ledger.jsonl"), encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def gates(self):
        with open(os.path.join(self.path, ".temper", "gates.json"), encoding="utf-8") as f:
            return [r for r in json.load(f)["rows"] if r["stage"] == "check"]

    def test_check_summary(self):
        t = self.play([])
        box = self.box(t)
        command = [r for r in self.ledger() if r["kind"] == "baseline"][0]["command"]
        # The guard of the tests compares the names of the test reports: make test writes none; Gradle writes none
        # when its test task is up to date (the tests ran on this code before); Maven writes them each time.
        passed = "           [pass] no test of the project was deleted or lost a test\n"
        unmeasured = "           [not measured] no test of the project was deleted or lost a\n             test\n"
        guard = passed if self.kind in ("maven", "typescript") else unmeasured  # node --test writes its report
        if self.kind == "gradle" and passed in box:
            guard = passed
        for part in (" Stage 5 of 6      the CLI, no model      ",
                     " Ran       test: %s, exit 0, " % command,
                     " Checks    [pass] the tests of your project pass (test)\n"
                     "           [pass] each file that the run changed is in a commit\n" + guard +
                     "           [pass] each decision record that the run changed has its tag\n"
                     "           [not measured] coverage, lint, security: not run, because\n"
                     "             .claude/temper.config.yaml has no such command\n"
                     "             (check.commands)\n",
                     " To set    Temper did not run coverage, lint, security:",
                     " Baseline  your project's tests passed before any change"):
            self.assertIn(" ".join(part.split()), " ".join(box.split()))  # a long command wraps where it fits
        self.assertTrue(all(len(line) <= 74 for line in box.splitlines()), box)
        self.assertEqual([(r["id"], r["command"], r["exit"]) for r in self.ledger() if r["kind"] == "check"],
                         [("test", command, 0)])

    def test_failed_command_asks_after_the_first_repair(self):
        """The first repair of a failed command starts by rule; when it changes no file, the question comes."""
        self.config("check.commands:\n  lint: %s\n" % LINT)
        t = self.play([("findings", 1), ("findings", "the lint rule is new")])
        self.assertEqual([(e[1], e[2]) for e in t if e[0] == "ask"][2], ("findings", OPTIONS[1:]))
        auto = [e[1] for e in t if e[0] == "show" and "Temper · Check · repair by rule: each finding can be repaired."
                in e[1]]
        self.assertIn(" Next      Repair 1, then Review reads the change again\n", auto[0])
        self.assertIn("Check found 1 command that failed:\n  %s" % FAILED, self.questions[2])
        self.assertNotIn("━━", self.questions[2])  # the box came alone before it
        ask = [e for e in t if e[0] == "ask"][2]
        self.assertIn("━━ Temper · Check · done ━━", t[t.index(ask) - 1][1])
        self.assertIn("Why do you accept #1?", self.questions[3])
        box = self.box(t)
        self.assertIn("[fail] the lint command passes (lint) (accepted by you)\n", box)
        self.assertIn(" Ran       test: ", box)
        self.assertIn("\n           lint: test -f cart/lint.txt, exit 1, ", box)
        self.assertIn("#1 [check] the command lint failed (test -f cart/lint.txt, exit 1): accepted by you: the lint "
                      "rule is new", " ".join(box.split()))
        self.assertEqual([r["accepted"] for r in self.gates() if r["result"] == "fail"], [True])

    def test_a_red_suite_is_named_at_approval_3(self):
        """The person accepted a failed test command: approval 3 and Finish name the red suite."""
        self.config("check.commands:\n  test: test ! -f cart/limit.txt\n")
        t = self.play([("findings", 1), ("findings", "the old suite is wrong")])
        line = "The tests of your project fail on this branch (test ! -f cart/limit.txt, exit 1): accepted by you."
        approval = [q for q in self.questions if q.startswith("Approve the result of ")][0]
        self.assertTrue(approval.endswith("\n" + line), approval)
        finish = [e[1] for e in t if e[0] == "show" and "━━ Temper · Finish · done ━━" in e[1]][-1]
        self.assertIn("           Review  0 findings, 0 repairs", finish)  # the finding of Check is not one of Review
        self.assertIn("           Check   1 of 4 commands, 1 failed, 1 repair", finish)  # its repair is one of Check
        self.assertIn(" Tests     fail on this branch (test ! -f cart/limit.txt, exit 1):\n"
                      "           accepted by you\n", finish)

    def test_no_red_line_when_the_suite_passes(self):
        t = self.play([])
        approval = [q for q in self.questions if q.startswith("Approve the result of ")][0]
        self.assertNotIn("fail on this branch", approval)
        finish = [e[1] for e in t if e[0] == "show" and "━━ Temper · Finish · done ━━" in e[1]][-1]
        self.assertNotIn(" Tests ", finish)

    def test_repair_of_a_failed_command(self):
        self.config("check.commands:\n  lint: %s\n" % LINT)
        review = reviewer()
        t = self.play([], build=builder(repairs=[[("cart/lint.txt", "ok\n")]]), review=review)  # no question
        self.assertEqual(len(review.prompts), 2)
        self.assertIn("This is the review after repair 1.", review.prompts[1])
        self.assertIn("#1 [check] the command lint failed (test -f cart/lint.txt, exit 1): repaired in repair 1 ",
                      " ".join(self.box(t).split()))
        self.assertIn("[pass] the lint command passes (lint)\n", self.box(t))
        self.assertTrue(git_log(self.path)[0].startswith("fix(%s): repair of: " % SLUG), git_log(self.path))
        self.assertEqual([r["exit"] for r in self.ledger() if r["kind"] == "check" and r["id"] == "lint"], [1, 0])


for _kind in SAMPLES:
    _name = "Check" + _kind.capitalize()
    globals()[_name] = type(_name, (Check, unittest.TestCase), {"kind": _kind})


if __name__ == "__main__":
    unittest.main()
