"""state.json, the lock and .temper/.gitignore (SPEC section 7)."""
import json
import os
import subprocess
import sys
import unittest

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import store  # noqa: E402

STATE_KEYS = {"slug", "request", "route", "stage", "step", "waiting", "branch", "base", "default_branch",
              "groups", "tasks", "allowed", "findings", "answers", "test_command", "hold", "times"}


class State(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        subprocess.run(["git", "-C", self.p.path, "checkout", "-q", "-b", "work"], check=True)

    def tearDown(self):
        self.p.remove()

    def state(self):
        with open(self.p.file(".temper/state.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_start_writes_each_field_of_the_state(self):
        self.assertEqual(self.p.run("start", "--stdin", stdin="Add a cart limit").returncode, 0)
        state = self.state()
        self.assertLessEqual(STATE_KEYS, set(state))
        self.assertEqual(state["slug"], "add-a-cart-limit")
        self.assertEqual(state["route"], "full")
        self.assertEqual(state["stage"], "intent")
        self.assertEqual(state["branch"], "work")
        self.assertIsNone(state["base"])
        self.assertEqual(state["default_branch"], "main")
        self.assertTrue(state["hold"])
        self.assertEqual(state["times"][0]["event"], "start")

    def test_the_lock_holds_a_pid_and_a_time(self):
        self.p.run("start", "--stdin", stdin="x")
        with open(self.p.file(".temper/lock")) as f:
            pid, when = f.read().split()
        self.assertTrue(pid.isdigit())
        self.assertIn("T", when)

    def test_gitignore_keeps_the_run_files_out_of_git(self):
        self.p.run("start", "--stdin", stdin="x")
        with open(self.p.file(".temper/.gitignore")) as f:
            ignored = f.read().split()
        for name in ("state.json", "ledger.jsonl", "gates.json", "baseline.json", "lock", "saved/", "acceptance/"):
            self.assertIn(name, ignored)

    def test_a_broken_state_stops_with_one_line(self):
        self.p.run("start", "--stdin", stdin="x")
        self.p.write(".temper/state.json", "{ broken")
        result = self.p.run("next")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.strip(), "The file .temper/state.json is broken. Temper cannot read the run.")

    def test_a_lock_with_no_state_stops_with_one_line(self):
        self.p.write(".temper/lock", "1 now")
        result = self.p.run("start", "--stdin", stdin="x")
        self.assertEqual(result.returncode, 1)
        self.assertIn("lock", result.stdout)

    def test_write_file_replaces_the_file_in_one_move(self):
        path = self.p.file(".temper/x/y.txt")
        store.write_file(path, "one")
        store.write_file(path, "two")
        with open(path) as f:
            self.assertEqual(f.read(), "two")
        self.assertEqual(os.listdir(os.path.dirname(path)), ["y.txt"])


if __name__ == "__main__":
    unittest.main()
