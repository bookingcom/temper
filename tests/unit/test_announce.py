"""announce.py: the line before a step that runs commands of the project, with the time from the ledger."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import sys
import unittest

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import announce, ledger  # noqa: E402


class Line(unittest.TestCase):
    """A real run (2026-12-16): the checks after a repair ran for 5 minutes in one call of the CLI, and the screen
    showed nothing new."""

    def setUp(self):
        self.p = Project()
        self.addCleanup(self.p.remove)
        self.state = {"slug": "run", "route": "full", "test_command": "sh tests.sh",
                      "acceptance": [{"path": "tests/acceptance/ac01.sh", "command": "sh tests/acceptance/ac01.sh",
                                      "where": "project"}],
                      "review_repairs": [{"n": 2, "for": [6], "commit": "abc", "stage": "review"}], "findings": []}

    def test_the_line_names_the_commands_and_the_time_of_their_last_run(self):
        line = announce.line(self.p.path, self.state, "repair-after")
        self.assertRegex(line, r"^Temper · Review · checks after repair 2: acceptance test ac01\.sh · "
                               r"started \d\d:\d\d$")  # no earlier run: no time; a repair runs no full suite
        self.record("sh tests/acceptance/ac01.sh", 25)
        self.record("sh tests.sh", 191)
        self.assertIn(" · about 3 min · started ", announce.line(self.p.path, self.state, "check-run"))
        self.record("sh tests.sh", 2)  # the last run counts
        self.assertIn(" · about 25 s · started ", announce.line(self.p.path, self.state, "repair-after"))

    def record(self, command, seconds):
        os.makedirs(os.path.dirname(ledger.path(self.p.path)), exist_ok=True)
        with open(ledger.path(self.p.path), "a", encoding="utf-8") as f:
            f.write(json.dumps({"kind": "check", "id": "test", "command": command, "exit": 0, "seconds": seconds})
                    + "\n")

    def test_a_command_with_no_earlier_run_says_or_more_and_a_short_wait_has_no_time(self):
        self.p.write(".claude/temper.config.yaml", "check.commands:\n  lint: true\n")
        self.record("sh tests.sh", 25)  # lint has no earlier run
        self.assertIn(" · about 25 s or more · ", announce.line(self.p.path, self.state, "check-run"))
        self.record("sh tests.sh", 3)
        self.record("true", 0)
        self.assertNotIn("about", announce.line(self.p.path, self.state, "check-run"))

    def test_a_step_that_runs_no_command_has_no_line(self):
        self.assertIsNone(announce.line(self.p.path, self.state, "task-start"))
        empty = dict(self.state, review_repairs=[{"n": 1, "for": [1], "commit": None, "stage": "review"}],
                     start_dirty={})
        self.assertIsNone(announce.line(self.p.path, empty, "repair-after"))  # the repair changed nothing

    def test_the_check_step_names_each_command_one_time(self):
        self.p.write(".claude/temper.config.yaml", "check.commands:\n  coverage: sh tests.sh\n  lint: true\n")
        line = announce.line(self.p.path, self.state, "check-run")
        self.assertIn("Temper · Check · your check commands: test, coverage, lint", line)


if __name__ == "__main__":
    unittest.main()
