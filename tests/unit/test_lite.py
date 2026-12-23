"""The rules of the lite route: test files, the limits, the test of T1, the plan check of Make a plan."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "plugin", "scripts"))
from temper_lib import lite  # noqa: E402

ENTRIES = [{"path": "src/accept_limit.sh", "criteria": ["AC-01"], "command": "sh src/accept_limit.sh",
            "result": "red"},
           {"path": "src/accept_two.sh", "criteria": ["AC-02"], "command": "sh src/accept_limit.sh",
            "result": "red"}]


class Rules(unittest.TestCase):
    def test_test_files(self):
        for path in ("tests/cart.py", "src/test/java/CartTest.java", "web/cart.spec.ts", "src/accept_limit.sh"):
            self.assertTrue(lite.is_test(path, ENTRIES), path)
        for path in ("cart/cart.py", "src/main/java/Cart.java", "README.md"):
            self.assertFalse(lite.is_test(path, ENTRIES), path)

    def test_the_test_of_t1(self):
        self.assertEqual(lite._command({"acceptance": ENTRIES}), "sh src/accept_limit.sh")
        two = ENTRIES + [{"path": "b.sh", "criteria": ["AC-03"], "command": "sh b.sh", "result": "red"}]
        self.assertEqual(lite._command({"acceptance": two}), "sh src/accept_limit.sh && sh b.sh")
        self.assertEqual(lite._command({"acceptance": [], "test_command": "make test"}), "make test")

    def test_each_path_changed_already_is_in_one_group(self):
        found = {"groups": [{"id": "G1", "files": ["a.py", "b.py"], "tasks": []}]}
        self.assertEqual(lite.path_problems(found, ["a.py", "b.py"]), [])
        self.assertEqual(lite.path_problems(found, ["a.py", "c.py"]),
                         [(lite.ROW_PATHS, "%s: these are in no group: c.py" % lite.ROW_PATHS)])

    def test_red_text(self):
        self.assertIn("2 red", lite.red_text({"acceptance": ENTRIES}))


class Limits(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="temper-lite-"))
        subprocess.run(["git", "init", "-q", self.root], check=True)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def write(self, rel, text="x\n"):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def test_inside_the_limits(self):
        for n in range(10):
            self.write("cart/f%d.py" % n)
        for n in range(5):
            self.write("tests/t%d.py" % n)
        self.assertEqual(lite.over(self.root, {"acceptance": []}), [])

    def test_above_ten_files(self):
        for n in range(11):
            self.write("cart/f%02d.py" % n)
        lines = lite.over(self.root, {"acceptance": []})
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("11 changed files that are not test files (at most 10): cart/f00.py"))

    def test_make_a_plan_ends_the_time_of_build(self):
        """The plan and the wait of the person after Make a plan are not time of Build."""
        state = {"slug": "s", "step": "lite-limit", "acceptance": [], "times": [{"event": "build-start", "epoch": 1}]}
        lite.make_plan(self.root, state)
        self.assertEqual([t["event"] for t in state["times"]], ["build-start", "build-done", "make a plan"])

    def test_a_protected_path(self):
        self.write(".claude/temper.config.yaml", 'autonomy.park-on-touch: ["**/auth/**"]\n')
        self.write("src/auth/login.py")
        self.assertEqual(lite.over(self.root, {"acceptance": []}),
                         ["src/auth/login.py: a path of autonomy.park-on-touch"])


class CommitTitle(unittest.TestCase):
    """A real run (2026-12-10): the request was only a ticket link, and the commit title was that link."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        spec = os.path.join(self.root, ".temper", "specs", "run")
        os.makedirs(spec)
        with open(os.path.join(spec, "intent.md"), "w") as f:
            f.write("# Intent: accept a flight claim\n\n## Summary\n")

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_a_request_that_is_only_a_url(self):
        state = {"slug": "run", "request": "https://example.invalid/browse/ABC-12"}
        self.assertEqual(lite.commit_title(self.root, state), "feat(ABC-12): accept a flight claim")

    def test_a_request_with_words(self):
        state = {"slug": "run", "request": "ABC-12 accept a flight claim\nmore text"}
        self.assertEqual(lite.commit_title(self.root, state), "feat(ABC-12): ABC-12 accept a flight claim")


if __name__ == "__main__":
    unittest.main()
