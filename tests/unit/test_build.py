"""The checks of Build: a red run then a green run for each task, and the acceptance tests."""
import os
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


if __name__ == "__main__":
    unittest.main()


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
                                                          "kind": "changed"}}
        question = " ".join(build._failed_ask(state)["question"].split())
        self.assertIn("What to do: when the acceptance test is wrong, choose Change the plan and name the test and "
                      "each changed support file in the Files of a task", question)
        self.assertIn("When the code is wrong, choose Repair again: the agent puts the test back", question)

    def test_an_agent_that_stopped_gets_its_reason_not_the_note_for_no_red_run(self):
        note = failure.note("T8 has no task red run", "The api test module does not compile.\nIt calls a removed read.")
        self.assertTrue(note.startswith("Your last attempt stopped: The api test module does not compile. It calls"))
        self.assertIn("run task stop again with it", note)
        self.assertNotIn("git stash", note)

class ApprovedChanges(unittest.TestCase):
    """An acceptance test changes only when a task of the group names it, and each changed helper, in its Files."""

    def setUp(self):
        self.p = Project()
        self.root = self.p.path
        for rel in ("tests/test_accept.py", "tests/fixtures.py"):
            os.makedirs(os.path.dirname(os.path.join(self.root, rel)), exist_ok=True)
            with open(os.path.join(self.root, rel), "w") as f:
                f.write("x\n")
        self.e = {"path": "tests/test_accept.py", "where": "project", "criteria": ["AC-01"],
                  "digest": acceptance.digest(os.path.join(self.root, "tests/test_accept.py")),
                  "support_digests": {"tests/fixtures.py": acceptance.digest(
                      os.path.join(self.root, "tests/fixtures.py"))}}

    def tearDown(self):
        self.p.remove()

    def change(self, rel):
        with open(os.path.join(self.root, rel), "a") as f:
            f.write("y\n")

    def group(self, *files):
        return {"id": "G2", "tasks": [{"id": "T8", "files": ["src/a.py"] + list(files)}]}

    def test_a_test_that_no_task_names_may_not_change(self):
        self.change("tests/test_accept.py")
        self.assertEqual(build.approved_changes(self.root, {"acceptance": [self.e]}, self.group()),
                         (["tests/test_accept.py"], []))

    def test_a_test_that_a_task_names_may_change_and_its_new_digest_is_recorded(self):
        self.change("tests/test_accept.py")
        changed, approved = build.approved_changes(self.root, {"acceptance": [self.e]},
                                                   self.group("tests/test_accept.py"))
        self.assertEqual((changed, approved), ([], [(self.e, ["tests/test_accept.py"])]))
        acceptance.record_digests(self.root, self.e)
        self.assertTrue(acceptance.unchanged(self.root, self.e))

    def test_a_changed_helper_that_no_task_names_keeps_the_test_closed(self):
        self.change("tests/test_accept.py")
        self.change("tests/fixtures.py")
        changed, _ = build.approved_changes(self.root, {"acceptance": [self.e]}, self.group("tests/test_accept.py"))
        self.assertEqual(changed, ["tests/test_accept.py", "tests/fixtures.py"])  # the support file is named too
        self.assertEqual(acceptance.changed_files(self.root, self.e), ["tests/test_accept.py", "tests/fixtures.py"])

    def test_a_changed_support_file_alone_is_named(self):
        """A real run (2026-12-16): a repair changed the support file of an acceptance test; the question named only
        the tests, and file-no-group offered Allow for the support file."""
        self.change("tests/fixtures.py")
        self.assertEqual(build.approved_changes(self.root, {"acceptance": [self.e]}, self.group()),
                         (["tests/fixtures.py"], []))

    def test_the_report_and_the_text_of_the_merge_request_list_each_changed_test(self):
        from temper_lib import finish
        state = {"acceptance_changes": [{"group": "G2", "path": "tests/test_accept.py",
                                         "files": ["tests/test_accept.py"]}]}
        self.assertEqual(finish.tests_changed(state), [
            "- tests/test_accept.py: the acceptance test changed in G2 (tests/test_accept.py), as the plan that you "
            "approved says"])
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


class StillBuild(unittest.TestCase):
    """A hidden acceptance test that a later group needs must still build at the end of each group."""

    def setUp(self):
        self.p = Project()
        self.root = self.p.path
        self.found = {"groups": [{"id": "G1"}, {"id": "G2"}], "criteria": {"AC-01": {"group": "G2"}}}

    def tearDown(self):
        self.p.remove()

    def entry(self, command, built=True):
        rel = "tests/test_accept.py"
        os.makedirs(os.path.join(self.root, "tests"), exist_ok=True)
        with open(os.path.join(self.root, rel), "w") as f:
            f.write("x\n")
        e = {"path": rel, "criteria": ["AC-01"], "command": command, "where": "project", "built": built}
        acceptance.hide(self.root, e)
        return e

    def test_a_test_that_does_not_build_after_the_group_fails_the_group(self):
        e = self.entry("test -f tests/test_accept.py && echo 'E   ImportError: cannot import name find' && exit 1")
        problems = build.still_build(self.root, {"acceptance": [e]}, self.found, {"id": "G1"})
        self.assertTrue(problems[0].startswith("the acceptance test tests/test_accept.py (AC-01) built at its red run "
                                               "and does not build after G1"), problems)
        self.assertEqual(problems[1:], ["This run wrote no test report.",
                                        "The full output: .temper/logs/1-acceptance-builds-tests_test_accept.py.log"])
        self.assertEqual(e["where"], "hidden")
        self.assertFalse(os.path.exists(os.path.join(self.root, e["path"])))

    def test_a_test_that_is_red_on_its_assertion_is_right(self):
        report = os.path.join(ROOT, "tests", "unit", "reports", "pytest.xml")
        e = self.entry('cp %s "${PYTEST_ADDOPTS##*--junitxml=}"; exit 1' % report)
        self.assertEqual(build.still_build(self.root, {"acceptance": [e]}, self.found, {"id": "G1"}), [])

    def test_no_check_for_a_test_that_did_not_build_at_its_red_run_or_that_is_due_now(self):
        e = self.entry("echo 'COMPILATION ERROR'; exit 1", built=False)
        self.assertEqual(build.still_build(self.root, {"acceptance": [e]}, self.found, {"id": "G1"}), [])
        e["built"] = True
        self.assertEqual(build.still_build(self.root, {"acceptance": [e]}, self.found, {"id": "G2"}), [])
