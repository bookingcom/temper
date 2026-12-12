"""ledger.jsonl: one line for each test run that counts; only the CLI writes it."""
import os
import sys
import shutil
import tempfile
import unittest

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import ledger, store  # noqa: E402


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

    def test_judge_adds_fields_to_the_record(self):
        record, _ = ledger.run(self.p.path, "task-red", "T1", "exit 1", judge=lambda code, out: {"seen": code})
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

    def test_no_ledger_is_an_empty_list(self):
        self.assertEqual(ledger.records(self.p.path), [])

    def test_a_broken_ledger_stops_with_one_line(self):
        self.p.write(".temper/ledger.jsonl", "{ broken\n")
        with self.assertRaises(store.Stop) as stop:
            ledger.records(self.p.path)
        self.assertIn("ledger.jsonl", stop.exception.line)



class Reports(unittest.TestCase):
    def test_a_failed_run_adds_the_failed_tests_of_the_maven_reports(self):
        """A real run: mvn -q printed only javadoc warnings and the folder of the reports, and the repair agent
        changed the javadoc. The failed test of the report is in the output now."""
        base = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, base)
        folder = os.path.join(base, "target", "failsafe-reports")
        os.makedirs(folder)
        with open(os.path.join(folder, "x.FlightIT.txt"), "w") as f:
            f.write("---\nTest set: x.FlightIT\n---\nTests run: 9, Failures: 1 <<< FAILURE!\n"
                    "x.FlightIT.ac09 <<< FAILURE!\njava.lang.AssertionError: expected Accepted\n")
        with open(os.path.join(folder, "x.OtherIT.txt"), "w") as f:
            f.write("---\nTest set: x.OtherIT\n---\nTests run: 3, Failures: 0\n")
        command = "echo 'javadoc: error: unexpected heading'; echo '[ERROR] See %s for the individual test results'; " \
                  "exit 1" % folder
        _, text = ledger.run(base, "check", "test", command)
        self.assertIn("Temper: the failed tests in the reports of this run:\nTests run: 9, Failures: 1 <<< FAILURE!\n"
                      "x.FlightIT.ac09 <<< FAILURE!\njava.lang.AssertionError: expected Accepted\n", text)
        self.assertNotIn("x.OtherIT", text)
        self.assertNotIn("the failed tests", ledger.run(base, "check", "test", command.replace("exit 1", "exit 0"))[1])

if __name__ == "__main__":
    unittest.main()


class NoTest(unittest.TestCase):
    """A run that exits 0 with each test skipped proves nothing: it is never a pass (a real run, 2026-12-10)."""

    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.remove()

    def test_the_summary_lines(self):
        maven = ("[WARNING] Tests run: 4, Failures: 0, Errors: 0, Skipped: 4, Time elapsed: 0.1 s - in a.ClaimIT\n"
                 "[WARNING] Tests run: 107, Failures: 0, Errors: 0, Skipped: 107\n[INFO] BUILD SUCCESS\n")
        self.assertTrue(ledger.ran_no_test(maven))
        self.assertFalse(ledger.ran_no_test(maven.replace("Skipped: 107", "Skipped: 3")))
        self.assertFalse(ledger.ran_no_test("[INFO] Tests run: 0, Failures: 0, Errors: 0, Skipped: 0\n"))
        modules = ("[INFO] Tests run: 178, Failures: 0, Errors: 0, Skipped: 0\n[INFO] BUILD SUCCESS api\n"
                   "[WARNING] Tests run: 107, Failures: 0, Errors: 0, Skipped: 107\n")
        self.assertFalse(ledger.ran_no_test(modules))  # one module ran its tests
        self.assertTrue(ledger.ran_no_test("===== 3 skipped in 0.12s =====\n"))
        self.assertFalse(ledger.ran_no_test("===== 2 passed, 3 skipped in 0.12s =====\n"))
        self.assertTrue(ledger.ran_no_test("Tests:       2 skipped, 2 total\n"))
        self.assertFalse(ledger.ran_no_test("Tests:       1 passed, 2 skipped, 3 total\n"))
        self.assertFalse(ledger.ran_no_test("ok\n"))
        self.assertFalse(ledger.ran_no_test("===== 5 passed in 1.0s =====\n===== 3 skipped in 0.1s =====\n"))
        self.assertTrue(ledger.ran_no_test("===== 2 skipped in 1.0s =====\n===== 3 skipped in 0.1s =====\n"))
        self.assertTrue(ledger.ran_no_test("      Tests  3 skipped (3)\n"))
        self.assertFalse(ledger.ran_no_test("      Tests  2 passed | 1 skipped (3)\n"))

    def test_each_test_skipped_is_not_a_pass(self):
        record, output = ledger.run(self.p.path, "task-green", "T1",
                                    "echo 'Tests run: 5, Failures: 0, Errors: 0, Skipped: 5'")
        self.assertEqual((record["exit"], record["no_test"]), (1, True))
        self.assertIn("Temper: No test ran", output)
        record, _ = ledger.run(self.p.path, "task-green", "T1", "echo '===== 1 passed in 0.1s ====='")
        self.assertEqual(record["exit"], 0)
        self.assertNotIn("no_test", record)


class NotRed(unittest.TestCase):
    """One rule says what a red run is, for task red, the evidence of a task, the acceptance tests and lite."""

    def test_only_a_failure_that_built_ran_a_test_and_differs_from_the_baseline_is_a_red(self):
        self.assertIsNone(ledger.not_red({"exit": 1}))
        self.assertEqual(ledger.not_red({"exit": 0}), "passed")
        self.assertEqual(ledger.not_red({"exit": None}), "passed")
        self.assertEqual(ledger.not_red({"exit": 1, "no_test": True}), "no-test")
        self.assertEqual(ledger.not_red({"exit": 1, "same_as_baseline": True}), "same")
        self.assertEqual(ledger.not_red({"exit": 1, "no_build": True}), "no-build")

    def test_a_compile_error_is_a_red_only_for_an_acceptance_test(self):
        self.assertIsNone(ledger.not_red({"exit": 1, "no_build": True}, compile_error_is_red=True))
        self.assertEqual(ledger.not_red({"exit": 1, "no_build": True, "same_as_baseline": True},
                                        compile_error_is_red=True), "same")


class NoBuild(unittest.TestCase):
    def test_a_compile_or_import_error_is_a_run_that_did_not_build(self):
        for text in ("[ERROR] COMPILATION ERROR :\n[ERROR] /a/B.java:[54,14] method find cannot be applied\n",
                     "[ERROR] Failed to execute goal ...: Compilation failure\n",
                     "> Task :app:compileTestJava FAILED\nExecution failed for task ':app:compileTestJava'.\n",
                     "e: file:///a/B.kt:3:5 Unresolved reference: find\n",
                     "src/a.test.ts(3,1): error TS2554: Expected 2 arguments, but got 1.\n",
                     "ERROR collecting tests/test_cart.py\nE   ImportError: cannot import name 'limit'\n",
                     "FAIL\tshop/cart [build failed]\n"):
            self.assertTrue(ledger.did_not_build(text), text)

    def test_an_assertion_failure_built(self):
        for text in ("[ERROR] Tests run: 3, Failures: 1, Errors: 0, Skipped: 0\n[ERROR]   CartTest.limit:41 expected: <10> "
                     "but was: <11>\n",
                     "E       AssertionError: assert 11 == 10\n===== 1 failed in 0.1s =====\n"):
            self.assertFalse(ledger.did_not_build(text), text)

    def test_the_record_of_a_failed_run_that_did_not_build_says_so(self):
        root = tempfile.mkdtemp()
        try:
            record, _ = ledger.run(root, "task-red", "T1", "echo 'COMPILATION ERROR'; exit 1")
            self.assertTrue(record["no_build"])
            record, _ = ledger.run(root, "task-red", "T1", "echo 'expected 10 but was 11'; exit 1")
            self.assertNotIn("no_build", record)
        finally:
            shutil.rmtree(root)

