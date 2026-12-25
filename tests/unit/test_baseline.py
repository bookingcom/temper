"""The baseline: the project's own test suite, one time, in the background."""
import isolate  # noqa: F401  (first: no test reads the user file)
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
        self.assertEqual(baseline.find_command(self.p.path), "npm test -- --json --outputFile=.temper/reports/jest.json")
        # the tool of the lockfile; one call of Vitest or Jest gets its report option, more commands get none
        self.p.write("package.json", json.dumps({"scripts": {"test": "vitest run"}}))
        self.p.write("pnpm-lock.yaml", "")
        self.assertEqual(baseline.find_command(self.p.path), "pnpm run test --reporter=default --reporter=junit "
                                                             "--outputFile.junit=.temper/reports/vitest.xml")
        self.p.write("package.json", json.dumps({"scripts": {"test": "jest && eslint ."}}))
        self.assertEqual(baseline.find_command(self.p.path), "pnpm run test")
        os.remove(self.p.file("pnpm-lock.yaml"))
        self.p.write("bun.lock", "")
        self.p.write("package.json", json.dumps({"scripts": {"test": "node --test"}}))
        self.assertEqual(baseline.find_command(self.p.path), "bun run test --test-reporter=spec --test-reporter=junit --test-reporter-destination=stdout --test-reporter-destination=.temper/reports/node.xml")
        os.remove(self.p.file("bun.lock"))
        self.p.write("yarn.lock", "")
        self.assertEqual(baseline.find_command(self.p.path), "yarn run test --test-reporter=spec --test-reporter=junit --test-reporter-destination=stdout --test-reporter-destination=.temper/reports/node.xml")
        # after a path or a pattern, node gives the options to the tests and writes no report: no option
        self.p.write("package.json", json.dumps({"scripts": {"test": "node --test 'test/**/*.test.ts'"}}))
        self.assertEqual(baseline.find_command(self.p.path), "yarn run test")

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


class GradleTasks(unittest.TestCase):
    def test_the_baseline_asks_gradle_for_its_tasks(self):
        """The separate process of the baseline runs `gradlew tasks --all -q` one time, keeps the task names, and adds
        the command of each task that Temper knows as a found command."""
        p = Project()
        try:
            p.write("build.gradle", "")
            p.write("gradlew", "#!/bin/sh\necho 'Verification tasks'\necho 'jacocoTestReport - the report'\n"
                               "echo 'spotlessCheck - the format'\n")
            os.chmod(p.file("gradlew"), 0o755)
            record = {"found": {}}
            baseline._gradle_tasks(p.path, record)
            self.assertEqual(record["gradle_tasks"], ["jacocoTestReport", "spotlessCheck"])
            self.assertEqual(record["found"], {"coverage": {"command": "./gradlew jacocoTestReport"},
                                               "lint": {"command": "./gradlew spotlessCheck"}})
        finally:
            p.remove()


class Output(unittest.TestCase):
    def test_compare_ignores_digits(self):
        self.assertEqual(baseline.compare_form("FAIL test_a (0.12 s) line 42"),
                         baseline.compare_form("FAIL test_a (3.40 s) line 7"))

    def test_a_baseline_keeps_no_console_line(self):
        """A real run (2026-12-08): the ERROR log lines of a passing suite were kept as its failing lines."""
        text = "12:00 ERROR c.b.Skipper : skip reason=UNREADABLE\nTests run: 9, Failures: 0\n"
        of = baseline._of({"exit": 1, "seconds": 1, "tests": 2, "failed": [["t.a", "x"]]}, text)
        self.assertEqual((of["failed_tests"], of["reports"], "UNREADABLE" in str(of)), (["t.a"], True, False))

    def test_coverage_comes_from_a_report_file_not_from_the_output(self):
        """A percent in the output is text: Temper reads only a coverage report that the command wrote."""
        self.assertFalse(hasattr(baseline, "coverage_number"))
        p = Project()
        try:
            self.assertIsNone(baseline.coverage_of(p.path, "TOTAL 80%", {}))
        finally:
            p.remove()


class SameFailure(unittest.TestCase):
    RED = {"status": "failed", "reports": False, "log": ".temper/logs/baseline.log"}

    def test_the_question_says_the_rule(self):
        text = baseline.red_text(dict(self.RED, command="mvn -q test", exit=1))
        self.assertEqual(text.splitlines()[1], "A test run of this run whose failed tests each fail here too is "
                                               "not a red. If its full output (.temper/logs/baseline.log) shows "
                                               "that the project cannot build here, repair that first.")


class Line(unittest.TestCase):
    def test_the_line_says_what_the_baseline_is(self):
        passed = {"status": "passed", "command": "make test", "seconds": 1.2, "exit": 0, "failed_tests": [],
                  "coverage": None}
        self.assertEqual(baseline.line(passed), "your project's tests passed before any change (make test, 1 s)")
        failed = dict(passed, status="failed", exit=2, reports=True, failed_tests=["a", "b", "c"], coverage=71.0)
        self.assertEqual(baseline.line(failed), "your project's tests failed before any change "
                                                "(make test, exit 2, 3 failed tests in its reports), coverage 71%")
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

    def test_a_red_suite_keeps_the_exit_code_and_no_console_line(self):
        baseline.start(self.p.path, "echo 'FAIL test_a'; echo fine; exit 3", None, "abc")
        record = wait_for(self.p)
        self.assertEqual(record["status"], "failed")
        self.assertEqual(record["exit"], 3)
        self.assertEqual((record["failed_tests"], record["reports"]), ([], False))
        self.assertEqual(record["commit"], "abc")
        self.assertEqual(record["command"], "echo 'FAIL test_a'; echo fine; exit 3")

    def test_baseline_json_holds_each_field(self):
        baseline.start(self.p.path, "true", "printf 'LF:100\\nLH:64\\n' > lcov.info", "abc")
        record = wait_for(self.p)
        for key in ("pid", "status", "commit", "command", "exit", "seconds", "failed_tests", "coverage"):
            self.assertIn(key, record)
        self.assertEqual(record["coverage"], 64.0)

    def test_a_coverage_command_that_is_the_test_command_runs_one_time(self):
        command = "echo run >> runs.txt; printf 'LF:100\\nLH:64\\n' > lcov.info"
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
        self.p.next()  # the first run here asks about the commands first: Use them
        record = wait_for(self.p)
        self.assertEqual((record["command"], record["status"]), ("make test", "failed"))
        with open(self.p.file(".temper/state.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["test_command"], "make test")


class AgainOnScreen(unittest.TestCase):
    def test_the_baseline_again_shows_its_line_while_it_runs(self):
        """A real run (2026-12-15): the baseline ran again for 204 s at the start of Build, and the screen kept the
        line of the last question."""
        p = Project()
        try:
            os.makedirs(p.file(".temper"), exist_ok=True)
            baseline.again(p.path, "cp .temper/show.txt seen.txt", "abc")
            with open(p.file("seen.txt"), encoding="utf-8") as f:
                self.assertTrue(f.read().startswith("Temper · Baseline · runs again on the start of the branch · "
                                                    "cp .temper/show.txt seen.txt · started "))
        finally:
            p.remove()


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
        self.assertEqual(record["failed_tests"], [])
        self.assertEqual(record["commit"], "abc")
        self.assertEqual(baseline.run_now(self.p.path, "true")["status"], "passed")

    def test_the_question_text_for_each_status(self):
        red = {"status": "failed", "command": "npm test", "exit": 1, "reports": True, "failed_tests": ["a", "b", "c"]}
        self.assertEqual(baseline.red_text(red).splitlines()[0], "The test suite of the project is red on the "
                                                                 "code as it is (npm test, exit 1, 3 failed tests in "
                                                                 "its reports).")
        self.assertEqual(baseline.red_text({"status": "none", "command": None}),
                         "No test command was found in your project.")
        self.assertEqual(baseline.red_text({"status": "died", "command": "mvn -q test"}),
                         "The test suite of the project ended with no result (mvn -q test).")


class UntrackedFailed(unittest.TestCase):
    """A real run (2026-12-16): the test files of an abandoned run made the baseline red; the question names them."""

    def test_failed_tests_in_files_that_git_does_not_track_are_named(self):
        import subprocess
        p = Project()
        try:
            subprocess.run(["git", "-C", p.path, "init", "-q"], check=True)
            p.write("api/src/test/java/com/x/claims/FlightRulesTest.java", "class FlightRulesTest {}\n")
            p.write("tests/test_fee.py", "def test_a(): pass\n")
            red = {"status": "failed", "command": "mvn -q verify", "exit": 1, "reports": True,
                   "failed_tests": ["com.x.claims.FlightRulesTest.test_ac05_refused", "com.x.claims.FlightRulesTest.t2"]}
            self.assertEqual(baseline.untracked_failed(p.path, red),
                             (["api/src/test/java/com/x/claims/FlightRulesTest.java"], 2))
            lines = baseline.untracked_lines(p.path, red)
            self.assertEqual(lines[0], "Each of the failed tests is in a file that git does not track: "
                                       "api/src/test/java/com/x/claims/FlightRulesTest.java. It can be left from an "
                                       "earlier run.")
            self.assertTrue(lines[1].startswith("What to do: when it is not part of your project, remove it, then type "
                                                "the test command (mvn -q verify)"), lines[1])
            red["failed_tests"].append("com.x.OtherTest.t3")
            self.assertTrue(baseline.untracked_lines(p.path, red)[0].startswith("2 of the failed tests are in a file"))
            subprocess.run(["git", "-C", p.path, "add", "-A"], check=True)
            self.assertEqual(baseline.untracked_lines(p.path, red), [])  # a tracked file is part of the project
        finally:
            p.remove()
