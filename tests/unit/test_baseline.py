"""The baseline: the project's own test suite, one time, in the background."""
import json
import os
import sys
import time
import unittest

from clihelp import ROOT, Project, stop_baseline

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import baseline  # noqa: E402


def wait_for(p, seconds=30):
    end = time.time() + seconds
    while time.time() < end:
        record = baseline.load(p.path)
        if record and record["status"] != "running":
            return record
        time.sleep(0.1)
    raise AssertionError("the baseline did not end")


class FindCommand(unittest.TestCase):
    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.remove()

    def test_finds_the_test_command(self):
        self.assertIsNone(baseline.find_command(self.p.path))
        self.p.write("Makefile", "build:\n\ttrue\ntest:\n\ttrue\n")
        self.assertEqual(baseline.find_command(self.p.path), "make test")
        self.p.write("pytest.ini", "[pytest]\n")
        self.assertEqual(baseline.find_command(self.p.path), "python3 -m pytest -q")
        self.p.write("build.gradle.kts", "")
        self.assertEqual(baseline.find_command(self.p.path), "gradle test")
        self.p.write("gradlew", "")
        self.assertEqual(baseline.find_command(self.p.path), "./gradlew test")
        self.p.write("pom.xml", "<project/>")
        self.assertEqual(baseline.find_command(self.p.path), "mvn -q test")
        self.p.write("package.json", json.dumps({"scripts": {"build": "tsc"}}))
        self.assertEqual(baseline.find_command(self.p.path), "mvn -q test")
        self.p.write("package.json", json.dumps({"scripts": {"test": "jest"}}))
        self.assertEqual(baseline.find_command(self.p.path), "npm test")

    def test_maven_with_failsafe_runs_verify(self):
        """A Maven project with the failsafe plugin runs verify, so that the integration tests run."""
        self.p.write("pom.xml", "<project><build><plugins><plugin><artifactId>maven-failsafe-plugin</artifactId>"
                                "</plugin></plugins></build></project>")
        self.assertEqual(baseline.find_command(self.p.path), "mvn -q verify")

    def test_the_kinds_of_test_that_a_command_does_not_run(self):
        """The summary of Check names each kind of test that the test command does not run."""
        self.assertEqual(baseline.not_run(self.p.path, "mvn -q test"), [])
        self.p.write("src/test/java/a/CartIT.java", "class CartIT {}")
        self.assertEqual(baseline.not_run(self.p.path, "mvn -q test"),
                         ["the integration tests of the project (files named *IT.java): mvn -q test does not run them"])
        self.assertEqual(baseline.not_run(self.p.path, "mvn -q verify"), [])
        self.assertEqual(baseline.not_run(self.p.path, "make test"), [])

    def test_a_makefile_with_no_test_target_is_not_a_test_command(self):
        self.p.write("Makefile", "build:\n\ttrue\ntesting:\n\ttrue\n")
        self.assertIsNone(baseline.find_command(self.p.path))

    def test_a_broken_package_json_is_not_a_test_command(self):
        self.p.write("package.json", "{ not json")
        self.assertIsNone(baseline.find_command(self.p.path))

    def test_only_the_root_is_searched(self):
        self.p.write("sub/pom.xml", "<project/>")
        self.assertIsNone(baseline.find_command(self.p.path))


class Output(unittest.TestCase):
    def test_failing_lines(self):
        text = "ok 1\nnot ok 2 - x\nFAIL: test_a\nall fine\nERROR in b\n✗ c\n✕ d\n"
        self.assertEqual(baseline.failing_lines(text),
                         ["not ok 2 - x", "FAIL: test_a", "ERROR in b", "✗ c", "✕ d"])

    def test_at_most_200_failing_lines_are_kept(self):
        self.assertEqual(len(baseline.failing_lines("FAIL x\n" * 300)), 200)

    def test_compare_ignores_digits(self):
        self.assertEqual(baseline.compare_form("FAIL test_a (0.12 s) line 42"),
                         baseline.compare_form("FAIL test_a (3.40 s) line 7"))

    def test_a_run_that_passed_has_no_failing_lines(self):
        """A real run (2026-12-08): the ERROR log lines of a passing suite were kept as its failing lines."""
        text = "12:00 ERROR c.b.Skipper : skip reason=UNREADABLE\nTests run: 9, Failures: 0\n"
        self.assertEqual(baseline.lines_of_failure(0, text), [])
        self.assertEqual(baseline.lines_of_failure(1, text), ["12:00 ERROR c.b.Skipper : skip reason=UNREADABLE"])

    def test_coverage_number(self):
        self.assertEqual(baseline.coverage_number("lines 50%\nTOTAL 71.5 %\n"), 71.5)
        self.assertEqual(baseline.coverage_number("TOTAL 80%"), 80.0)
        self.assertIsNone(baseline.coverage_number("no number here"))


class SameFailure(unittest.TestCase):
    RED = {"status": "failed", "failing_lines": ["[ERROR] Non-resolvable parent POM: 8.0.40", "[ERROR] Help 1"]}

    def test_a_run_with_only_the_lines_of_the_baseline(self):
        out = "[ERROR] Non-resolvable parent POM: 8.0.40\n[ERROR] Help 1\nother\n"
        self.assertTrue(baseline.same_failure(self.RED, 1, out))

    def test_a_run_with_a_line_of_its_own_is_a_red(self):
        out = "[ERROR] Help 1\n[ERROR] CartTest.limit:42 expected 10 but was 11\n"
        self.assertFalse(baseline.same_failure(self.RED, 1, out))

    def test_a_different_test_number_is_a_different_test(self):
        record = {"status": "failed", "failing_lines": ["FAILED t.py::test_case_2 - AssertionError"]}
        self.assertFalse(baseline.same_failure(record, 1, "FAILED t.py::test_case_3 - AssertionError\n"))

    def test_a_run_with_no_failing_line_is_a_red(self):
        self.assertFalse(baseline.same_failure(self.RED, 1, "expected 10\n"))

    def test_a_baseline_that_passed_or_a_run_that_passed(self):
        self.assertFalse(baseline.same_failure(dict(self.RED, status="passed"), 1, "[ERROR] Help 1\n"))
        self.assertFalse(baseline.same_failure(self.RED, 0, "[ERROR] Help 1\n"))
        self.assertFalse(baseline.same_failure(None, 1, "[ERROR] Help 1\n"))

    def test_the_question_says_the_rule(self):
        text = baseline.red_text(dict(self.RED, command="mvn -q test", exit=1))
        self.assertEqual(text.splitlines()[1], "A test of this run that fails with only these lines is not a red. "
                                               "If the lines show that the project cannot build here, repair "
                                               "that first.")


class Line(unittest.TestCase):
    def test_the_line_says_what_the_baseline_is(self):
        passed = {"status": "passed", "command": "make test", "seconds": 1.2, "exit": 0, "failing_lines": [],
                  "coverage": None}
        self.assertEqual(baseline.line(passed), "your project's tests passed before any change (make test, 1 s)")
        failed = dict(passed, status="failed", exit=2, failing_lines=["a", "b", "c"], coverage=71.0)
        self.assertEqual(baseline.line(failed), "your project's tests failed before any change "
                                                "(make test, exit 2, 3 failing lines), coverage 71%")
        self.assertEqual(baseline.line(None), "no test command was found in your project")
        self.assertIn("run now", baseline.line(dict(passed, status="running")))


class Baseline(unittest.TestCase):
    def setUp(self):
        self.p = Project()

    def tearDown(self):
        stop_baseline(self.p.path)
        self.p.remove()

    def test_no_command_is_none(self):
        baseline.start(self.p.path, None, None, "abc")
        record = baseline.load(self.p.path)
        self.assertEqual(record["status"], "none")
        self.assertIsNone(record["command"])

    def test_starts_in_the_background(self):
        begin = time.time()
        baseline.start(self.p.path, "sleep 2; echo done", None, "abc")
        self.assertLess(time.time() - begin, 1.5)
        self.assertEqual(baseline.load(self.p.path)["status"], "running")
        record = wait_for(self.p)
        self.assertEqual(record["status"], "passed")
        self.assertGreaterEqual(record["seconds"], 2)

    def test_a_red_suite_keeps_the_exit_code_and_the_failing_lines(self):
        baseline.start(self.p.path, "echo 'FAIL test_a'; echo fine; exit 3", None, "abc")
        record = wait_for(self.p)
        self.assertEqual(record["status"], "failed")
        self.assertEqual(record["exit"], 3)
        self.assertEqual(record["failing_lines"], ["FAIL test_a"])
        self.assertEqual(record["commit"], "abc")
        self.assertEqual(record["command"], "echo 'FAIL test_a'; echo fine; exit 3")

    def test_baseline_json_holds_each_field(self):
        baseline.start(self.p.path, "true", "echo 'TOTAL 64%'", "abc")
        record = wait_for(self.p)
        for key in ("pid", "status", "commit", "command", "exit", "seconds", "failing_lines", "coverage"):
            self.assertIn(key, record)
        self.assertEqual(record["coverage"], 64.0)

    def test_a_coverage_command_that_is_the_test_command_runs_one_time(self):
        command = "echo run >> runs.txt; echo 'TOTAL 64%'"
        baseline.start(self.p.path, command, command, "abc")
        record = wait_for(self.p)
        self.assertEqual(record["coverage"], 64.0)
        with open(self.p.file("runs.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "run\n")
        with open(self.p.file(".temper/ledger.jsonl"), encoding="utf-8") as f:
            self.assertEqual([json.loads(l)["id"] for l in f], ["test"])

    def test_a_found_command_runs_at_check_only_when_it_passed_before_the_change(self):
        """A real run measured no lint while the poms had spotless: a found command that passes here is used."""
        from temper_lib import check, detect
        self.p.write("package.json", '{"scripts": {}}')
        baseline.start(self.p.path, "true", None, "abc", {"lint": "true", "security": "exit 2"})
        end = time.time() + 30
        while time.time() < end and any("exit" not in f for f in baseline.load(self.p.path)["found"].values()):
            time.sleep(0.1)
        record = baseline.load(self.p.path)
        self.assertEqual(baseline.found(self.p.path), {"lint": "true"})
        self.assertEqual(baseline.found_failed(record), [("security", "exit 2", 2)])
        self.assertIn("found in the build files and passed, so Check runs them: lint (true)", baseline.line(record))
        self.assertIn("security (exit 2, found in the build files) failed (exit 2) before any change, so Check does "
                      "not run it", baseline.line(record))
        self.assertIn("it failed (exit 2) before any change, so Temper did not run it",
                      " ".join(detect.how_to_set(self.p.path, ["security"])))
        commands = dict(check.commands(self.p.path, {"test_command": "true"}))
        self.assertEqual((commands["lint"], commands["security"]), ("true", None))
        self.p.write(".claude/temper.config.yaml", "check.commands:\n  lint: make lint\n")
        self.assertEqual(dict(check.commands(self.p.path, {"test_command": "true"}))["lint"], "make lint")

    def test_the_run_is_a_line_of_the_ledger(self):
        baseline.start(self.p.path, "true", None, "abc")
        wait_for(self.p)
        with open(self.p.file(".temper/ledger.jsonl"), encoding="utf-8") as f:
            lines = [json.loads(l) for l in f]
        self.assertEqual([(l["kind"], l["command"], l["exit"]) for l in lines], [("baseline", "true", 0)])

    def test_died(self):
        baseline.start(self.p.path, "sleep 30", None, "abc")
        end = time.time() + 10
        while baseline.load(self.p.path).get("pid") is None and time.time() < end:
            time.sleep(0.05)
        stop_baseline(self.p.path)
        time.sleep(0.3)
        self.assertEqual(baseline.load(self.p.path)["status"], "died")
        self.assertTrue(baseline.counts_as_none(baseline.load(self.p.path)))

    def test_start_runs_the_baseline_of_the_project(self):
        self.p.write("Makefile", "test:\n\t@echo 'FAIL one'; exit 1\n")
        result = self.p.run("start", "--stdin", stdin="hello")
        self.assertEqual(result.returncode, 0, result.stdout)
        record = wait_for(self.p)
        self.assertEqual((record["command"], record["status"]), ("make test", "failed"))
        with open(self.p.file(".temper/state.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["test_command"], "make test")


if __name__ == "__main__":
    unittest.main()


class Wait(unittest.TestCase):
    """Before the approval that lifts the hold, the CLI waits for a baseline that runs."""

    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.remove()

    def test_waits_until_the_tests_end(self):
        baseline.start(self.p.path, "sleep 1; true", None, None)
        record, waited = baseline.wait(self.p.path, 30)
        self.assertEqual((record["status"], waited), ("passed", True))
        self.assertEqual(baseline.wait(self.p.path, 30)[1], False)

    def test_after_the_limit_the_tests_stop_and_the_record_is_died(self):
        baseline.start(self.p.path, "sleep 30", None, None)
        end = time.time() + 20
        while not baseline.load(self.p.path)["pid"] and time.time() < end:
            time.sleep(0.05)
        pid = baseline.load(self.p.path)["pid"]
        record, _ = baseline.wait(self.p.path, 1)
        self.assertEqual(record["status"], "died")
        self.assertEqual(baseline.load(self.p.path)["status"], "died")
        time.sleep(0.3)
        self.assertFalse(baseline._alive(pid))
        self.assertTrue(baseline.counts_as_none(record))

    def test_a_command_in_the_foreground(self):
        baseline.start(self.p.path, None, None, "abc")
        record = baseline.run_now(self.p.path, "echo 'FAIL one'; exit 3")
        self.assertEqual((record["status"], record["exit"], record["command"]), ("failed", 3, "echo 'FAIL one'; exit 3"))
        self.assertEqual(record["failing_lines"], ["FAIL one"])
        self.assertEqual(record["commit"], "abc")
        self.assertEqual(baseline.run_now(self.p.path, "true")["status"], "passed")

    def test_the_question_text_for_each_status(self):
        red = {"status": "failed", "command": "npm test", "exit": 1, "failing_lines": ["a", "b", "c"]}
        self.assertEqual(baseline.red_text(red).splitlines()[0], "The test suite of the project is red on the "
                                                                 "code as it is (npm test, exit 1, 3 failing lines).")
        self.assertEqual(baseline.red_text({"status": "none", "command": None}),
                         "No test command was found in your project.")
        self.assertEqual(baseline.red_text({"status": "died", "command": "mvn -q test"}),
                         "The test suite of the project ended with no result (mvn -q test).")
