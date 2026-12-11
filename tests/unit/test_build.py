"""The checks of Build: a red run then a green run for each task, and the acceptance tests."""
import os
import sys
import unittest

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import acceptance, build  # noqa: E402


def run(kind, ident, code):
    return {"kind": kind, "id": ident, "exit": code, "command": "x", "seconds": 0.1}


class BuildChecks(unittest.TestCase):
    def test_a_red_run_then_a_green_run_passes(self):
        self.assertIsNone(build.task_evidence([run("task-red", "T1", 1), run("task-green", "T1", 0)], "T1"))

    def test_red_green_red_green_passes(self):
        records = [run("task-red", "T1", 1), run("task-green", "T1", 1), run("task-green", "T1", 0)]
        self.assertIsNone(build.task_evidence(records, "T1"))

    def test_no_red_run_fails(self):
        self.assertEqual(build.task_evidence([run("task-green", "T1", 0)], "T1"), "T1 has no task red run")

    def test_no_green_run_fails(self):
        self.assertEqual(build.task_evidence([run("task-red", "T1", 1)], "T1"), "T1 has no task green run")

    def test_a_red_run_that_passed_fails(self):
        self.assertEqual(build.task_evidence([run("task-red", "T1", 0), run("task-green", "T1", 0)], "T1"),
                         "the test of T1 passed at task red, before the code")

    def test_a_red_run_that_passed_with_no_green_run_says_so(self):
        self.assertEqual(build.task_evidence([run("task-red", "T2", 0)], "T2"),
                         "the test of T2 passed at task red, before the code")

    def test_a_red_run_that_passed_then_a_red_run_that_failed_passes(self):
        records = [run("task-red", "T1", 0), run("task-red", "T1", 1), run("task-green", "T1", 0)]
        self.assertIsNone(build.task_evidence(records, "T1"))

    def test_a_last_green_run_that_failed_fails(self):
        self.assertEqual(build.task_evidence([run("task-red", "T1", 1), run("task-green", "T1", 2)], "T1"),
                         "the test of T1 failed at task green (exit 2)")

    def test_a_green_run_before_the_red_run_fails(self):
        records = [run("task-green", "T1", 0), run("task-red", "T1", 1)]
        self.assertEqual(build.task_evidence(records, "T1"), "T1 has no task green run after its task red run")

    def test_the_runs_of_an_other_task_do_not_count(self):
        records = [run("task-red", "T2", 1), run("task-green", "T2", 0)]
        self.assertEqual(build.task_evidence(records, "T1"), "T1 has no task red run")

    def test_the_words_for_one_test(self):
        one = [{"path": "t.py", "criteria": ["AC-01"], "result": "red"}]
        self.assertEqual(build.written(one), "1 acceptance test from the intent: 1 red, as it must be before the code")
        self.assertEqual(build.passing(one), ["%s passes: it proves AC-01" % one[0]["path"]])
        two = one + [{"path": "u.py", "criteria": ["AC-02"], "result": "red"}]
        self.assertEqual(build.written(two),
                         "2 acceptance tests from the intent: 2 red, as they must be before the code")
        self.assertEqual(build.passing(two), ["%s passes: it proves %s" % (e["path"], ", ".join(e["criteria"]))
                                              for e in two])

    def test_criteria_in_sequence_are_a_range(self):
        """'AC-01, AC-02, ... AC-08: 1 acceptance test passes' was not clear."""
        entry = {"path": "tests/test_limit.py", "criteria": ["AC-%02d" % n for n in range(1, 9)]}
        self.assertEqual(build.passing([entry]), ["tests/test_limit.py passes: it proves AC-01 to AC-08"])

    def test_acceptance_changed(self):
        p = Project()
        try:
            p.write("tests/a.sh", "exit 1\n")
            p.write("tests/b.sh", "exit 1\n")
            entries = [{"path": rel, "criteria": ["AC-01"], "command": "sh " + rel, "result": "red",
                        "digest": acceptance.digest(p.file(rel)), "where": "project"}
                       for rel in ("tests/a.sh", "tests/b.sh")]
            acceptance.hide(p.path, entries[1])
            self.assertEqual(build.changed_tests(p.path, entries), [])
            p.write("tests/a.sh", "exit 0\n")
            p.write(".temper/acceptance/files/tests/b.sh", "exit 0\n")
            self.assertEqual(build.changed_tests(p.path, entries), ["tests/a.sh", "tests/b.sh"])
        finally:
            p.remove()



class PlanAgain(unittest.TestCase):
    def test_change_the_plan_ends_the_time_of_build(self):
        """The plan agent and the wait of the person are not time of Build."""
        state = {"groups": [], "times": [{"event": "build-start", "epoch": 1}]}
        build.replan(state, "one more group")
        self.assertEqual([t["event"] for t in state["times"]], ["build-start", "build-done"])



class RedPassedFirst(unittest.TestCase):
    """A red run that passed, then a red run that failed."""

    def test_a_red_run_that_passed_before_a_red_run_that_failed(self):
        from temper_lib import build, finish
        runs = [{"id": "T1", "kind": "task-red", "exit": 0}, {"id": "T1", "kind": "task-red", "exit": 1},
                {"id": "T1", "kind": "task-green", "exit": 0}, {"id": "T2", "kind": "task-red", "exit": 1},
                {"id": "T2", "kind": "task-green", "exit": 0}]
        self.assertTrue(build.red_passed_first(runs, "T1"))
        self.assertFalse(build.red_passed_first(runs, "T2"))
        state = {"tasks": [{"id": "T1", "how": "red-green"}, {"id": "T2", "how": "red-green"}]}
        self.assertEqual(finish._tasks(state, runs), ["- T1: red, then green; red passed first, then failed",
                                                      "- T2: red, then green"])

class FailureText(unittest.TestCase):
    """A real run (2026-12-07): a failure keeps the lines that say what failed, not the help text of Maven."""

    def test_no_help_text_of_the_build_tool(self):
        out = ("[ERROR] Failures: \n[ERROR]   GoneTest.test_ac03:35 expected: <[]> but was: <[X.java]>\n[ERROR] \n"
               "[ERROR] To see the full stack trace of the errors, re-run Maven with the -e switch.\n"
               "[ERROR] Re-run Maven using the -X switch to enable full debug logging.\n"
               "[ERROR] [Help 1] http://example.invalid/MojoFailureException\n"
               "* Try:\n> Run with --stacktrace option to get the stack trace.\n")
        self.assertEqual(build._tail(out), ["  [ERROR] Failures: ",
                                            "  [ERROR]   GoneTest.test_ac03:35 expected: <[]> but was: <[X.java]>"])


class Stray(unittest.TestCase):
    """A real run (2026-12-08): a file that the run made was in no group, so no commit held it."""

    def test_a_file_of_the_run_that_no_group_will_commit(self):
        import subprocess
        from clihelp import Project
        p = Project()
        try:
            p.write("README.md", "x\n")
            subprocess.run(["git", "-C", p.path, "add", "-A"], check=True)
            subprocess.run(["git", "-C", p.path, "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit",
                            "-q", "-m", "start"], check=True)
            state = {"group": "G1", "start_dirty": {}, "allowed": [], "acceptance": [
                {"path": "t/ac01.sh", "support": ["t/Base.sh"]}]}
            found = {"groups": [{"id": "G1", "files": ["a.py"]}, {"id": "G2", "files": ["b.py"]}]}
            for rel in ("a.py", "b.py", "t/Base.sh", "t/Helper.java", "api/target/classes/A.class", "x/__pycache__/a.pyc"):
                p.write(rel, "x\n")
            self.assertEqual(build._stray(p.path, state, found, {"a.py"}), ["t/Helper.java"])
            self.assertEqual(build._stray(p.path, dict(state, start_dirty=None), found, {"a.py"}), [])
        finally:
            p.remove()


if __name__ == "__main__":
    unittest.main()


class RepairNote(unittest.TestCase):
    def test_no_red_run_asks_for_a_red_run_not_a_repair_of_the_code(self):
        note = build.repair_note("T2 has no task red run")
        self.assertIn("You ran no task red", note)
        self.assertIn("run task red: the test must fail on its assertion", note)
        self.assertNotIn("Repair the code", note)
        self.assertIn("Repair the code", build.repair_note("the test of T2 failed at task green (exit 1)\n  x"))

    def test_the_tail_has_no_banner_and_no_warning_of_the_jvm(self):
        output = "\n".join([
            "  " + "#" * 92,
            "  # Thanks for using OpenAPI Generator.                                  #",
            "  " + "#" * 92,
            "WARNING: A terminally deprecated method in sun.misc.Unsafe has been called",
            "WARNING: sun.misc.Unsafe::objectFieldOffset has been called by lombok.permit.Permit",
            "WARNING: Please consider reporting this to the maintainers of class lombok.permit.Permit",
            "WARNING: sun.misc.Unsafe::objectFieldOffset will be removed in a future release",
            "[ERROR] Tests run: 3, Failures: 1",
            "[ERROR]   NewClaimTest.keepsTheProductType:41 expected: <FLIGHT> but was: <null>"])
        self.assertEqual(build._tail(output), ["  [ERROR] Tests run: 3, Failures: 1",
                                               "  [ERROR]   NewClaimTest.keepsTheProductType:41 expected: <FLIGHT> "
                                               "but was: <null>"])
