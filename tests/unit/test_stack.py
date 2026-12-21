"""stack.py: each repair goes into the part of the group that owns its file, and each part builds alone."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import subprocess
import sys
import unittest

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import stack, store  # noqa: E402

PLAN = """# Plan

## Groups

### G1: the client
- Files: `client.txt`
- Check: `true`

#### T1: the client
- Files: `client.txt`
- Test: `true`

### G2: the credit
- Files: `credit.txt`
- Check: `true`

#### T2: the credit
- Files: `credit.txt`
- Test: `true`
"""


def git(path, *args):
    return subprocess.run(["git", "-C", path, "-c", "user.name=T", "-c", "user.email=t@example.invalid"] + list(args),
                          check=True, capture_output=True, text=True).stdout.strip()


class Stack(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        git(self.p.path, "config", "user.name", "T")
        git(self.p.path, "config", "user.email", "t@example.invalid")
        self.p.write("README.md", "start\n")
        self.commit("start")
        self.base = git(self.p.path, "rev-parse", "HEAD")
        store.write_file(os.path.join(self.p.path, ".temper", ".gitignore"), "*\n")
        store.write_file(os.path.join(self.p.path, ".temper", "specs", "s", "plan.md"), PLAN)
        self.p.write("client.txt", "client v1\n")
        self.g1 = self.commit("feat: G1 the client")
        self.p.write("credit.txt", "credit v1\n")
        self.g2 = self.commit("feat: G2 the credit")
        self.state = {"slug": "s", "base": self.base, "allowed": [], "acceptance": [], "test_command": None}

    def tearDown(self):
        self.p.remove()

    def commit(self, message):
        git(self.p.path, "add", "-A")
        git(self.p.path, "commit", "-q", "-m", message)
        return git(self.p.path, "rev-parse", "HEAD")

    def found(self):
        return [{"n": 1, "group": "G1", "title": "the client", "commit": self.g1, "branch": "b-part-1", "base": "main"},
                {"n": 2, "group": "G2", "title": "the credit", "commit": self.g2, "branch": "b", "base": "b-part-1"}]

    def show(self, commit, path):
        out = subprocess.run(["git", "-C", self.p.path, "show", "%s:%s" % (commit, path)], capture_output=True, text=True)
        return out.stdout if out.returncode == 0 else None

    def test_a_repair_of_the_last_group_only_needs_no_new_parts(self):
        self.p.write("credit.txt", "credit v2\n")
        self.commit("fix: the credit")
        self.assertFalse(stack.needed(self.p.path, self.state, self.found()))

    def test_a_repair_of_an_earlier_group_goes_into_its_part(self):
        """A real run (2026-12-08): repair 1 changed files of G1 and of G2, and only part 2 held it."""
        self.p.write("client.txt", "client v2\n")
        self.p.write("credit.txt", "credit v2\n")
        head = self.commit("fix: the payment service asked for items whose verdict is unused")
        tree = git(self.p.path, "rev-parse", "HEAD^{tree}")
        self.assertTrue(stack.needed(self.p.path, self.state, self.found()))
        parts, reason = stack.rebuild(self.p.path, self.state, self.found())
        self.assertIsNone(reason)
        one, two = parts
        self.assertEqual(self.show(one["commit"], "client.txt"), "client v2\n")
        self.assertIsNone(self.show(one["commit"], "credit.txt"))
        self.assertEqual(git(self.p.path, "rev-parse", "%s^{tree}" % two["commit"]), tree)
        self.assertEqual(git(self.p.path, "rev-parse", "HEAD"), two["commit"])
        self.assertNotEqual(two["commit"], head)
        self.assertEqual(git(self.p.path, "log", "--format=%s", "%s..%s" % (self.base, one["commit"])).splitlines(),
                         ["fix: the payment service asked for items whose verdict is unused", "feat: G1 the client"])
        self.assertEqual(git(self.p.path, "status", "--porcelain"), "")

    def test_a_part_that_needs_a_file_that_no_commit_holds_does_not_build(self):
        """The checks of the run passed in the work tree, where the file was there but in no commit."""
        self.p.write("helper.txt", "a shared test base\n")
        part = dict(self.found()[0], of=2)
        self.state["test_command"] = "test -f helper.txt"
        ok, lines = stack.build(self.p.path, self.state, part)
        self.assertFalse(ok)
        self.assertTrue(lines[0].startswith("part 1 of 2 (b-part-1) does not build alone: the command test failed"),
                        lines[0])
        self.state["test_command"] = "test -f client.txt"
        ok, lines = stack.build(self.p.path, self.state, part)
        self.assertTrue(ok, lines)
        self.assertEqual(git(self.p.path, "worktree", "list").count("\n"), 0)


if __name__ == "__main__":
    unittest.main()
