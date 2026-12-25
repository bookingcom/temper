"""The checks of Build: a red run then a green run for each task, and the acceptance tests."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import subprocess
import sys
import unittest

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import acceptance, build, failure  # noqa: E402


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

    def test_a_red_run_with_no_report_is_not_a_red(self):
        red = dict(run("task-red", "T1", 1), no_report=True)
        reason = build.task_evidence([red, run("task-green", "T1", 0)], "T1")
        self.assertTrue(reason.startswith("the test of T1 is not a red at task red: this run wrote no test report"), reason)
        self.assertIsNone(build.task_evidence([red, run("task-red", "T1", 1), run("task-green", "T1", 0)], "T1"))

    def test_the_last_red_run_gives_the_reason(self):
        """A red run with no report, then red runs that passed: the test passed before the code, so the person can
        accept the test (a real run read "it did not build" for a test-only task whose test passed)."""
        red = dict(run("task-red", "T8", 1), no_report=True)
        self.assertEqual(build.task_evidence([red, run("task-red", "T8", 0), run("task-red", "T8", 0)], "T8"),
                         "the test of T8 passed at task red, before the code")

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
                        "digest": acceptance.digest(p.file(rel))} for rel in ("tests/a.sh", "tests/b.sh")]
            self.assertEqual(build.changed_tests(p.path, entries), [])
            p.write("tests/a.sh", "exit 0\n")
            p.write("tests/b.sh", "exit 0\n")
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

    def test_a_red_run_recovered_with_stash(self):
        """0.2.0 FE: Temper asked for the red run after the code: the report says so, from the task flag."""
        from temper_lib import finish
        state = {"tasks": [{"id": "T1", "how": "red-green", "red_recovered": True}, {"id": "T2", "how": "red-green"}]}
        self.assertEqual(finish._tasks(state, []), [
            "- T1: red, then green; the red run came after the code (recovered with stash)", "- T2: red, then green"])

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


class AcceptancePrompt(unittest.TestCase):
    def test_the_acceptance_agent_reads_the_records_of_the_intent(self):
        """A real run (2026-12-15): an acceptance test broke the naming rule of a decision record that the intent
        named, and the acceptance agent never read it."""
        p = Project()
        try:
            p.write(".temper/specs/s/intent.md", "# Intent\n\n## Acceptance criteria\n- AC-01 [required] "
                                                  "[unit test]: x\n  - Why: y\n\n## Decision records\n"
                                                  "- `docs/decisions/0007-pact.md` [obeys]: Pact tests are *PactTest\n")
            text = build.acceptance_prompt(p.path, {"slug": "s", "route": "full"}, [], [])
            self.assertIn("The decision records that the intent names: docs/decisions/0007-pact.md. Read each one "
                          "whole", text)
        finally:
            p.remove()

    def test_the_acceptance_agent_gets_how_each_criterion_is_proved(self):
        """A real run: tests read a workflow file with a regex, and a correct build failed them."""
        p = Project()
        try:
            p.write(".temper/specs/s/intent.md", "# Intent\n\n## Acceptance criteria\n- AC-01 [required] "
                                                  "[unit test]: x\n  - Why: y\n  - Proved by: running it with fakes\n"
                                                  "- AC-02 [required] [unit test]: z\n  - Why: y\n"
                                                  "  - Proved by: reading the file\n")
            text = build.acceptance_prompt(p.path, {"slug": "s", "route": "full"}, [], [])
            self.assertIn("How each criterion is proved: AC-01 (running it with fakes), AC-02 (reading the file). "
                          "Only a test of a criterion proved by reading the file reads the text of a source file", text)
        finally:
            p.remove()

    def test_the_prompt_names_the_removed_files_and_no_check_reads_the_test(self):
        p = Project()
        try:
            p.write(".temper/specs/s/intent.md", "# Intent\n\n## Acceptance criteria\n- AC-01 [required] "
                                                  "[unit test]: x\n  - Why: y\n")
            p.write(".temper/specs/s/plan.md", "## Groups\n\n### G1: a\n- Files: `src/Fee.java`\n\n#### T1: b\n"
                                                "- Files: `src/Fee.java`\n- Test: `make test`\n- Removes: `src/Fee.java`\n")
            text = build.acceptance_prompt(p.path, {"slug": "s", "route": "full"}, [], [])
            self.assertIn("The change removes these files: src/Fee.java. A test may not name them (Fee)", text)
            self.assertFalse(hasattr(acceptance, "names_removed"))
        finally:
            p.remove()



class RepairNote(unittest.TestCase):
    def test_no_red_run_asks_for_a_red_run_not_a_repair_of_the_code(self):
        note = failure.note("T2 has no task red run", kind="no-red")  # the kind is a field, not read from the text
        self.assertIn("You ran no task red", note)
        self.assertIn("run task red: the test must fail on its assertion", note)
        self.assertNotIn("Repair the code", note)
        self.assertIn("Repair the code", failure.note("the test of T2 failed at task green (exit 1)\n  x"))
        self.assertIn("Repair the code", failure.note("T2 has no task red run"))  # no kind: no guess from the text
        records = [{"id": "T2", "kind": "task-green", "exit": 0}]
        self.assertEqual(build.evidence_kind(records, "T2"), "no-red")
        self.assertEqual(build.evidence_kind([{"id": "T2", "kind": "task-red", "exit": 0}], "T2"), "red-passed")

    def test_a_changed_acceptance_test_gets_a_note_to_undo_it_and_the_question_names_the_exit(self):
        reason = "an acceptance test changed: tests/test_accept.py. Only a test that a task of G2 names may change."
        note = failure.note(reason, kind="changed")
        self.assertIn("Undo your change to it", note)
        self.assertIn("run task stop with the reason", note)
        state = {"unit": "G2", "group": "G2", "failure": {"unit": "G2", "repairs": 1, "reason": reason,
                                                          "red_passed": False, "protected": [], "same": False,
                                                          "kind": "changed", "acceptance": ["tests/test_accept.py"]}}
        ask = build._failed_ask(state)
        self.assertEqual([o["label"] for o in ask["options"]], ["Repair again", "Write the test again", "Check again",
                                                                "Stop"])
        question = " ".join(ask["question"].split())
        self.assertIn("What to do: when the acceptance test is wrong, choose Write the test again: the acceptance agent "
                      "writes it again at once.", question)
        self.assertIn("When the code is wrong, choose Repair again: the agent puts the test back", question)

    def test_an_agent_that_stopped_gets_its_reason_not_the_note_for_no_red_run(self):
        note = failure.note("T8 has no task red run", "The api test module does not compile.\nIt calls a removed read.")
        self.assertTrue(note.startswith("Your last attempt stopped: The api test module does not compile. It calls"))
        self.assertIn("run task stop again with it", note)
        self.assertNotIn("git stash", note)

class ChangedAcceptance(unittest.TestCase):
    """No task changes an acceptance test or a helper of it: each changed file is named, with its test."""

    def setUp(self):
        self.p = Project()
        self.root = self.p.path
        for rel in ("tests/test_accept.py", "tests/fixtures.py"):
            os.makedirs(os.path.dirname(os.path.join(self.root, rel)), exist_ok=True)
            with open(os.path.join(self.root, rel), "w") as f:
                f.write("x\n")
        self.e = {"path": "tests/test_accept.py", "criteria": ["AC-01"],
                  "digest": acceptance.digest(os.path.join(self.root, "tests/test_accept.py")),
                  "support_digests": {"tests/fixtures.py": acceptance.digest(
                      os.path.join(self.root, "tests/fixtures.py"))}}

    def tearDown(self):
        self.p.remove()

    def change(self, rel):
        with open(os.path.join(self.root, rel), "a") as f:
            f.write("y\n")

    def test_a_changed_test_is_named(self):
        self.assertEqual(build.changed_acceptance(self.root, {"acceptance": [self.e]}), ([], []))
        self.change("tests/test_accept.py")
        self.assertEqual(build.changed_acceptance(self.root, {"acceptance": [self.e]}),
                         (["tests/test_accept.py"], ["tests/test_accept.py"]))

    def test_a_changed_support_file_alone_is_named(self):
        """A real run (2026-12-16): a repair changed the support file of an acceptance test; the question named only
        the tests, and file-no-group offered Allow for the support file."""
        self.change("tests/fixtures.py")
        self.assertEqual(build.changed_acceptance(self.root, {"acceptance": [self.e]}),
                         (["tests/fixtures.py"], ["tests/test_accept.py"]))

    def test_the_report_and_the_text_of_the_merge_request_list_each_test_written_again(self):
        from temper_lib import finish
        state = {"acceptance_changes": [{"group": "G2", "path": "tests/test_accept.py",
                                         "why": "The limit is 10,\nnot 100."}]}
        self.assertEqual(finish.tests_changed(state), [
            "- tests/test_accept.py: written again in G2, for the reason of the person: The limit is 10, not 100."])
        self.assertEqual(finish.tests_changed({}), [])


class Choices(unittest.TestCase):
    def test_the_facts_count_each_option_that_the_person_chose_with_no_typed_text_or_path(self):
        from temper_lib import finish
        state = {"answers": [{"id": "build-failed", "answer": "Repair again"},
                             {"id": "build-failed", "answer": "Repair again"},
                             {"id": "build-failed", "answer": "Change the plan"},
                             {"id": "build-change", "answer": "typed text: make the tests compile", "kind": "typed"},
                             {"id": "file-no-group", "answer": "Allow: add src/secret.py to group G1"},
                             {"id": "findings", "answer": "#2 The token leaks into the log", "kind": "finding"},
                             {"id": "baseline", "answer": "Go on"},
                             {"id": "intent-question", "answer": "Q1: the card is shown"}]}
        self.assertEqual(finish.choices(state), "baseline/go-on:1,build-change/typed:1,"
                                                "build-failed/change-the-plan:1,build-failed/repair-again:2,"
                                                "file-no-group/allow:1,findings/finding:1,intent-question/answered:1")
        self.assertEqual(finish.choices({}), "none")


if __name__ == "__main__":
    unittest.main()


class NamedChecks(unittest.TestCase):
    """0.2.0 FF: a plan line `- Checks: <case>` names a test case; at the end of its group, that case ran and passed."""

    RUNS = [{"kind": "task-green", "tests": 2, "ran": ["tests.test_cart.Stays.test_cart", "tests.test_cart.Other.x"],
             "failed": [["tests.test_cart.Other.x", "boom"]]}]

    def test_a_named_case_that_ran(self):
        self.assertEqual(build.missing_checks([("T3", "Stays.test_cart"), ("T3", "test_cart")], self.RUNS), ([], None))

    def test_a_named_case_that_no_test_ran_stops_the_group(self):
        lines, gap = build.missing_checks([("T3", "test_body_sha_unchanged"), ("T3", "Other.x")], self.RUNS)
        self.assertIsNone(gap)
        self.assertEqual(lines, ["T3 says that its test checks test_body_sha_unchanged, and no test case "
                                 "test_body_sha_unchanged ran",
                                 "T3 says that its test checks Other.x, and no test case Other.x ran"])

    def test_a_parametrized_or_junit5_case_that_ran(self):
        runs = [{"kind": "task-green", "tests": 2, "ran": ["tests.test_x.test_a[1]", "com.x.FooTest.testBar()"]}]
        self.assertEqual(build.missing_checks([("T3", "test_a"), ("T3", "testBar")], runs), ([], None))

    def test_a_case_that_names_its_parameters_still_matches(self):
        runs = [{"kind": "task-green", "tests": 2, "ran": ["t.py::test_x[a]", "C#testFoo()"]}]
        self.assertEqual(build.missing_checks([("T3", "test_x[a]"), ("T3", "testFoo()")], runs), ([], None))

    def test_a_junit5_parametrized_case_with_two_trailing_groups(self):
        """A real run (2026-12-22): JUnit 5 names a parametrized case with its types and its index."""
        runs = [{"kind": "task-green", "tests": 1, "ran": [
            "CreditedAmountTest.convertsEveryInsuranceAmountExactly(String, String, long, int)[1]"]}]
        for case in ("convertsEveryInsuranceAmountExactly", "convertsEveryInsuranceAmountExactly(String, String, long, int)"):
            self.assertEqual(build.missing_checks([("T3", case)], runs), ([], None), case)

    def test_runs_with_no_report_are_a_gap(self):
        lines, gap = build.missing_checks([("T3", "test_body_sha_unchanged")], [{"kind": "task-green", "tests": 0}])
        self.assertEqual(lines, [])
        self.assertIn("no report", gap)


    def test_a_task_whose_runs_wrote_no_report_is_a_gap_when_other_runs_did(self):
        """The task test writes no report (jest with no reporter); the test command of the project writes one. The
        case of the task is a gap, not a stop."""
        runs = [{"kind": "task-green", "id": "T3", "tests": 0},
                {"kind": "project-test", "id": "G1", "tests": 1, "ran": ["tests.test_other.test_y"]}]
        lines, gap = build.missing_checks([("T3", "renders the cart")], runs)
        self.assertEqual(lines, [])
        self.assertIn("renders the cart", gap)
        self.assertIn("no report", gap)

    def test_a_task_with_a_report_that_lacks_the_case_still_stops(self):
        runs = [{"kind": "task-green", "id": "T3", "tests": 1, "ran": ["tests.test_cart.test_x"]}]
        lines, gap = build.missing_checks([("T3", "test_y")], runs)
        self.assertEqual(lines, ["T3 says that its test checks test_y, and no test case test_y ran"])

    def test_the_acceptance_runs_at_the_end_of_the_group_count(self):
        """group_end reads the lines - Checks: after it ran the acceptance tests that are due, so a case that only an
        acceptance test checks counts."""
        from unittest import mock
        calls = []
        g = {"id": "G1", "check": "true", "tasks": [], "files": []}
        state = {"group": "G1", "slug": "s", "acceptance": [{"path": "a.sh", "command": "sh a.sh", "criteria": [],
                                                             "digest": None}],
                 "show_next": []}
        run = {"exit": 0}
        with mock.patch.object(build, "_plan", return_value=(None, {"groups": [g]})), \
                mock.patch.object(build, "_group_of", return_value=g), \
                mock.patch.object(build, "project_test", return_value=None), \
                mock.patch.object(build, "_waiting", return_value=None), \
                mock.patch.object(build, "changed_acceptance", return_value=([], [])), \
                mock.patch.object(build.acceptance, "due_group", return_value="G1"), \
                mock.patch.object(build.ledger, "run", side_effect=lambda r, kind, *a, **k: calls.append(kind) or
                                  (run, None)), \
                mock.patch.object(build, "checks_problems", side_effect=lambda *a: calls.append("checks") or
                                  (["stop"], None)), \
                mock.patch.object(build.gates, "record"), mock.patch.object(build, "fail"):
            build.group_end("/nowhere", state)
        self.assertEqual(calls, ["group-check", "acceptance", "checks"])

    def test_a_test_whose_red_wrote_no_report_passes_by_its_exit_code(self):
        """A script test with no report, in a project whose baseline writes reports: a pass that must write reports
        fails each time (no report). Only a test whose red run wrote reports must write them at the group end."""
        from unittest import mock
        g = {"id": "G1", "check": "true", "tasks": [], "files": []}
        entries = [{"path": "a.sh", "command": "sh a.sh", "criteria": [], "digest": None, "built": False},
                   {"path": "b.sh", "command": "sh b.sh", "criteria": [], "digest": None, "built": True},
                   {"path": "c.sh", "command": "sh c.sh", "criteria": [], "digest": None}]  # a state of an earlier
        passing = {}  # version: a pass writes reports

        def run(root, kind, ident, command, **k):
            passing[ident] = k.get("passing")
            return {"exit": 0}, None
        with mock.patch.object(build, "_plan", return_value=(None, {"groups": [g]})), \
                mock.patch.object(build, "_group_of", return_value=g), \
                mock.patch.object(build, "project_test", return_value=None), \
                mock.patch.object(build.acceptance, "due_group", return_value="G1"), \
                mock.patch.object(build.ledger, "run", side_effect=run), \
                mock.patch.object(build, "checks_problems", return_value=(["stop"], None)), \
                mock.patch.object(build.gates, "record"), mock.patch.object(build, "fail"):
            build.group_end("/nowhere", {"group": "G1", "slug": "s", "acceptance": entries, "show_next": []})
        self.assertEqual(passing, {"G1": None, "a.sh": False, "b.sh": True, "c.sh": True})


class AcceptanceAgain(unittest.TestCase):
    """The acceptance agent of a group after a changed plan, and Write the test again."""

    def setUp(self):
        self.p = Project()
        self.addCleanup(self.p.remove)
        self.p.write("README.md", "a project\n")
        subprocess.run(["git", "-C", self.p.path, "add", "-A"], check=True)
        subprocess.run(["git", "-C", self.p.path, "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit",
                        "-q", "-m", "start"], check=True)
        self.p.write("tests/acceptance/ac01.sh", "exit 1\n")
        self.old = {"path": "tests/acceptance/ac01.sh", "criteria": ["AC-01"], "group": "G2", "result": "red",
                    "command": "sh tests/acceptance/ac01.sh", "digest": acceptance.digest(
                        self.p.file("tests/acceptance/ac01.sh"))}

    def test_a_new_start_of_the_agent_keeps_the_tests_of_its_earlier_start(self):
        """After Change the plan, the agent of G2 writes the test of a new criterion only. acceptance record and
        agent-done replace the tests that it wrote, not each test of G2."""
        from unittest import mock
        from temper_lib import store
        self.p.write("tests/acceptance/ac03.sh", "exit 1\n")
        self.p.write(acceptance.MANIFEST, json.dumps({"tests": [
            {"path": "tests/acceptance/ac03.sh", "criteria": ["AC-03"], "command": "sh tests/acceptance/ac03.sh"}]}))
        state = {"step": "acceptance-agent", "group": "G2", "route": "full", "slug": "s", "acceptance": [self.old],
                 "acceptance_for": ["AC-03"], "acceptance_before": {}, "acceptance_old": [self.old["path"]]}
        store.save_state(self.p.path, state)
        with mock.patch.object(build, "_intent", return_value=(None, [])), \
                mock.patch.object(build, "_group_tests", return_value=[]):
            build.cmd_record(self.p.path, state)
            state = store.load_state(self.p.path)
            self.assertEqual([e["path"] for e in state["acceptance"]], [self.old["path"], "tests/acceptance/ac03.sh"])
            with mock.patch.object(build, "acceptance_problems", return_value=[]):
                self.assertEqual(build.agent_done(self.p.path, state, "acceptance")[0], [])
        self.assertEqual([e["path"] for e in state["acceptance"]], [self.old["path"], "tests/acceptance/ac03.sh"])

    def test_back_puts_back_the_files_of_write_the_test_again(self):
        """Write the test again failed two times: Back puts back the files of the agent, and the failure comes
        again. The copy is its own: the copy of the file rule of the task stays."""
        from temper_lib import filerule
        filerule.snapshot(self.p.path)
        self.p.write("src/a.py", "A = 1\n")  # the work of the task, before the question
        self.p.write(acceptance.MANIFEST, "{}")
        state = {"group": "G2", "unit": "G2", "acceptance": [self.old], "show_next": [], "step": "build-failed",
                 "failure": {"unit": "G2", "reason": "the acceptance test failed", "acceptance": [self.old["path"]]}}
        build.rewrite(self.p.path, state)
        self.assertEqual(state["step"], "acceptance-agent")
        self.assertFalse(os.path.exists(self.p.file(acceptance.MANIFEST)))  # only a manifest of the agent counts
        self.assertIn("write the manifest", build.rewrite_prompt(self.p.path, dict(state, slug="s"), [], []))
        self.p.write("tests/acceptance/ac01.sh", "exit 0\n")
        self.p.write("tests/acceptance/extra.sh", "true\n")
        state.update({"step": "agent-failed", "failed_agent": "acceptance", "failed_reasons": ["x"]})
        build.rewrite_back(self.p.path, state)
        with open(self.p.file("tests/acceptance/ac01.sh"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "exit 1\n")
        self.assertFalse(os.path.exists(self.p.file("tests/acceptance/extra.sh")))
        self.assertEqual((state["step"], state["failure"]["reason"]), ("build-failed", "the acceptance test failed"))
        self.assertNotIn("build_rewrite", state)
        self.assertNotIn("failed_agent", state)
        self.assertIn("Temper put back the files that it changed", state["show_next"][0])
        self.assertEqual(filerule.changed(self.p.path), ["src/a.py"])  # the copy of the task is as it was


class OfTests(unittest.TestCase):
    """0.2.0 FK repair: a failed test of another folder with the same file name is not an acceptance test."""

    def setUp(self):
        self.p = Project()
        self.addCleanup(self.p.remove)

    def test_the_folder_before_the_name_counts(self):
        py = [{"path": "tests/acceptance/test_api.py"}]
        java = [{"path": "src/test/java/com/x/acceptance/OrderServiceTest.java"}]
        self.assertFalse(build._of_tests("tests.unit.test_api::test_other", py, self.p.path))
        self.assertFalse(build._of_tests("com.x.OrderServiceTest.caseA", java, self.p.path))
        self.assertTrue(build._of_tests("tests.acceptance.test_api::test_one", py, self.p.path))
        self.assertTrue(build._of_tests("com.x.acceptance.OrderServiceTest.caseA", java, self.p.path))
        self.assertTrue(build._of_tests("test_api::test_one", py, self.p.path))
        self.assertTrue(build._of_tests("/repo/tests/acceptance/test_api.py::t", py, self.p.path))
        self.assertTrue(build._of_tests("sh tests/ac01.sh case", [{"path": "tests/ac01.sh"}], self.p.path))
        self.assertFalse(build._of_tests("services/other/tests/ac01.py::test_a", [{"path": "tests/ac01.py"}],
                                         self.p.path))
        self.assertTrue(build._of_tests("/home/u/repo/ac01.py::test_a", [{"path": "ac01.py"}], self.p.path))
        self.assertTrue(build._of_tests("C:\\repo\\tests\\ac01.py::t", [{"path": "tests/ac01.py"}], self.p.path))
        # a class word of the harness that is no folder of the path (the report of the Gradle sample): it counts
        self.assertTrue(build._of_tests("acceptance.acceptance_limit", [{"path": "tests/acceptance_limit.sh"}],
                                        self.p.path))


class NotReached(unittest.TestCase):
    """A real run (2026-12-22): a new Java acceptance test that does not compile yet stops its module, so the reports
    name no test of it. That is no proof that the test command does not reach it."""

    def setUp(self):
        self.p = Project()
        self.addCleanup(self.p.remove)
        self.path = "api/src/test/java/com/x/CreditedAmountAcceptanceTest.java"
        self.run = {"exit": 1, "tests": 229, "ran": ["com.x.shared.StoreTest.applies"], "failed": []}

    def record(self, tests, failed):
        import json
        os.makedirs(os.path.join(self.p.path, ".temper"), exist_ok=True)
        with open(os.path.join(self.p.path, ".temper", "ledger.jsonl"), "a") as f:
            f.write(json.dumps({"kind": "acceptance", "id": self.path, "exit": 1, "tests": tests,
                                "failed": failed}) + "\n")

    def test_a_red_that_ran_no_test_is_not_called_not_reached(self):
        self.record(0, None)  # the test does not compile: its own run ran no test
        self.assertIsNone(build.not_reached(self.p.path, self.run, [{"path": self.path, "built": False}]))

    def test_a_red_that_ran_its_tests_and_is_not_in_the_reports_is_not_reached(self):
        self.record(2, [["com.x.CreditedAmountAcceptanceTest.a", "boom"]])
        self.assertEqual(build.not_reached(self.p.path, self.run, [{"path": self.path, "built": False}]),
                         [self.path])

    def test_only_the_last_own_run_counts(self):
        self.record(0, None)
        self.record(2, [["com.x.CreditedAmountAcceptanceTest.a", "boom"]])  # it compiles now and still is not run
        self.assertEqual(build.not_reached(self.p.path, self.run, [{"path": self.path}]), [self.path])


class MovedBase(unittest.TestCase):
    """A real run (2026-12-22): the plan was written on one commit of main and Build started on a newer one, which
    added docs/decisions/0023-*.md. The plan still made a new 0023 file, and two repairs did not rename it."""

    def setUp(self):
        import subprocess
        self.p = Project()
        self.addCleanup(self.p.remove)
        self.git = lambda *a: subprocess.run(["git", "-C", self.p.path] + list(a), check=True, capture_output=True,
                                             text=True).stdout.strip()
        self.git("config", "user.email", "t@t")
        self.git("config", "user.name", "t")
        self.p.write("docs/decisions/0022-old.md", "x")
        self.p.write("src/a.py", "x")
        self.git("add", "-A")
        self.git("commit", "-qm", "one")
        self.old = self.git("rev-parse", "HEAD")
        self.p.write("docs/decisions/0023-adopt-the-wallet.md", "x")
        self.p.write("src/b.py", "x")
        self.git("add", "-A")
        self.git("commit", "-qm", "two")
        self.head = self.git("rev-parse", "HEAD")

    def test_a_new_numbered_file_that_main_took_gets_the_next_free_number(self):
        files = ["docs/decisions/0023-one-usage-event.md", "src/a.py", "src/c.py"]
        self.assertEqual(build.base_clashes(self.p.path, self.old, self.head, files),
                         [{"path": "docs/decisions/0023-one-usage-event.md",
                           "new": "docs/decisions/0024-one-usage-event.md",
                           "added": "docs/decisions/0023-adopt-the-wallet.md"}])

    def test_the_same_new_path_is_a_clash_with_no_new_name(self):
        self.assertEqual(build.base_clashes(self.p.path, self.old, self.head, ["src/b.py"]),
                         [{"path": "src/b.py", "new": None, "added": "src/b.py"}])

    def test_no_move_no_clash(self):
        self.assertEqual(build.base_clashes(self.p.path, self.head, self.head, ["docs/decisions/0023-x.md"]), [])
        self.assertEqual(build.base_clashes(self.p.path, None, self.head, ["docs/decisions/0023-x.md"]), [])

    def test_the_rename_changes_the_plan_and_the_tasks_and_tells_the_build_agent(self):
        old, new = "docs/decisions/0023-one-usage-event.md", "docs/decisions/0024-one-usage-event.md"
        state = {"slug": "run", "tasks": [{"id": "T1", "files": [old, "src/c.py"]}], "show_next": []}
        spec = os.path.join(self.p.path, ".temper", "specs", "run")
        os.makedirs(spec)
        with open(os.path.join(spec, "plan.md"), "w") as f:
            f.write("- Files: `%s`, `src/c.py`\nADR-0023 in %s\n" % (old, old))
        build.rename_clashes(self.p.path, state, [{"path": old, "new": new,
                                                   "added": "docs/decisions/0023-adopt-the-wallet.md"}])
        with open(os.path.join(spec, "plan.md")) as f:
            text = f.read()
        self.assertNotIn(old, text)
        self.assertEqual(text.count(new), 2)
        self.assertEqual(state["tasks"][0]["files"], [new, "src/c.py"])
        self.assertIn(new, state["show_next"][-1])
        self.assertEqual(state["base_renamed"], [{"path": old, "new": new,
                                                  "added": "docs/decisions/0023-adopt-the-wallet.md"}])
        self.assertTrue(any(new in line and "number" in line for line in build.renamed_lines(state)))


class Recovery(unittest.TestCase):
    """0.2.0 FE repair: the stash recovery that Temper advises after a missing red run counts, and the summary says
    "recovered" only when the code was there."""

    def setUp(self):
        self.p = Project()
        self.addCleanup(self.p.remove)

    def run_of(self, kind, code, began=0.0):
        return {"id": "T1", "kind": kind, "exit": 1 if kind == "task-red" else 0, "code": {"src/a.py": [code, None]},
                "began": began, "tests": 1, "failed": [["t", "boom"]] if kind == "task-red" else []}

    def test_the_order_check_starts_again_after_a_missing_red_run(self):
        t = {"code": {"src/a.py": "absent"}, "files": ["src/a.py"]}
        records = [self.run_of("task-green", "H"), self.run_of("task-red", "absent"), self.run_of("task-green", "H")]
        self.assertIsNotNone(build.order_problem(t, records, "T1"))
        self.assertIsNone(build.order_problem(dict(t, order_from=1), records, "T1"))

    def test_code_written(self):
        t = {"files": ["src/a.py"], "code": {"src/a.py": "absent"}}
        self.assertFalse(build.code_written(self.p.path, t))
        self.p.write("src/a.py", "x = 1\n")
        self.assertTrue(build.code_written(self.p.path, t))
        self.assertTrue(build.code_written(self.p.path, {"files": ["src/a.py"]}))  # a state of an earlier version
