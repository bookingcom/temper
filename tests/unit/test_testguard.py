"""testguard.py: a test file that the run deleted (git), or a test of the baseline that is gone (the reports)."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import subprocess
import sys
import unittest

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import testguard  # noqa: E402


def git(path, *args):
    return subprocess.run(["git", "-C", path, "-c", "user.name=T", "-c", "user.email=t@example.invalid"] + list(args),
                          check=True, capture_output=True, text=True).stdout.strip()


class Guard(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.p.write("src/test/java/FxFailureTest.java", "class A { @Test void a() {} @Test void b() {} }\n")
        self.p.write("tests/test_cart.py", "def test_a():\n    pass\n\ndef test_b():\n    pass\n")
        self.p.write("src/main/Fx.java", "class Fx {}\n")
        git(self.p.path, "add", "-A")
        git(self.p.path, "commit", "-q", "-m", "start")
        self.base = git(self.p.path, "rev-parse", "HEAD")

    def tearDown(self):
        self.p.remove()

    def commit(self):
        git(self.p.path, "add", "-A")
        git(self.p.path, "commit", "-q", "-m", "change")

    def test_the_names_of_test_files(self):
        for path in ("src/test/java/a/FeeTest.java", "api/src/test/java/X.java", "tests/test_a.py", "a_test.go",
                     "web/a.spec.ts", "src/PaymentReaderIT.java"):
            self.assertTrue(testguard.is_test(path), path)
        for path in ("src/main/java/Fee.java", "README.md", "testing.md"):
            self.assertFalse(testguard.is_test(path), path)

    def test_a_deleted_test_that_pinned_a_decision(self):
        """A real run (2026-12-08): the build deleted the tests that pinned ADR 0003, and no check saw it. Git
        tells the deleted file; Temper does not count tests in the text of a file."""
        os.remove(self.p.file("src/test/java/FxFailureTest.java"))
        self.p.write("src/main/Fx.java", "class Fx { int a; }\n")
        self.commit()
        self.assertEqual(testguard.lost(self.p.path, self.base, "HEAD"), ([
            "src/test/java/FxFailureTest.java: the run deleted this test file, and no task of the plan removes it"],
            False))
        self.assertEqual(testguard.lost(self.p.path, self.base, "HEAD", ["src/test/java/FxFailureTest.java"]),
                         ([], False))

    def test_the_report_names_before_and_after_decide(self):
        """The names of the tests in the reports of the baseline and of the last run of the test command: a test
        that ran before and did not run, or is skipped now, is lost. A test of a file that the plan removes is
        allowed. With no names, the tests are not compared."""
        before = {"ran": ["tests.test_cart.test_a", "tests.test_cart.test_b", "FxFailureTest.a", "GoneTest.x"]}
        after = {"ran": ["tests.test_cart.test_a", "tests.test_cart.test_c"], "skipped": ["FxFailureTest.a"],
                 "tests": 3}
        self.assertEqual(testguard.lost(self.p.path, self.base, "HEAD", ["src/test/java/GoneTest.java"], before,
                                        after), ([
            "1 test(s) ran before the run and did not run in the last test run: tests.test_cart.test_b",
            "1 test(s) ran before the run and is skipped now: FxFailureTest.a"], True))
        self.assertEqual(testguard.lost(self.p.path, self.base, "HEAD", (), before, dict(before, tests=4)), ([], True))
        self.assertEqual(testguard.lost(self.p.path, self.base, "HEAD", (), {"ran": []}, after), ([], False))
        self.assertEqual(testguard.lost(self.p.path, self.base, "HEAD", (), before, None), ([], False))
        # A real run (2026-12-16): a test replaced on purpose, declared in the plan as <Class>.<method>
        self.assertEqual(testguard.lost(self.p.path, self.base, "HEAD", ["src/test/java/GoneTest.java"], before,
                                        after, ["test_cart.test_b", "FxFailureTest.a"]), ([], True))
        self.assertEqual(len(testguard.lost(self.p.path, self.base, "HEAD", ["src/test/java/GoneTest.java"], before,
                                            after, ["cart.test_b"])[0]), 2)  # a part of a name is not the name
        up_to_date = {"ran": [], "skipped": [], "tests": 0}  # Gradle wrote no new report: no compare
        self.assertEqual(testguard.lost(self.p.path, self.base, "HEAD", (), before, up_to_date), ([], False))

    def test_a_changed_test_file_is_not_read(self):
        """A weaker assertion, a skip mark or fewer test functions in the text are for Review: the guard reads no
        text of a test file."""
        self.p.write("tests/test_cart.py", "def test_a():\n    pass\n")
        self.p.write("src/test/java/FxFailureTest.java", "class A { @Disabled @Test void a() {} }\n")
        self.commit()
        self.assertEqual(testguard.lost(self.p.path, self.base, "HEAD"), ([], False))


if __name__ == "__main__":
    unittest.main()
