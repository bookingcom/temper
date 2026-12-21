"""The three permitted name patterns (SPEC, "Permitted name patterns"; audit of 2026-12-15, D1 of 0.1.2).

Temper never reads meaning from the text of a file. Three places decide from the form of a path, as Maven and
Gradle do: lite.is_test, the deleted test file of testguard, and the *IT.java files of baseline.not_run. Each test
pins one pattern, and shows that the text of the file does not change the decision.
"""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import sys
import unittest

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import baseline, lite, testguard  # noqa: E402


class LiteTestFile(unittest.TestCase):
    """lite.is_test: an acceptance test of the run, or a folder or file name that holds `test` or `spec`."""

    def test_the_pattern(self):
        for path in ("tests/cart.py", "src/test/java/CartTest.java", "web/cart.spec.ts", "spec/cart_spec.rb"):
            self.assertTrue(lite.is_test(path, []), path)
        for path in ("cart/cart.py", "src/main/java/Cart.java", "docs/guide.md"):
            self.assertFalse(lite.is_test(path, []), path)

    def test_the_path_alone_decides(self):
        # is_test takes a path and the acceptance entries of the state: it never opens the file.
        self.assertEqual(lite.is_test.__code__.co_varnames[:2], ("path", "entries"))
        self.assertTrue(lite.is_test("src/accept.sh", [{"path": "src/accept.sh"}]))


class DeletedTestFile(unittest.TestCase):
    """testguard: a deleted file is a test file by its path (git gives the path; the file is gone)."""

    def test_the_pattern(self):
        for path in ("tests/test_cart.py", "cart_test.go", "src/test/java/a/CartTest.java", "a/CartIT.java",
                     "a/CartSpec.kt", "web/cart.test.tsx", "src/__tests__/cart.js", "src/integrationTest/A.java"):
            self.assertTrue(testguard.is_test(path), path)
        for path in ("cart/cart.py", "src/main/java/Cart.java", "src/main/java/CheckOrders.java"):
            self.assertFalse(testguard.is_test(path), path)

    def test_the_path_alone_decides(self):
        self.assertEqual(testguard.is_test.__code__.co_argcount, 1)


class IntegrationTestFiles(unittest.TestCase):
    """baseline.not_run: a Maven project with files named *IT.java, and the command mvn -q test."""

    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.remove()

    def test_the_pattern(self):
        self.p.write("src/test/java/a/CartIT.java", "class CartIT {}")
        self.assertEqual(len(baseline.not_run(self.p.path, "mvn -q test")), 1)

    def test_the_text_of_a_file_does_not_decide(self):
        # A file with "IT" or "@Tag(integration)" in its text, and no name *IT.java: not an integration test.
        self.p.write("src/test/java/a/CheckOrders.java", "@Tag(\"integration\") class CheckOrdersIT {}")
        self.assertEqual(baseline.not_run(self.p.path, "mvn -q test"), [])


if __name__ == "__main__":
    unittest.main()
