"""The runner of the tests, tests/run.py: its progress line."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import run  # noqa: E402  (tests/run.py)


class Progress(unittest.TestCase):
    def test_the_progress_line(self):
        self.assertEqual(run.progress_line(250, 690, 0, 190), "250/690 tests done, 0 failed, 3m 10s")
        self.assertEqual(run.progress_line(50, 1043, 2, 59), "50/1043 tests done, 2 failed, 0m 59s")

    def test_a_line_every_50_tests_and_at_the_end(self):
        self.assertEqual([n for n in range(1, 121) if run.shows_progress(n, 120)], [50, 100, 120])
        self.assertEqual([n for n in range(1, 31) if run.shows_progress(n, 30)], [30])

class JavaCopies(unittest.TestCase):
    """The default run keeps a Maven and a Gradle copy only of the tests where the build tool matters."""

    def case(self, module, cls, method):
        return type(cls, (unittest.TestCase,), {"__module__": module, method: lambda self: None})(method)

    def test_the_default_run_skips_the_java_copies_where_the_build_tool_does_not_matter(self):
        skip = lambda case, mode: run.skips(case, mode)  # noqa: E731
        kept = self.case("test_review_run", "ReviewMaven", "test_build_check_after_repair")
        other = self.case("test_review_run", "ReviewGradle", "test_accept")
        python = self.case("test_review_run", "ReviewPython", "test_accept")
        build = self.case("test_build_run", "BuildMaven", "test_anything")
        samples = self.case("test_samples", "SamplesMaven", "test_maven")
        self.assertEqual([skip(c, "default") for c in (kept, other, python, build, samples)],
                         [False, True, False, False, False])
        self.assertEqual([skip(c, "all") for c in (kept, other, python, build, samples)], [False] * 5)
        self.assertEqual([skip(c, "quick") for c in (kept, other, python, build, samples)],
                         [True, True, False, True, False])
        e2e = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "e2e")
        for name in run.JAVA_TESTS:  # a wrong name would leave a test out with no notice
            module, _, method = name.partition(".")
            with open(os.path.join(e2e, module + ".py"), encoding="utf-8") as f:
                self.assertIn("def %s" % (method + "(" if method else "test_"), f.read(), name)

