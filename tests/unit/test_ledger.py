"""ledger.jsonl: one line for each test run that counts; only the CLI writes it."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import subprocess
import sys
import shutil
import tempfile
import unittest

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import baseline, ledger, store  # noqa: E402


class Ledger(unittest.TestCase):
    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.remove()

    def test_a_run_is_recorded_with_its_command_exit_code_and_seconds(self):
        record, output = ledger.run(self.p.path, "task-red", "T1", "echo hello; exit 3")
        self.assertEqual(record["exit"], 3)
        self.assertEqual(record["command"], "echo hello; exit 3")
        self.assertEqual(record["kind"], "task-red")
        self.assertEqual(record["id"], "T1")
        self.assertGreaterEqual(record["seconds"], 0)
        self.assertIn("hello", output)
        self.assertEqual(ledger.records(self.p.path), [record])

    def test_a_run_names_its_run(self):
        """A real run (2026-12-08): the ledger held the rows of two runs, with nothing to tell them apart."""
        self.assertIsNone(ledger.run(self.p.path, "check", "test", "true")[0]["run"])
        store.write_file(store.state_path(self.p.path), '{"slug": "cart-limit", "step": "check"}')
        self.assertEqual(ledger.run(self.p.path, "check", "test", "true")[0]["run"], "cart-limit")

    def test_a_run_has_the_variables_of_check_env(self):
        store.write_file(os.path.join(self.p.path, ".claude", "temper.config.yaml"),
                         "check.env:\n  TEMPER_SAMPLE_VAR: from-the-config\n")
        _, output = ledger.run(self.p.path, "task-red", "T1", "echo $TEMPER_SAMPLE_VAR")
        self.assertEqual(output.strip(), "from-the-config")

    def test_check_env_expands_the_variables_of_the_person(self):
        store.write_file(os.path.join(self.p.path, ".claude", "temper.config.yaml"),
                         "check.env:\n  TEMPER_SAMPLE_VAR: $HOME/jdk\n")
        _, output = ledger.run(self.p.path, "task-red", "T1", "echo $TEMPER_SAMPLE_VAR")
        self.assertEqual(output.strip(), os.environ["HOME"] + "/jdk")

    def test_the_screen_shows_the_command_before_it_runs(self):
        """A real run (2026-12-15): for 40 minutes of a guard run and a group check, the screen showed only the
        start line of the last agent."""
        command = "cp .temper/show.txt seen.txt"
        ledger.run(self.p.path, "group-check", "G3", command, show="Build · G3 · group check")
        with open(os.path.join(self.p.path, "seen.txt"), encoding="utf-8") as f:
            self.assertRegex(f.read(), r"^Temper · Build · G3 · group check · cp \.temper/show\.txt seen\.txt · "
                                       r"started [0-2][0-9]:[0-5][0-9]\n$")

    def test_judge_adds_fields_to_the_record(self):
        record, _ = ledger.run(self.p.path, "task-red", "T1", "exit 1", judge=lambda code, tests: {"seen": code})
        self.assertEqual(record["seen"], 1)
        self.assertEqual(ledger.records(self.p.path)[0]["seen"], 1)

    def test_runs_are_appended_in_order(self):
        ledger.run(self.p.path, "a", "1", "true")
        ledger.run(self.p.path, "b", "2", "false")
        self.assertEqual([(r["kind"], r["exit"]) for r in ledger.records(self.p.path)], [("a", 0), ("b", 1)])

    def test_the_command_runs_in_the_root_with_the_environment_unchanged(self):
        os.environ["TEMPER_LEDGER_TEST"] = "kept"
        try:
            _, output = ledger.run(self.p.path, "x", "1", "pwd; echo $TEMPER_LEDGER_TEST")
        finally:
            del os.environ["TEMPER_LEDGER_TEST"]
        self.assertIn(self.p.path, output)
        self.assertIn("kept", output)
        # the folder of a report path of the command exists before it runs: node --test does not make it, and a
        # part of a stacked push runs in a clean worktree with no .temper/
        run, _ = ledger.run(self.p.path, "x", "2", "test -d out/reports  # --test-reporter-destination=out/reports/n.xml")
        self.assertEqual(run["exit"], 0)

    def test_no_ledger_is_an_empty_list(self):
        self.assertEqual(ledger.records(self.p.path), [])

    def test_a_broken_ledger_stops_with_one_line(self):
        self.p.write(".temper/ledger.jsonl", "{ broken\n")
        with self.assertRaises(store.Stop) as stop:
            ledger.records(self.p.path)
        self.assertIn("ledger.jsonl", stop.exception.line)



SAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports")


def copy(sample, dest):
    """A part of a command that writes a sample report at dest, as the test tool does."""
    return "mkdir -p %s && cp %s %s" % (os.path.dirname(dest) or ".", os.path.join(SAMPLES, sample), dest)


class Reports(unittest.TestCase):
    """The results of a run come from the reports that this run wrote, not from its console text (a real run took a
    javadoc warning of mvn -q for the failure; the failed test was only in the Failsafe report)."""

    def setUp(self):
        self.p = Project()
        self.addCleanup(self.p.remove)

    def failed(self, command):
        record, _ = ledger.run(self.p.path, "task-red", "T1", command)
        return [name for name, _ in record.get("failed", [])]

    def test_maven_surefire_reports_of_each_module(self):
        old = os.path.join(self.p.path, "target", "surefire-reports", "TEST-shop.OldTest.xml")
        os.makedirs(os.path.dirname(old))
        shutil.copy(os.path.join(SAMPLES, "surefire.xml"), old)
        os.utime(old, (1, 1))  # a report of an earlier run is not read
        command = copy("surefire.xml", "api/target/surefire-reports/TEST-shop.CartTest.xml") + "; exit 1"
        record, _ = ledger.run(self.p.path, "task-red", "T1", command)
        self.assertEqual(record["failed"], [["shop.CartTest.limitsTheQuantity", "expected: <10> but was: <11>\n"
                                             "org.opentest4j.AssertionFailedError: expected: <10> but was: <11>\n"
                                             "\tat shop.CartTest.limitsTheQuantity(CartTest.java:41)"]])
        self.assertEqual(record["tests"], 3)

    def test_maven_failsafe_reports(self):
        command = "echo 'javadoc: error: unexpected heading'; " + copy(
            "failsafe.xml", "api/target/failsafe-reports/TEST-shop.ClaimIT.xml") + "; exit 1"
        self.assertEqual(self.failed(command), ["shop.ClaimIT.test_ac09"])

    def test_gradle_reports_of_each_module(self):
        command = copy("gradle.xml", "app/build/test-results/test/TEST-shop.CartTest.xml") + "; exit 1"
        self.assertEqual(self.failed(command), ["shop.CartTest.totalAddsEachItem()"])

    def test_pytest_writes_its_report_where_temper_says(self):
        other = os.path.join(self.p.path, ".temper", "reports", "task-red-T9.xml")
        os.makedirs(os.path.dirname(other))
        shutil.copy(os.path.join(SAMPLES, "surefire.xml"), other)  # a report of another run, from a second ago
        os.environ["PYTEST_ADDOPTS"] = "-x"
        try:
            command = 'echo "$PYTEST_ADDOPTS"; cp %s "${PYTEST_ADDOPTS##*--junitxml=}"; exit 1' % os.path.join(
                SAMPLES, "pytest.xml")
            record, output = ledger.run(self.p.path, "task-red", "T1", command)
        finally:
            del os.environ["PYTEST_ADDOPTS"]
        self.assertTrue(output.startswith("-x --junitxml=%s" % os.path.join(self.p.path, ".temper", "reports")))
        self.assertEqual([n for n, _ in record["failed"]], ["tests.test_cart.test_the_limit_is_10"])

    def test_jest_json_at_the_path_of_its_flag(self):
        command = "true --json --outputFile=out/jest.json; " + copy("jest.json", "out/jest.json") + "; exit 1"
        record, _ = ledger.run(self.p.path, "task-red", "T1", command)
        self.assertEqual([n for n, _ in record["failed"]], ["cart limits the quantity"])
        self.assertEqual(record["tests"], 3)

    def test_vitest_junit_at_the_path_of_its_flag(self):
        command = "true --reporter=junit --outputFile=out/v.xml; " + copy("vitest.xml", "out/v.xml") + "; exit 1"
        self.assertEqual(self.failed(command), ["src/cart.test.ts.cart > limits the quantity"])

    def test_the_record_keeps_the_test_files_that_the_reports_name(self):
        """The file of a JUnit test case (an attribute, or a class name that is a file of the project) and each file
        of a Jest report: facts that the Risk section uses. A file outside the project is left out."""
        import json
        self.p.write("src/cart.test.ts", "a test\n")
        jest = {"testResults": [{"name": os.path.join(self.p.path, "web", "cart.test.js"), "assertionResults": []},
                                {"name": "/elsewhere/x.test.js", "assertionResults": []}]}
        self.p.write("out/jest.json", json.dumps(jest))
        self.p.write("out/py.xml", '<testsuite><testcase classname="t" name="a" file="tests/test_cart.py"/></testsuite>')
        command = ("true --json --outputFile=out/jest.json --reporter=junit --outputFile=out/v.xml; touch out/jest.json"
                   " out/py.xml; " + copy("vitest.xml", "out/v.xml") + "; cp out/py.xml .temper/reports/task-red-T1.xml"
                   "; exit 1")
        record, _ = ledger.run(self.p.path, "task-red", "T1", command)
        self.assertEqual(record["files"], ["src/cart.test.ts", "tests/test_cart.py", "web/cart.test.js"])


class Snapshot(unittest.TestCase):
    """A run reads only the report files that it wrote or changed: a stamp (mtime_ns, size) before and after the
    command, no time window (a real run, 2026-12-15: a report of the run one second before counted)."""

    def setUp(self):
        self.p = Project()
        self.addCleanup(self.p.remove)

    def test_a_report_of_the_run_before_stays_out(self):
        self.p.write("target/surefire-reports/TEST-A.xml", FAILED_A)
        command = "mkdir -p target/surefire-reports && printf '%s' > target/surefire-reports/TEST-B.xml" % PASSED_B
        record, _ = ledger.run(self.p.path, "task-green", "T1", command)
        self.assertEqual((record["tests"], record["exit"], record.get("failed")), (1, 0, None))

    def test_a_changed_report_counts(self):
        self.p.write("target/surefire-reports/TEST-B.xml", PASSED_B)
        command = "printf '%s' > target/surefire-reports/TEST-B.xml; exit 1" % FAILED_A
        record, _ = ledger.run(self.p.path, "task-red", "T1", command)
        self.assertEqual([n for n, _ in record["failed"]], ["shop.ATest.a"])


FAILED_A = '<testsuite><testcase classname="shop.ATest" name="a"><failure message="no"/></testcase></testsuite>'
PASSED_B = '<testsuite><testcase classname="shop.BTest" name="b"/></testsuite>'
SKIPPED_B = '<testsuite><testcase classname="shop.BTest" name="b"><skipped/></testcase></testsuite>'


class Logs(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.addCleanup(self.p.remove)

    def test_each_record_points_to_its_own_log(self):
        """A real run (2026-12-15): the second task red T2 wrote over the log of the first."""
        first, _ = ledger.run(self.p.path, "task-red", "T2", "echo first-output; exit 1")
        second, _ = ledger.run(self.p.path, "task-red", "T2", "echo second-output; exit 1")
        self.assertEqual((first["log"], second["log"]), (".temper/logs/1-task-red-T2.log",
                                                         ".temper/logs/2-task-red-T2.log"))
        self.assertEqual([r["log"] for r in ledger.records(self.p.path)], [first["log"], second["log"]])
        for record, word in ((first, "first-output"), (second, "second-output")):
            with open(os.path.join(self.p.path, record["log"])) as f:
                self.assertEqual(f.read().strip(), word)


def commit(path, subject):
    subprocess.run(["git", "-C", path, "add", "-A"], check=True)
    subprocess.run(["git", "-C", path, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m",
                    subject], check=True)


class NotPassed(unittest.TestCase):
    """One rule says what a pass is, for a group check, task green, task guard and an acceptance run."""

    def setUp(self):
        self.p = Project()
        self.addCleanup(self.p.remove)
        self.p.write("cart.txt", "10\n")
        baseline._save(self.p.path, {"status": "passed", "exit": 0, "reports": True})

    def write_b(self, report):
        return "mkdir -p build/test-results/test && printf '%s' > build/test-results/test/TEST-B.xml" % report

    def test_each_test_skipped_is_not_a_pass(self):
        record, text = ledger.run(self.p.path, "group-check", "G1", self.write_b(SKIPPED_B))
        self.assertEqual((record["exit"], record["no_test"]), (1, True))
        self.assertEqual(ledger.failed_text(record)[0], ledger.NO_TEST_TEXT)

    def test_no_report_is_not_a_pass_when_the_baseline_wrote_reports(self):
        for kind in ledger.PASS_KINDS:
            record, text = ledger.run(self.p.path, kind, "T1", "true")
            self.assertEqual((record["exit"], record["no_report"]), (1, True), kind)
            self.assertIn(ledger.NO_REPORT_TEXT, text)
            self.assertEqual(ledger.failed_text(record)[0], "No test ran: this run wrote no test report.")
        record, _ = ledger.run(self.p.path, "acceptance", "tests/a.sh", "true", passing=True)
        self.assertEqual(record["exit"], 1)

    def test_the_exit_code_decides_when_the_baseline_wrote_no_report(self):
        baseline._save(self.p.path, {"status": "passed", "exit": 0, "reports": False})
        self.assertEqual(ledger.run(self.p.path, "task-green", "T1", "true")[0]["exit"], 0)

    def test_an_acceptance_run_at_red_is_not_judged_as_a_pass(self):
        self.assertEqual(ledger.run(self.p.path, "acceptance", "tests/a.sh", "true")[0]["exit"], 0)

    def test_a_test_task_that_gradle_skips_as_up_to_date_passes(self):
        """The reports are as the last pass of the same command left them: its result stands, on another commit
        and another work tree too (a file that is no input of the tests changed)."""
        command = "test -f build/test-results/test/TEST-B.xml || { %s; }" % self.write_b(PASSED_B)
        first, _ = ledger.run(self.p.path, "task-green", "T1", command)
        again, _ = ledger.run(self.p.path, "task-guard", "T1", command)
        self.assertEqual((first["exit"], first["tests"], again["exit"], again["reports_of"]), (0, 1, 0, 1))
        self.p.write("cart.txt", "11\n")
        commit(self.p.path, "a file that is no input of the tests")
        self.assertEqual(ledger.run(self.p.path, "task-green", "T1", command)[0]["reports_of"], 1)
        self.p.write("build/test-results/test/TEST-B.xml", PASSED_B + " ")  # another run wrote the report
        self.assertEqual(ledger.run(self.p.path, "task-green", "T1", command)[0]["no_report"], True)

    def test_the_check_run_takes_the_reports_of_the_baseline_when_gradle_skips_the_tests(self):
        command = "test -f build/test-results/test/TEST-B.xml || { %s; }" % self.write_b(PASSED_B)
        first, _ = ledger.run(self.p.path, "baseline", "test", command)
        self.p.write("docs/decisions/0001-x.md", "# x\n")
        commit(self.p.path, "Build changed no input of the tests")
        check, _ = ledger.run(self.p.path, "check", "test", command, passing=True)
        self.assertEqual((first["tests"], check["exit"], check["reports_of"]), (1, 0, 1))

    def test_another_command_does_not_take_the_reports_of_a_pass(self):
        ledger.run(self.p.path, "task-green", "T1", self.write_b(PASSED_B))
        self.assertEqual(ledger.run(self.p.path, "task-green", "T2", "true")[0]["exit"], 1)


class NotRed(unittest.TestCase):
    """One rule says what a red run is, for task red, the evidence of a task, the acceptance tests and lite."""

    def setUp(self):
        self.p = Project()
        self.addCleanup(self.p.remove)

    def baseline(self, **record):
        baseline._save(self.p.path, dict({"status": "passed", "exit": 0}, **record))
        return baseline.judge(self.p.path)

    def test_a_failed_run_whose_reports_show_a_failed_test_is_a_red(self):
        command = copy("pytest.xml", "r.xml") + "; exit 1 # --outputFile=r.xml"
        record, _ = ledger.run(self.p.path, "task-red", "T1", command, judge=self.baseline(reports=True))
        self.assertIsNone(ledger.not_red(record))
        self.assertEqual(ledger.not_red({"exit": 0, "tests": 2}), "passed")

    def test_each_test_skipped_is_not_a_pass(self):
        xml = '<testsuite><testcase classname="a" name="b"><skipped/></testcase></testsuite>'
        record, output = ledger.run(self.p.path, "task-green", "T1", "echo '%s' > r.xml # --outputFile=r.xml" % xml)
        self.assertEqual((record["exit"], record["no_test"], ledger.not_red(record)), (1, True, "no-test"))
        self.assertIn("Temper: No test ran", output)

    def test_no_report_is_not_a_red_when_the_baseline_wrote_reports(self):
        record, _ = ledger.run(self.p.path, "task-red", "T1", "exit 1", judge=self.baseline(reports=True))
        self.assertEqual(ledger.not_red(record), "no-report")
        record, _ = ledger.run(self.p.path, "task-red", "T1", "exit 1", judge=self.baseline(reports=False))
        self.assertIsNone(ledger.not_red(record))  # the tools of the project write no report: the exit code decides

    def test_a_failed_run_whose_reports_show_no_failed_test_is_not_a_red(self):
        """The exit code comes from another step (for example a lint goal after the tests): no test failed."""
        xml = '<testsuite><testcase classname="a" name="b"/></testsuite>'
        record, _ = ledger.run(self.p.path, "task-red", "T1", "echo '%s' > r.xml; exit 1 # --outputFile=r.xml" % xml,
                               judge=self.baseline(reports=True))
        self.assertEqual(ledger.not_red(record), "no-failed-test")
        self.assertIn("no test failed", ledger.WHY_NOT_RED["no-failed-test"])
        self.assertIsNone(ledger.not_red(record, compile_error_is_red=True))  # an acceptance test keeps its rule

    def test_no_report_is_a_red_for_an_acceptance_test(self):
        self.assertIsNone(ledger.not_red({"exit": 1, "no_report": True}, compile_error_is_red=True))
        self.assertEqual(ledger.not_red({"exit": 1, "no_report": True, "same_as_baseline": True},
                                        compile_error_is_red=True), "same")

    def test_the_same_failed_tests_as_the_baseline_are_not_a_red(self):
        command = copy("pytest.xml", "r.xml") + "; exit 1 # --outputFile=r.xml"
        judge = self.baseline(status="failed", exit=1, reports=True,
                              failed_tests=["tests.test_cart.test_the_limit_is_10", "tests.test_cart.other"])
        self.assertEqual(ledger.not_red(ledger.run(self.p.path, "task-red", "T1", command, judge=judge)[0]), "same")
        judge = self.baseline(status="failed", exit=1, reports=True, failed_tests=["tests.test_cart.other"])
        self.assertIsNone(ledger.not_red(ledger.run(self.p.path, "task-red", "T1", command, judge=judge)[0]))


class FailedText(unittest.TestCase):
    """Temper never states a cause that it did not read: it shows the failed tests of the reports, or that no report
    was written, and the path of the full output."""

    def setUp(self):
        self.p = Project()
        self.addCleanup(self.p.remove)

    def test_the_failed_tests_with_three_lines_of_each_message_and_the_log(self):
        command = "echo the-full-output; " + copy("surefire.xml", "target/surefire-reports/TEST-a.xml") + \
            "; " + copy("failsafe.xml", "target/failsafe-reports/TEST-b.xml") + "; exit 1"
        record, _ = ledger.run(self.p.path, "task-red", "T1", command)
        self.assertEqual(ledger.failed_text(record), [
            "2 tests failed:", "  shop.ClaimIT.test_ac09", "    Refused[NO_QUOTA]",
            "    java.lang.IllegalStateException: Refused[NO_QUOTA]", "    \tat shop.Claims.claim(Claims.java:88)",
            "  shop.CartTest.limitsTheQuantity", "    expected: <10> but was: <11>",
            "    org.opentest4j.AssertionFailedError: expected: <10> but was: <11>",
            "    \tat shop.CartTest.limitsTheQuantity(CartTest.java:41)",
            "The full output: .temper/logs/1-task-red-T1.log"])
        with open(os.path.join(self.p.path, record["log"])) as f:
            self.assertIn("the-full-output", f.read())

    def test_no_report_says_so_and_names_no_cause(self):
        record, _ = ledger.run(self.p.path, "task-red", "T1", "echo 'COMPILATION ERROR'; exit 1",
                               judge=lambda code, tests: {"no_report": True})
        self.assertEqual(ledger.failed_text(record), ["No test ran: this run wrote no test report.",
                                                      "The full output: .temper/logs/1-task-red-T1.log"])
        self.assertEqual(ledger.failed_text({"exit": 1, "tests": 0, "log": "x.log"}),
                         ["This run wrote no test report.", "The full output: x.log"])


if __name__ == "__main__":
    unittest.main()
