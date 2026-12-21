"""gates.json: the rows of each check that ran."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import sys
import unittest

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import gates, store  # noqa: E402


class Gates(unittest.TestCase):
    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.remove()

    def test_rows_are_recorded_with_pass_fail_or_not_measured(self):
        gates.record(self.p.path, "intent", [("pass", "each section exists"), ("fail", "no open question is left"),
                                             ("not measured", "coverage")])
        with open(self.p.file(".temper/gates.json")) as f:
            rows = json.load(f)["rows"]
        self.assertEqual([(r["stage"], r["result"]) for r in rows],
                         [("intent", "pass"), ("intent", "fail"), ("intent", "not measured")])

    def test_a_stage_that_runs_again_replaces_its_rows(self):
        gates.record(self.p.path, "intent", [("fail", "a")])
        gates.record(self.p.path, "plan", [("pass", "b")])
        gates.record(self.p.path, "intent", [("pass", "a")])
        self.assertEqual([(r["stage"], r["result"]) for r in gates.rows(self.p.path)],
                         [("plan", "pass"), ("intent", "pass")])

    def test_only_a_fail_that_is_not_accepted_blocks(self):
        gates.record(self.p.path, "check", [("fail", "lint"), ("fail", "test"), ("not measured", "coverage")])
        self.assertEqual([r["check"] for r in gates.blocking(self.p.path)], ["lint", "test"])
        gates.accept(self.p.path, "check", "lint")
        self.assertEqual([r["check"] for r in gates.blocking(self.p.path)], ["test"])

    def test_an_unknown_result_is_refused(self):
        with self.assertRaises(ValueError):
            gates.record(self.p.path, "intent", [("ok", "a")])

    def test_no_file_has_no_rows(self):
        self.assertEqual(gates.rows(self.p.path), [])

    def test_a_broken_file_stops_with_one_line(self):
        self.p.write(".temper/gates.json", "[")
        with self.assertRaises(store.Stop) as stop:
            gates.rows(self.p.path)
        self.assertIn("gates.json", stop.exception.line)



class AcceptOnlyAFail(unittest.TestCase):
    """A row that passed has nothing to accept (a real run, 2026-12-07)."""

    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.remove()

    def test_a_pass_stays_not_accepted(self):
        gates.record(self.p.path, "build", [("pass", "each acceptance test passes and is unchanged")])
        gates.accept(self.p.path, "build", "each acceptance test passes and is unchanged")
        self.assertEqual([r["accepted"] for r in gates.rows(self.p.path)], [False])


if __name__ == "__main__":
    unittest.main()
