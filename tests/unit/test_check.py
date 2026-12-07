"""The Check stage: the commands of the project, the compare with the baseline, the rows (SPEC 6.6)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "plugin", "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from clihelp import Project  # noqa: E402
from temper_lib import check, gates  # noqa: E402

PASSED = {"status": "passed", "command": "make test", "failing_lines": [], "coverage": 70.0}
RED = {"status": "failed", "command": "make test", "failing_lines": ["FAIL: test_old (12 s)"], "coverage": None}
NONE = {"status": "none", "command": None, "failing_lines": [], "coverage": None}


class Check(unittest.TestCase):
    def setUp(self):
        self.project = Project()

    def tearDown(self):
        self.project.remove()

    def test_commands(self):
        self.project.write(".claude/temper.config.yaml", "check.commands:\n  lint: flake8\n")
        found = check.commands(self.project.path, {"test_command": "make test"})
        self.assertEqual(found, [("test", "make test"), ("coverage", None), ("lint", "flake8"), ("security", None)])

    def test_the_test_command_of_the_run_also_with_a_test_in_the_config(self):
        self.project.write(".claude/temper.config.yaml", "check.commands:\n  test: npm test\n")
        found = dict(check.commands(self.project.path, {"test_command": "npm test -- --typed"}))
        self.assertEqual(found["test"], "npm test -- --typed")

    def test_a_command_that_is_not_set_is_not_measured(self):
        self.assertEqual(check.judge("lint", None, None, "", PASSED)[0], "not measured")

    def test_no_test_command_is_not_measured(self):
        self.assertEqual(check.judge("test", None, None, "", NONE)[0], "not measured")
        died = dict(PASSED, status="died")
        self.assertEqual(check.judge("test", "make test", None, "", died)[0], "not measured")

    def test_a_command_passes_when_it_exits_0(self):
        self.assertEqual(check.judge("lint", "flake8", 0, "", PASSED)[0], "pass")
        result, detail = check.judge("security", "bandit -r .", 1, "issue", PASSED)
        self.assertEqual(result, "fail")
        self.assertEqual(detail, "the command security failed (bandit -r ., exit 1)")

    def test_red_baseline_compare(self):
        same = check.judge("test", "make test", 1, "ok\nFAIL: test_old (3 s)\n", RED)
        self.assertEqual(same, ("pass", "each failing line was a failing line of the baseline"))
        new = check.judge("test", "make test", 1, "FAIL: test_old (3 s)\nFAIL: test_new\n", RED)
        self.assertEqual(new, ("fail", "the command test failed (make test, exit 1), with a failing line that was "
                                       "not red in the baseline: FAIL: test_new"))
        self.assertEqual(check.judge("test", "make test", 1, "FAIL: test_old\n", PASSED)[0], "fail")

    def test_coverage(self):
        self.assertEqual(check.judge("coverage", "make cov", 0, "TOTAL 71%", PASSED), ("pass", "71% (baseline 70%)"))
        self.assertEqual(check.judge("coverage", "make cov", 0, "TOTAL 70%", PASSED)[0], "pass")
        self.assertEqual(check.judge("coverage", "make cov", 0, "TOTAL 65.5%", PASSED),
                         ("fail", "coverage is 65.5%, below the baseline 70% (make cov)"))
        self.assertEqual(check.judge("coverage", "make cov", 0, "no number", PASSED)[0], "not measured")
        self.assertEqual(check.judge("coverage", "make cov", 0, "TOTAL 80%", RED)[0], "not measured")
        self.assertEqual(check.judge("coverage", "make cov", 2, "TOTAL 80%", PASSED)[0], "fail")


class Rows(unittest.TestCase):
    def setUp(self):
        self.project = Project()
        self.project.write("Makefile", "test:\n\ttrue\nlint:\n\tfalse\n")
        self.project.write(".claude/temper.config.yaml", "check.commands:\n  lint: make lint\n")

    def tearDown(self):
        self.project.remove()

    def state(self):
        return {"slug": "s", "stage": "check", "test_command": "make test", "findings": [], "times": [],
                "review_repairs": []}

    def test_each_row(self):
        state = self.state()
        check.run(self.project.path, state, PASSED)
        rows = [(r["result"], r["check"]) for r in gates.rows(self.project.path) if r["stage"] == "check"]
        self.assertEqual(rows, [("pass", "the tests of your project pass (test)"),
                                ("not measured", "coverage is not below the baseline (coverage)"),
                                ("fail", "the lint command passes (lint)"),
                                ("not measured", "the security command passes (security)")])
        self.assertEqual([(f["number"], f["source"], f["check"], f["claim"]) for f in state["findings"]],
                         [(1, "check", "lint", "the command lint failed (make lint, exit 2)")])

    def test_a_failed_command_that_fails_again_keeps_its_finding(self):
        state = self.state()
        check.run(self.project.path, state, PASSED)
        check.run(self.project.path, state, PASSED)
        self.assertEqual(len(state["findings"]), 1)

    def test_a_command_that_passes_now_repairs_its_finding(self):
        state = self.state()
        check.run(self.project.path, state, PASSED)
        state["review_repairs"] = [{"n": 1, "for": [1], "commit": "abc", "files": 1}]
        self.project.write("Makefile", "test:\n\ttrue\nlint:\n\ttrue\n")
        check.run(self.project.path, state, PASSED)
        self.assertEqual((state["findings"][0]["status"], state["findings"][0]["repaired_by"]), ("repaired", 1))

    def test_an_accepted_command_is_not_asked_again(self):
        state = self.state()
        check.run(self.project.path, state, PASSED)
        state["findings"][0].update(status="accepted", reason="the lint is new")
        gates.accept(self.project.path, "check", state["findings"][0]["row"])
        check.run(self.project.path, state, PASSED)
        self.assertEqual([f["status"] for f in state["findings"]], ["accepted"])
        self.assertEqual(gates.blocking(self.project.path), [])


if __name__ == "__main__":
    unittest.main()
