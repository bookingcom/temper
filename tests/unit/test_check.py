"""The Check stage: the commands of the project, the compare with the baseline, the rows."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "plugin", "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from clihelp import Project  # noqa: E402
from temper_lib import check, gates  # noqa: E402

PASSED = {"status": "passed", "command": "make test", "failed_tests": [], "coverage": 70.0}
RED = {"status": "failed", "command": "make test", "reports": True, "failed_tests": ["t.old"], "coverage": None}
NONE = {"status": "none", "command": None, "failed_tests": [], "coverage": None}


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
        """The failed tests of the reports decide, never the console text."""
        same = check.judge("test", "make test", 1, "FAIL: test_new\n", RED, run={"tests": 3, "failed": [["t.old", "x"]]})
        self.assertEqual(same, ("pass", "each failed test failed in the baseline"))
        new = check.judge("test", "make test", 1, "", RED, run={"tests": 3, "failed": [["t.old", "x"], ["t.new", "y"]]})
        self.assertEqual(new, ("fail", "the command test failed (make test, exit 1), with a failed test that did not "
                                       "fail in the baseline: t.new"))
        for record, run in ((dict(RED, reports=False), {"tests": 0}), (RED, {"tests": 3})):  # no name: no guess
            self.assertEqual(check.judge("test", "make test", 1, "FAIL: x\n", record, run=run)[0], "not measured")
        self.assertEqual(check.judge("test", "make test", 1, "FAIL: test_old\n", PASSED)[0], "fail")

    def test_coverage(self):
        self.assertEqual(check.judge("coverage", "make cov", 0, "", PASSED, 71), ("pass", "71% (baseline 70%)"))
        self.assertEqual(check.judge("coverage", "make cov", 0, "", PASSED, 70)[0], "pass")
        self.assertEqual(check.judge("coverage", "make cov", 0, "", PASSED, 65.5),
                         ("fail", "coverage is 65.5%, below the baseline 70% (make cov)"))
        self.assertEqual(check.judge("coverage", "make cov", 0, "TOTAL 99%", PASSED),  # a percent of the output
                         ("not measured", "the command wrote no coverage report that Temper reads (JaCoCo, Cobertura, "
                                          "lcov, Istanbul)"))
        self.assertEqual(check.judge("coverage", "make cov", 0, "", RED, 80)[0], "not measured")
        self.assertEqual(check.judge("coverage", "make cov", 2, "", PASSED, 80)[0], "fail")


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

    def test_a_coverage_command_that_is_the_test_command_runs_one_time(self):
        self.project.write("Makefile", "test:\n\techo run >> runs.txt; printf 'LF:100\\nLH:72\\n' > lcov.info\n")
        self.project.write(".claude/temper.config.yaml", "check.commands:\n  test: make test\n  coverage: make test\n")
        state = dict(self.state(), test_command="make test")
        check.run(self.project.path, state, PASSED)
        with open(self.project.file("runs.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "run\n")  # one run, not two
        coverage = [r for r in state["check_results"] if r["name"] == "coverage"][0]
        self.assertEqual((coverage["result"], coverage["detail"]),
                         ("pass", "72% (baseline 70%); from the test run, the same command"))

    def test_a_test_run_that_ran_no_test_fails(self):
        """The Check run of the test command follows the rule of the runs that must pass (the owner, 2026-12-15)."""
        self.assertEqual(check.judge("test", "make test", 1, "", PASSED, run={"exit": 1, "no_report": True}),
                         ("fail", "the command test ran no test (make test): it wrote no new test report, and the "
                                  "baseline wrote reports"))
        self.assertEqual(check.judge("test", "make test", 1, "", PASSED, run={"exit": 1, "no_test": True})[1],
                         "the command test ran no test (make test): each test was skipped")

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


class Guards(unittest.TestCase):
    """The rows that the CLI judges with git only."""

    def setUp(self):
        import subprocess
        self.project = Project()
        self.git = lambda *a: subprocess.run(["git", "-C", self.project.path, "-c", "user.name=T", "-c",
                                              "user.email=t@example.invalid"] + list(a), check=True,
                                             capture_output=True, text=True).stdout.strip()
        self.project.write("Makefile", "test:\n\ttrue\n")
        self.project.write("tests/test_fx.py", "def test_a():\n    pass\n\ndef test_b():\n    pass\n")
        self.project.write(".gitignore", ".temper/\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "start")
        self.state = {"slug": "s", "stage": "check", "test_command": "make test", "findings": [], "times": [],
                      "review_repairs": [], "base": self.git("rev-parse", "HEAD"), "start_dirty": {}}

    def tearDown(self):
        self.project.remove()

    def rows(self):
        return dict((r["check"], r["result"]) for r in gates.rows(self.project.path) if r["stage"] == "check")

    def test_a_file_of_the_run_that_no_commit_holds_fails(self):
        """A real run (2026-12-08): a shared test base was only in the work tree, and the test run passed there."""
        self.project.write("tests/base.py", "class Base: pass\n")
        state = dict(self.state, green_test={"commit": self.git("rev-parse", "HEAD"), "exit": 0, "seconds": 1,
                                              "after": "repair 1"})
        results = check.run(self.project.path, state, PASSED)
        self.assertEqual(self.rows()[check.ROW["committed"]], "fail")
        self.assertIsNone([r for r in results if r["name"] == "test"][0]["reused"])
        self.assertIn("tests/base.py", [f["claim"] for f in state["findings"] if f["check"] == "committed"][0])

    def test_a_deleted_test_fails_and_a_kept_one_passes(self):
        check.run(self.project.path, self.state, PASSED)
        self.assertEqual(self.rows()[check.ROW["tests"]], "not measured")  # make test writes no report
        self.assertEqual(self.rows()[check.ROW["committed"]], "pass")
        os.remove(self.project.file("tests/test_fx.py"))
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "drop")
        check.run(self.project.path, self.state, PASSED)
        self.assertEqual(self.rows()[check.ROW["tests"]], "fail")

    def test_a_changed_decision_record_needs_its_tag(self):
        """Git is the truth for files: each record that the commits change, and each record that a new record
        supersedes (its header Supersedes:), needs the tag changes or supersedes in plan.md."""
        self.project.write("docs/decisions/0009-bind.md", "# 9\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "record")
        state = dict(self.state, base=self.git("rev-parse", "HEAD"), route="full")
        intent = "## Decision records\n- `docs/decisions/0009-bind.md` [obeys]: x\n- New decision record: y\n"
        self.project.write(".temper/specs/s/intent.md", intent)
        self.project.write(".temper/specs/s/plan.md", "## Groups\n")
        self.assertEqual(check.record_problems(self.project.path, state), [])
        self.project.write("docs/decisions/0020-new.md", "# 20\n\n- Supersedes: `docs/decisions/0009-bind.md`\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "new")
        self.assertEqual(check.record_problems(self.project.path, state), [
            "docs/decisions/0009-bind.md: the run changes this decision record, and plan.md does not tag it "
            "[changes] or [supersedes]"])
        check.run(self.project.path, state, PASSED)
        self.assertEqual(self.rows()[check.ROW["records"]], "fail")
        self.project.write(".temper/specs/s/plan.md", "## Decision records\n- `docs/decisions/0009-bind.md` "
                                                       "[supersedes]: the new record replaces it\n")
        self.assertEqual(check.record_problems(self.project.path, state), [])
        self.project.write("docs/decisions/0021-more.md", "# 21\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "more")
        self.assertEqual(check.record_problems(self.project.path, state), [
            "the run adds 2 decision record(s) (docs/decisions/0020-new.md, docs/decisions/0021-more.md), and the "
            "intent asks for 1 (New decision record:)"])

    def test_a_command_that_is_not_set_says_why_and_how(self):
        check.run(self.project.path, self.state, PASSED)
        text = check.summary(self.project.path, self.state)
        self.assertIn("[not measured] coverage, lint, security: not run, because", text)
        self.assertIn(" To set    Temper did not run coverage, lint, security:", text)
        self.assertEqual(check.unset_names(self.state), ["coverage", "lint", "security"])


if __name__ == "__main__":
    unittest.main()
