"""The runner of the tests, tests/run.py: its progress line."""
import isolate  # noqa: F401  (first: no test reads the user file)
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



class OnlyOneTool(unittest.TestCase):
    """--only python|maven|gradle: the release runs the three sets as three jobs at the same time."""

    def ids(self, mode, only=None):
        return {c.id() for _, s in run.suites() for c in run.cases(s) if not run.leaves_out(c, mode, only)}

    def test_the_three_sets_add_up_to_the_set_of_all(self):
        for mode in ("all", "default", "quick"):
            sets = [self.ids(mode, tool) for tool in run.KINDS]
            self.assertEqual(set().union(*sets), self.ids(mode), mode)
            self.assertEqual(sum(len(s) for s in sets), len(self.ids(mode)), mode)  # no test in two sets

    def test_each_set_has_tests_in_a_release(self):
        for tool in run.KINDS:
            self.assertTrue(self.ids("all", tool), tool)

    def test_the_kind_of_a_test(self):
        case = JavaCopies.case
        self.assertEqual(run.kind(case(self, "test_review_run", "ReviewMaven", "test_a")), "maven")
        self.assertEqual(run.kind(case(self, "test_review_run", "ReviewGradle", "test_a")), "gradle")
        self.assertEqual(run.kind(case(self, "test_review_run", "ReviewPython", "test_a")), "python")
        self.assertEqual(run.kind(case(self, "test_samples", "Samples", "test_maven")), "maven")
        self.assertEqual(run.kind(case(self, "test_samples", "Samples", "test_gradle")), "gradle")
        self.assertEqual(run.kind(case(self, "test_samples", "Samples", "test_python")), "python")

    def test_a_wrong_value_stops(self):
        self.assertEqual(run.only_option(["--all", "--only", "maven"]), "maven")
        self.assertIsNone(run.only_option(["--all"]))
        with self.assertRaises(SystemExit):
            run.only_option(["--only", "java"])


class NoUserFile(unittest.TestCase):
    """The user file of the developer (~/.config/temper/config.yaml) never changes a test: the runner points
    TEMPER_USER_FILE to a path with no file."""

    def test_the_runner_hides_the_user_file(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                        "plugin", "scripts"))
        from temper_lib import config
        path = os.environ["TEMPER_USER_FILE"]
        self.assertEqual(config.user_path(), path)
        self.assertFalse(os.path.exists(path))

    def test_each_test_module_imports_isolate_first(self):
        """A run of one folder (python3 -m unittest discover) does not pass through the runner: each test module
        imports isolate before any other module, so it never reads the user file and its events command."""
        tests = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        late = []
        for folder in ("unit", "plugin", "e2e"):
            for name in sorted(os.listdir(os.path.join(tests, folder))):
                if name.startswith("test_") and name.endswith(".py"):
                    with open(os.path.join(tests, folder, name)) as f:
                        first = next(l for l in f if l.startswith(("import ", "from ")))
                    if not first.startswith("import isolate"):
                        late.append(folder + "/" + name)
        self.assertEqual(late, [])
