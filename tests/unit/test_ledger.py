"""ledger.jsonl: one line for each test run that counts; only the CLI writes it."""
import os
import sys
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


if __name__ == "__main__":
    unittest.main()
