"""Four cases of a run, each as a scenario, in each of the three samples."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import subprocess
import unittest

from conversation import SAMPLES, git_log, make_sample, plan_fixture, play, remove
from test_build_run import AC02, PLAN, TITLES, WORK
from test_build_wrong import CHANGED, G1, G2, TO_BUILD, builder, fixtures
from test_start_run import REQUEST


def git(path, *args):
    out = subprocess.run(["git", "-C", path] + list(args), capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


class Cases(object):
    kind = None

    def setUp(self):
        self.base, self.path = make_sample(self.kind)

    def tearDown(self):
        remove(self.base)

    def asks(self, t):
        return [(e[1], e[2]) for e in t if e[0] == "ask"]

    def committed(self, ref):
        return sorted(git(self.path, "show", "--name-only", "--format=", ref).splitlines())

    def test_case_1_a_file_of_a_different_task(self):
        """A task passed its tests but changed a file of a different group. Temper puts it back and the task
        runs again; when it needs the file, question A, and the typed word "allow" counts as Allow."""
        needs = PLAN.replace("- Test: `grep -q limit cart/error.txt`",
                             "- Test: `grep -q limit cart/error.txt && grep -q max cart/limit.txt`")
        both = ["red", ("cart/error.txt", "more than the limit of 10\n"), ("cart/limit.txt", "10 max\n"), "green"]
        build = builder({"T2": [both, both, both]})
        t = play(self.path, fixtures(build, needs), TO_BUILD + [("file-other-group", "allow")], request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertNotIn("refused", [e[0] for e in t])
        self.assertEqual([q for q, _ in self.asks(t)],
                         ["approval-1", "approval-2", "file-other-group", "approval-3", "approval-3"])
        self.assertEqual([u for u, _ in build.starts], ["T1", "T2", "T2", "T2", "T3"])
        self.assertEqual(self.committed("HEAD"), ["cart/error.txt", "cart/limit.txt", AC02[0]])
        self.assertEqual(git_log(self.path), TITLES)

    def test_case_2_after_a_loop_back_to_plan(self):
        """After a loop back to Plan, a commit that looks like a group in the git log changes nothing: the CLI
        reads state.json only."""
        bad = ["red", ("cart/error.txt", "nothing\n"), "green"]
        build = builder({"T2": [bad, [("cart/error.txt", "nothing again\n")]]},
                        work=dict(WORK, T4=[("cart/limit.txt", "10 max\n")]))
        calls = []

        def plan(path, prompt):
            calls.append(prompt)
            plan_fixture(path, prompt, PLAN if len(calls) == 1 else CHANGED)
            if len(calls) == 2:
                git(path, "-c", "user.name=p", "-c", "user.email=p@example.invalid", "commit", "-q",
                    "--allow-empty", "-m", G2)
        answers = TO_BUILD + [("build-failed", 2), ("build-failed", "G1 also names the limit max"),
                              ("approval-2", 1)]
        t = play(self.path, dict(fixtures(build), plan=plan), answers, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual([u for u, _ in build.starts], ["T1", "T2", "T2", "T4", "T2", "T3"])
        self.assertEqual(git_log(self.path), [G2, G1 + " (changed)", G2, G1, "The sample project"])
        self.assertEqual(self.committed("HEAD"), ["cart/error.txt", AC02[0]])

    def test_case_3_a_task_that_runs_again(self):
        """A task runs again after its test passed on the work of the first attempt: the task is done, and no
        question offers an option that cannot work."""
        stopped = ["red", ("cart/error.txt", "more than the limit of 10\n")]
        build = builder({"T2": [stopped]})
        t = play(self.path, fixtures(build), TO_BUILD, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual([q for q, _ in self.asks(t)], ["approval-1", "approval-2", "approval-3", "approval-3"])
        self.assertEqual([u for u, _ in build.starts], ["T1", "T2", "T3"])
        self.assertEqual(git_log(self.path), TITLES)

    def test_case_4_rows_in_two_list_files(self):
        """A task adds rows to two test list files that no task declared: question B names both, and Allow
        puts them into the commit of the group."""
        t1 = ["red"] + WORK["T1"] + [("tests/list_a.tsv", "limit\t10\n"), ("tests/list_b.tsv", "limit\n"), "green"]
        t = play(self.path, fixtures(builder({"T1": [t1]})), TO_BUILD + [("file-no-group", 1)], request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual(self.asks(t)[2], ("file-no-group", ["Allow: add these files to group G1",
                                                             "Remove the change and go on", "Change the plan",
                                                             "Stop"]))
        self.assertIn("tests/list_a.tsv", self.committed("HEAD~1"))
        self.assertIn("tests/list_b.tsv", self.committed("HEAD~1"))
        self.assertEqual(git_log(self.path), TITLES)


for _kind in SAMPLES:
    _name = "Cases" + _kind.capitalize()
    globals()[_name] = type(_name, (Cases, unittest.TestCase), {"kind": _kind})


if __name__ == "__main__":
    unittest.main()
