"""testguard.py: a test file of the project that the run deleted, or that has fewer tests now."""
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
        """A real run (2026-12-08): the build deleted the tests that pinned ADR 0003, and no check saw it."""
        os.remove(self.p.file("src/test/java/FxFailureTest.java"))
        self.p.write("src/main/Fx.java", "class Fx { int a; }\n")
        self.commit()
        self.assertEqual(testguard.lost(self.p.path, self.base, "HEAD"), [
            "src/test/java/FxFailureTest.java: the run deleted this test file (2 tests), and no task of the plan "
            "removes it"])
        self.assertEqual(testguard.lost(self.p.path, self.base, "HEAD", ["src/test/java/FxFailureTest.java"]), [])

    def test_a_test_file_with_fewer_tests(self):
        self.p.write("tests/test_cart.py", "def test_a():\n    assert 1\n")
        self.commit()
        self.assertEqual(testguard.lost(self.p.path, self.base, "HEAD"),
                         ["tests/test_cart.py: it had 2 tests before the run and has 1 now"])

    def test_a_skipped_test_and_a_lost_assertion(self):
        self.p.write("src/test/java/FxFailureTest.java", "class A { @Disabled @Test void a() { assertEquals(1, x); }"
                                                         " @Test void b() {} }\n")
        self.p.write("tests/test_cart.py", "def test_a():\n    assert 1 == 1\n\ndef test_b():\n    pass\n")
        self.commit()
        before = "def test_a():\n    assert 1 == 1\n    assert 2 == 2\n\ndef test_b():\n    pass\n"
        self.assertEqual(testguard.asserts(before), 2)
        self.assertEqual(testguard.lost(self.p.path, self.base, "HEAD"),
                         ["src/test/java/FxFailureTest.java: the run made 1 more of its tests skip"])
        base = "HEAD"
        self.p.write("tests/test_cart.py", "def test_a():\n    pass\n\ndef test_b():\n    pass\n")
        self.commit()
        self.assertEqual(testguard.lost(self.p.path, base + "~1", "HEAD"),
                         ["tests/test_cart.py: it had 1 assertions before the run and has 0 now"])

    def test_a_changed_expected_value_and_a_new_test_are_kept(self):
        self.p.write("tests/test_cart.py", "def test_a():\n    assert 2\n\ndef test_b():\n    pass\n\n"
                                            "def test_c():\n    pass\n")
        self.commit()
        self.assertEqual(testguard.lost(self.p.path, self.base, "HEAD"), [])


if __name__ == "__main__":
    unittest.main()
