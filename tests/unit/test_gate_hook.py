"""The commit gate: a git pre-commit hook."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import subprocess
import unittest

from clihelp import Project

ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
       "GIT_COMMITTER_EMAIL": "t@example.com"}


class GateHook(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.git("checkout", "-q", "-b", "main")
        self.p.write("a.txt", "a\n")
        self.git("add", "a.txt")
        self.git("commit", "-q", "-m", "first")
        self.p.run("start", "--stdin", stdin="init")
        self.git("checkout", "-q", "-b", "feature/x")
        self.state({"slug": "x", "step": "end", "hold": False, "branch": "feature/x"})
        self.gates([{"stage": "plan", "check": "each group has a check command", "result": "fail",
                     "accepted": False}])
        self.n = 0

    def tearDown(self):
        self.p.remove()

    def git(self, *args, env=None):
        return subprocess.run(["git", "-C", self.p.path] + list(args), capture_output=True, text=True,
                              env=dict(os.environ, **ENV, **(env or {})))

    def state(self, data):
        self.p.write(".temper/state.json", json.dumps(data))

    def gates(self, rows):
        self.p.write(".temper/gates.json", json.dumps({"rows": rows}))

    def commit(self, env=None):
        self.n += 1
        self.p.write("b.txt", "b%d\n" % self.n)
        self.git("add", "b.txt")
        return self.git("commit", "-q", "-m", "change", env=env)

    def test_refuses_on_fail(self):
        result = self.commit()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("each group has a check command", result.stdout + result.stderr)
        self.assertIn("Temper refused this commit", result.stdout + result.stderr)

    def test_lets_the_commit_of_the_cli_through(self):
        self.assertEqual(self.commit(env={"TEMPER_COMMIT": "1"}).returncode, 0)

    def test_other_branch(self):
        self.git("checkout", "-q", "main")
        self.assertEqual(self.commit().returncode, 0)

    def test_an_accepted_fail_and_a_row_that_did_not_run_do_not_block(self):
        self.gates([{"stage": "plan", "check": "x", "result": "fail", "accepted": True},
                    {"stage": "check", "check": "y", "result": "not measured", "accepted": False}])
        self.assertEqual(self.commit().returncode, 0)

    def test_before_the_hold_lifts_it_does_nothing(self):
        self.state({"slug": "x", "step": "plan-agent", "hold": True, "branch": "feature/x"})
        self.assertEqual(self.commit().returncode, 0)

    def test_no_active_run(self):
        os.remove(self.p.file(".temper/state.json"))
        self.assertEqual(self.commit().returncode, 0)

    def test_fails_open_on_a_broken_state(self):
        self.p.write(".temper/state.json", "{not json")
        self.assertEqual(self.commit().returncode, 0)
        self.state({"slug": "x", "step": "end", "hold": False, "branch": "feature/x"})
        self.p.write(".temper/gates.json", "[1, 2")
        self.assertEqual(self.commit().returncode, 0)


if __name__ == "__main__":
    unittest.main()
