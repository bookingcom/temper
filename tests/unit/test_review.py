"""The Review stage: the form of review.json, its checks, and the findings in the state."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "plugin", "scripts"))

from temper_lib import review, store, verify  # noqa: E402

GOOD = {"files_read": ["src/a.py", "tests/test_a.py"],
        "criteria": [{"id": "AC-01", "implemented": True, "test_proves_it": True, "reason": "the test checks 10"}],
        "findings": [{"level": "low", "file": "src/a.py", "line": 3, "claim": "the name is not clear"}]}


def finding(number, level="high", status="open", source="review"):
    return {"number": number, "level": level, "file": "src/a.py", "line": number, "claim": "claim %d" % number,
            "status": status, "reason": None, "source": source}


class Form(unittest.TestCase):
    def test_good(self):
        self.assertEqual(review.form_problems(GOOD, False, []), [])

    def test_three_lists(self):
        self.assertEqual(review.form_problems({"files_read": []}, False, []),
                         ["review.json has no list criteria", "review.json has no list findings"])
        self.assertEqual(review.form_problems([], False, []), ["review.json is not a JSON object"])

    def test_levels(self):
        bad = dict(GOOD, findings=[{"level": "major", "file": "a", "line": 1, "claim": "x"}])
        self.assertEqual(review.form_problems(bad, False, []),
                         ["finding 1 of review.json has the level major; use critical, high, medium or low"])

    def test_a_blocking_finding_names_its_file_and_line(self):
        """A blocking finding with no place sent the first repair, with no question, to guess where the fault is."""
        found = [{"level": "high", "file": "src/a.py", "line": None, "claim": "x"},
                 {"level": "low", "file": "", "line": None, "claim": "y"}]
        self.assertEqual(review.form_problems(dict(GOOD, findings=found), False, [], block=("critical", "high")),
                         ["finding 1 of review.json is at the level high, which blocks: give its file and its line "
                          "(a number) where the fault is"])
        found[0]["line"] = 12
        self.assertEqual(review.form_problems(dict(GOOD, findings=found), False, [], block=("critical", "high")), [])

    def test_entry_of_a_criterion(self):
        bad = dict(GOOD, criteria=[{"id": "AC-01", "implemented": "yes", "reason": "x"}])
        self.assertEqual(review.form_problems(bad, False, []),
                         ["entry 1 of criteria in review.json needs id, implemented (true or false), "
                          "test_proves_it (true or false) and reason"])

    def test_a_later_run_needs_answers_not_criteria(self):
        later = {"files_read": ["src/a.py"], "findings": []}
        self.assertEqual(review.form_problems(later, True, [2]),
                         ["review.json has no list answers", "answers in review.json has no entry for #2"])
        later["answers"] = [{"number": 2, "still_open": False}]
        self.assertEqual(review.form_problems(later, True, [2]), [])


class ReviewChecks(unittest.TestCase):
    def test_each_row(self):
        rows, reasons = review.form_rows(GOOD, ["src/a.py", "tests/test_a.py"], ["AC-01"], None)
        self.assertEqual(rows, [("pass", review.ROW_READ), ("pass", review.ROW_CRITERIA)])
        self.assertEqual(reasons, [])
        rows, reasons = review.form_rows(GOOD, ["src/a.py", "src/b.py"], ["AC-01", "AC-02"], None)
        self.assertEqual(rows, [("fail", review.ROW_READ), ("fail", review.ROW_CRITERIA)])
        self.assertEqual(reasons, ["files_read does not name these changed files: src/b.py",
                                   "criteria has no entry for AC-02"])

    def test_a_later_run_keeps_the_row_of_criteria(self):
        later = {"files_read": ["./src/a.py"], "findings": [], "answers": []}
        rows, reasons = review.form_rows(later, ["src/a.py"], ["AC-01"], "pass")
        self.assertEqual(rows, [("pass", review.ROW_READ), ("pass", review.ROW_CRITERIA)])
        self.assertEqual(reasons, [])

    def test_open_finding_row(self):
        state = {"findings": [finding(1, "high"), finding(2, "low")]}
        row = "no open finding that blocks (critical, high)"
        self.assertEqual(review.block_row(state, ["critical", "high"]), ("fail", row))
        state["findings"][0]["status"] = "accepted"
        self.assertEqual(review.block_row(state, ["critical", "high"]), ("pass", row))
        self.assertEqual(review.block_row(state, []), ("pass", "no open finding that blocks (no level blocks)"))

    def test_ids_of_the_criteria(self):
        self.assertEqual(review.id_list(["AC-%02d" % n for n in range(1, 10)]), "AC-01 to AC-09")
        self.assertEqual(review.id_list(["AC-01", "AC-02", "AC-04", "AC-05", "AC-06"]), "AC-01, AC-02, AC-04 to AC-06")

    def test_false_is_high(self):
        state = {"findings": []}
        data = dict(GOOD, criteria=[
            {"id": "AC-01", "implemented": True, "test_proves_it": False, "reason": "the test mocks the rule"},
            {"id": "AC-02", "implemented": False, "test_proves_it": False, "reason": "no code for admins"}])
        review.merge(state, data, later=False)
        got = [(f["number"], f["level"], f["claim"]) for f in state["findings"]]
        self.assertEqual(got, [(1, "high", "the test mocks the rule (AC-01: the test proves it: no)"),
                               (2, "high", "no code for admins (AC-02: implemented: no)"),
                               (3, "low", "the name is not clear")])

    def test_a_repaired_criterion_has_the_newer_verdict(self):
        """A later review gives no criteria: the repaired finding of a criterion is its newer verdict."""
        state = {"findings": []}
        data = dict(GOOD, findings=[], criteria=[
            {"id": "AC-01", "implemented": True, "test_proves_it": False, "reason": "the test mocks the rule"},
            {"id": "AC-02", "implemented": False, "test_proves_it": False, "reason": "no code for admins"}])
        review.merge(state, data, later=False)
        self.assertIsNone(review.criterion_repair(state, "AC-01"))
        state["findings"][0].update(status="repaired", repaired_by=2)
        self.assertEqual(review.criterion_repair(state, "AC-01"), "repair 2")
        self.assertIsNone(review.criterion_repair(state, "AC-02"))
        state["findings"][1].update(status="repaired", repaired_by="change 1")
        self.assertEqual(review.criterion_repair(state, "AC-02"), "change 1")
        self.assertIsNone(review.criterion_repair(state, "AC-1"))

    def test_by_hand_is_not_a_finding(self):
        """No test can prove a [by hand] criterion by design."""
        state = {"findings": []}
        data = dict(GOOD, findings=[], criteria=[
            {"id": "AC-01", "implemented": True, "test_proves_it": False, "reason": "a person reads it"},
            {"id": "AC-02", "implemented": False, "test_proves_it": False, "reason": "no code"}])
        review.merge(state, data, later=False, by_hand={"AC-01"})
        self.assertEqual([f["claim"] for f in state["findings"]], ["no code (AC-02: implemented: no)"])
        self.assertEqual(review.by_hand_line({"AC-01": "the error text is easy to read"}),
                         "Check by hand: AC-01 the error text is easy to read")
        self.assertIsNone(review.by_hand_line({}))

    def test_the_title_of_a_repair(self):
        """A real run (2026-12-15): the subject "Unplanned change to the amount format" read as if the commit made
        that change. The subject says that the commit repairs findings; the body lists their titles."""
        no_file = dict(finding(1, "high"), file=None, claim="AC-02 is not met")
        medium = dict(finding(2, "medium"), file="a.py", claim="a medium fault")
        high = dict(finding(3, "high"), file="b.py", claim="a high fault")
        title = review.repair_message("ABC-1", 4, [no_file, medium, high]).splitlines()[0]
        self.assertEqual(title, "fix(ABC-1): repair of 3 review findings")
        title = review.repair_message("ABC-1", 4, [high]).splitlines()[0]
        self.assertEqual(title, "fix(ABC-1): repair of: a high fault")

    def test_out_of_scope_stays_open_and_is_not_repaired(self):
        """Only the person can accept a part of the intent that is left out."""
        state = {"findings": [finding(1), finding(2)]}
        data = {"files_read": [], "findings": [], "answers": [
            {"number": 1, "still_open": False, "out_of_scope": True}, {"number": 2, "still_open": False}]}
        review.merge(state, data, later=True)
        self.assertEqual([(f["number"], f["status"], f.get("out_of_scope")) for f in state["findings"]],
                         [(1, "open", True), (2, "repaired", None)])
        self.assertEqual(review.repairable(state, state["findings"][:1]), [])
        self.assertEqual(review.scope_lines(state), ["#1: a part of the intent is out of scope, the agent says. Only "
                                                     "you can accept it, with a reason: Repair is not offered for it."])

    def test_numbers_stay(self):
        state = {"findings": [finding(1), finding(2), finding(3, status="accepted")]}
        data = {"files_read": [], "findings": [{"level": "medium", "file": "b", "line": None, "claim": "new"}],
                "answers": [{"number": 1, "still_open": False}, {"number": 2, "still_open": True, "reason": "x"}]}
        self.assertEqual(review.answers_needed(state), [1, 2])
        review.merge(state, data, later=True)
        got = [(f["number"], f["status"]) for f in state["findings"]]
        self.assertEqual(got, [(1, "repaired"), (2, "open"), (3, "accepted"), (4, "open")])
        self.assertEqual(state["findings"][1]["still"], "x")

    def test_a_still_open_answer_needs_a_reason(self):
        """The reviewer says what the repair did not do."""
        data = {"files_read": [], "findings": [], "answers": [{"number": 2, "still_open": True}]}
        self.assertEqual(review.form_problems(data, True, [2]), [
            "entry 1 of answers in review.json is still open: give its reason (what the repair did not do)"])
        data["answers"][0]["reason"] = "the test still cannot fail"
        self.assertEqual(review.form_problems(data, True, [2]), [])

    def test_two_repairs_that_left_it_open(self):
        """After 2 repairs that left a finding open, Repair is not offered."""
        state = {"findings": [finding(1), finding(2)], "acceptance": [],
                 "review_repairs": [{"n": 1, "for": [1, 2]}, {"n": 2, "for": [1]}]}
        self.assertEqual([f["number"] for f in review.repairable(state, state["findings"])], [2])
        self.assertEqual(review.tried_lines(state), ["#1: 2 repairs left it open. Repair is not offered for it "
                                                     "again."])

    def test_a_finding_that_a_repair_by_rule_left_open_points_at_the_approach(self):
        """The question says that the fault of a finding still open after a repair by rule can be in its approach."""
        state = {"findings": [finding(1), finding(2), finding(3, status="repaired")], "acceptance": [],
                 "review_repairs": [{"n": 1, "for": [1, 3], "rule": True}, {"n": 2, "for": [2]}]}
        self.assertEqual(review.rule_lines(state), ["#1 is still open after repair 1 by rule: the fault can be in the "
                                                    "approach of its task, not only in its code."])

    def test_write_the_test_again_with_a_finding_that_has_no_file(self):
        """A real run (2026-12-21): after `task wrong R1`, open findings with no file (a criterion not implemented)
        and with a code file were all locked on the test, and the findings question crashed in sorted()."""
        import shutil
        import tempfile
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        test = "tests/AcceptanceTest.java"
        found = [dict(finding(1), file=None, line=None, test_file=test, wrong_reason="the test requires it"),
                 dict(finding(2), file="src/Code.java", test_file=test)]
        state = {"slug": "run", "route": "full", "stage": "review", "step": "findings",
                 "acceptance": [{"path": test, "criteria": ["AC-01"], "command": "true"}], "findings": found,
                 "review_repairs": [{"n": 1, "for": [1, 2], "commit": None, "files": 0, "stage": "review",
                                     "wrong": [test], "empty": True}], "last_fix": "repair"}
        ask = review._findings_ask(root, state)
        write = [o for o in ask["options"] if o["label"] == review.WRITE]
        self.assertTrue(write)
        self.assertIn(test, write[0]["description"])
        self.assertNotIn("None", write[0]["description"])

    def test_change_the_plan_after_a_repair_by_rule_closes_the_findings_and_starts_the_plan_agent(self):
        """A finding still open after a repair by rule: the person can go back to the plan. Each open finding closes
        as replanned, so that the next Review starts clean; the plan agent gets the findings."""
        import shutil
        import tempfile
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        repair = {"n": 1, "for": [1], "rule": True, "commit": "abc", "files": 1, "stage": "review"}
        state = {"slug": "run", "route": "full", "stage": "review", "step": "findings", "acceptance": [],
                 "findings": [finding(1), finding(2, "low")], "review_repairs": [dict(repair)],
                 "groups": [{"id": "G1", "commit": "c1"}], "last_fix": "repair"}
        labels = [o["label"] for o in review._findings_ask(root, state)["options"]]
        self.assertIn(review.REPLAN, labels)
        self.assertNotIn(review.REPLAN, [o["label"] for o in review._findings_ask(root, dict(
            state, route="lite"))["options"]])  # lite and the bug run have no plan
        check = dict(state, findings=[finding(1, source="check"), finding(2, "low")])
        self.assertNotIn(review.REPLAN, [o["label"] for o in review._findings_ask(root, check)["options"]])
        self.assertEqual(review.rule_lines(check), [])  # a failed command of Check has no approach of a task
        review.choose(root, state, review.REPLAN)
        self.assertEqual([f["status"] for f in state["findings"]], ["replanned", "replanned"])
        self.assertEqual((state["stage"], state["step"], state["replans"]), ("plan", "plan-agent", 1))
        self.assertIn("claim 1", state["agent_note"])
        self.assertIn("a new id", state["agent_note"])
        self.assertEqual(state["replanned_repairs"], [repair])
        self.assertEqual(review._status(state["findings"][0], ["critical", "high"]),
                         "closed: you chose Change the plan")

    def test_blocking_and_build_findings(self):
        state = {"findings": [finding(1, "high"), finding(2, "low"), finding(3, "low", source="build"),
                              finding(4, "critical", status="repaired")]}
        self.assertEqual([f["number"] for f in review.blocking(state, ["critical", "high"])], [1, 3])
        self.assertEqual(review.answers_needed(state), [1, 2])

    def test_line_of_a_finding(self):
        self.assertEqual(review.finding_line(finding(2)), "#2 [high]  src/a.py:2   claim 2")
        f = dict(finding(3, source="build"), line=None)
        self.assertEqual(review.finding_line(f), "#3 [build check]  src/a.py   claim 3")


class Effects(unittest.TestCase):
    """A failed acceptance test or test command that comes from a finding on an acceptance test file."""

    def state(self, status="open"):
        locked = dict(finding(1), file="tests/ac01.sh", status=status, reason="the test is wrong" if
                      status == "accepted" else None)
        return {"acceptance": [{"path": "tests/ac01.sh"}, {"path": "tests/ac02.sh"}], "findings": [
            locked,
            dict(finding(2, source="build"), file="tests/ac01.sh", claim="the acceptance test failed (sh x, exit 1)",
                 effect="acceptance"),
            dict(finding(3, source="build"), file="tests/ac02.sh", claim="the acceptance test failed (sh y, exit 1)",
                 effect="acceptance"),
            dict(finding(4, source="build"), file=None, claim="the test command of the run failed (make test)",
                 effect="suite"),
            dict(finding(5, source="check"), file=None, claim="exit 2", check="test", row="the tests pass"),
            dict(finding(6, source="check"), file=None, claim="exit 1", check="lint", row="lint passes"),
            finding(7)]}

    def test_cause(self):
        state = self.state()
        causes = [review.cause(state, f) for f in state["findings"]]
        self.assertEqual([c["number"] if c else None for c in causes], [None, 1, None, 1, 1, None, None])

    def test_the_effect_and_the_criterion_are_fields_not_words(self):
        """Temper reads the fields that it stored with a finding, never the words of its claim."""
        state = self.state()
        words_only = dict(state["findings"][1])
        words_only.pop("effect")
        self.assertIsNone(review.cause(state, words_only))
        done = {"findings": [dict(finding(1), status="repaired", repaired_by=2, criterion="AC-01",
                                  claim="it is not there"),
                             dict(finding(2), status="repaired", repaired_by=3, claim="x (AC-02: implemented: no)")]}
        self.assertEqual(review.criterion_repair(done, "AC-01"), "repair 2")
        self.assertIsNone(review.criterion_repair(done, "AC-02"))

    def test_no_cause_when_the_finding_is_repaired(self):
        state = self.state("repaired")
        self.assertEqual([review.cause(state, f) for f in state["findings"]], [None] * 7)

    def test_an_effect_is_not_repairable(self):
        state = self.state()
        self.assertEqual([f["number"] for f in review.repairable(state, state["findings"])], [3, 6, 7])

    def test_an_accept_covers_each_effect(self):
        state = self.state("accepted")
        accepted = []
        old, review.gates.accept = review.gates.accept, lambda root, stage, row: accepted.append((stage, row))
        try:
            review.link("/nowhere", state)
        finally:
            review.gates.accept = old
        self.assertEqual([f["number"] for f in state["findings"] if f["status"] == "accepted"], [1, 2, 4, 5])
        self.assertEqual(state["findings"][1]["reason"], "the effect of #1: the test is wrong")
        self.assertEqual(accepted, [("check", "the tests pass")])

    def test_an_open_cause_accepts_nothing(self):
        state = self.state()
        review.link("/nowhere", state)
        self.assertEqual([f["status"] for f in state["findings"]], ["open"] * 7)


def git_project():
    """A throwaway git project with a commit, and its first commit id."""
    import subprocess
    import tempfile
    root = os.path.realpath(tempfile.mkdtemp(prefix="temper-test-"))
    for args in (["init", "-q"], ["config", "user.name", "T"], ["config", "user.email", "t@example.invalid"]):
        subprocess.run(["git", "-C", root] + args, check=True)
    return root


def git(root, *args):
    import subprocess
    return subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True, check=True).stdout.strip()


def put(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class RepairProofs(unittest.TestCase):
    """A real run (2026-12-15): the repair of #2-#6 committed and ran the proof test of #1, which failed, so the build
    agent started again with no need. A repair runs and commits only the proof tests of its own findings."""

    def setUp(self):
        import shutil
        self.root = root = git_project()
        self.addCleanup(shutil.rmtree, root, True)
        put(root, "src/a.py", "A = 1\n")
        put(root, "tests/ac01.sh", "exit 0\n")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "start")
        put(root, "tests/proof_1.sh", "exit 1\n")  # the proof of #1: it fails while #1 is open
        put(root, "tests/proof_2.sh", "exit 0\n")  # the proof of #2: the repair makes it pass
        proof = lambda n: {"path": "tests/proof_%d.sh" % n, "command": "sh tests/proof_%d.sh" % n,  # noqa: E731
                           "message": "x", "digest": store.digest(os.path.join(root, "tests/proof_%d.sh" % n))}
        self.state = {"slug": "run", "stage": "review", "step": "findings", "base": git(root, "rev-parse", "HEAD"),
                      "request": "x", "start_dirty": {}, "review_repairs": [], "review_runs": 1, "commits": [],
                      "acceptance": [{"path": "tests/ac01.sh", "criteria": ["AC-01"], "command": "sh tests/ac01.sh",
                                      "where": "project",
                                      "digest": store.digest(os.path.join(root, "tests/ac01.sh"))}],
                      "findings": [dict(finding(1), file="tests/ac01.sh", verify="proven", proof=proof(1)),
                                   dict(finding(2), verify="proven", proof=proof(2))]}

    def test_the_proof_of_a_finding_out_of_the_repair_does_not_run_and_is_not_committed(self):
        review.choose(self.root, self.state, review.REPAIR)
        self.assertEqual(self.state["review_repairs"][-1]["for"], [2])  # #1 is on an acceptance test
        self.assertFalse(os.path.exists(os.path.join(self.root, "tests/proof_1.sh")))
        self.assertTrue(os.path.isfile(verify.hidden(self.root, "tests/proof_1.sh")))
        self.assertNotIn("tests/proof_1.sh", review.repair_prompt(self.root, self.state, [], []))
        put(self.root, "src/a.py", "A = 2\n")  # the repair of #2
        review.repair_after(self.root, self.state)
        self.assertEqual(self.state["step"], "review-agent")  # no second start of the build agent
        self.assertEqual([f["number"] for f in self.state["findings"]], [1, 2])  # no finding of Build
        self.assertEqual(sorted(git(self.root, "show", "--name-only", "--format=", "HEAD").split()),
                         ["src/a.py", "tests/proof_2.sh"])
        with open(os.path.join(self.root, ".temper", "ledger.jsonl"), encoding="utf-8") as f:
            runs = [json.loads(line)["id"] for line in f if line.strip()]
        self.assertEqual(runs, ["tests/ac01.sh", "tests/proof_2.sh"])

    def test_the_proof_comes_back_with_the_repair_of_its_finding_and_an_accept_removes_it(self):
        review.choose(self.root, self.state, review.REPAIR)
        verify.place(self.root, self.state, [1])
        self.assertTrue(os.path.isfile(os.path.join(self.root, "tests/proof_1.sh")))
        verify.place(self.root, self.state, [2])
        verify.accept(self.root, self.state["findings"][0])
        self.assertTrue(self.state["findings"][0]["proof_removed"])
        self.assertFalse(os.path.exists(verify.hidden(self.root, "tests/proof_1.sh")))

    def test_a_failed_proof_is_linked_to_its_finding_and_is_not_repaired(self):
        """The proof of #2 fails after the repair of #2: the finding of Build has proof_of 2, the question says that
        it comes from #2, and Repair does not offer it."""
        put(self.root, "tests/proof_2.sh", "exit 1\n")
        self.state["findings"][1]["proof"]["digest"] = store.digest(os.path.join(self.root, "tests/proof_2.sh"))
        review.choose(self.root, self.state, review.REPAIR)
        put(self.root, "src/a.py", "A = 2\n")
        review.repair_after(self.root, self.state)
        self.assertEqual(self.state["step"], "review-repair-agent")  # the one start by rule
        review.repair_after(self.root, self.state)
        added = self.state["findings"][2]
        self.assertEqual((added["source"], added["effect"], added["proof_of"]), ("build", "proof", 2))
        self.assertIs(review.cause(self.state, added), self.state["findings"][1])
        self.assertNotIn(added, review.repairable(self.state, self.state["findings"]))
        self.state["step"] = "findings"
        old, review._levels = review._levels, lambda root: ["critical", "high"]
        try:
            question = review._findings_ask(self.root, self.state)["question"]
        finally:
            review._levels = old
        self.assertIn("#3 comes from #2: a repair does not take it.", question)


class RewriteRename(unittest.TestCase):
    """A real run (2026-12-15): the finding asked to rename the acceptance test A_IT.java to A_PactTest.java, and
    Write the test again refused the new file. A deleted file of the rewrite with one new test file in its folder is
    a rename, from git; the manifest gives the new path and command."""

    def setUp(self):
        import shutil
        self.root = root = git_project()
        self.addCleanup(shutil.rmtree, root, True)
        self.old, self.new = "src/test/java/a/A_IT.java", "src/test/java/a/A_PactTest.java"
        put(root, self.old, "class A_IT {}\n")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "start")
        self.entry = {"path": self.old, "criteria": ["AC-01"], "command": "mvn -q verify -Dit.test=A_IT",
                      "where": "project", "digest": store.digest(os.path.join(root, self.old))}
        self.state = {"slug": "run", "stage": "review", "step": "findings", "acceptance": [self.entry],
                      "review_repairs": [], "findings": [dict(finding(1), file=self.old)]}
        review.choose(root, self.state, review.WRITE)

    def manifest(self, path):
        put(self.root, review.acceptance.MANIFEST, json.dumps({"tests": [
            {"path": path, "criteria": ["AC-01"], "command": "mvn -q test -Dtest=A_PactTest"}]}))

    def test_a_rename_with_a_manifest_line_moves_the_entry(self):
        os.remove(os.path.join(self.root, self.old))
        put(self.root, self.new, "class A_PactTest {}\n")
        self.manifest(self.new)
        with mock.patch.object(review.testguard, "is_test", side_effect=AssertionError("a guess from a name")):
            self.assertEqual(review.agent_done(self.root, self.state, "acceptance")[0], [])  # git + the manifest
        self.assertEqual((self.entry["path"], self.entry["command"]), (self.new, "mvn -q test -Dtest=A_PactTest"))
        self.assertEqual(self.entry["digest"], store.digest(os.path.join(self.root, self.new)))
        self.assertEqual(self.state["findings"][0]["file"], self.new)
        self.assertEqual(self.state["step"], "repair-after")

    def test_a_rename_with_no_manifest_line_fails_with_its_reason(self):
        os.remove(os.path.join(self.root, self.old))
        put(self.root, self.new, "class A_PactTest {}\n")
        reasons = review.agent_done(self.root, self.state, "acceptance")[0]
        self.assertEqual(len(reasons), 1)
        self.assertTrue(reasons[0].startswith("%s is deleted and %s is new: for a rename, write " % (
            self.old, self.new)), reasons)
        self.assertEqual(self.entry["path"], self.old)

    def test_a_new_file_in_another_folder_is_no_rename(self):
        os.remove(os.path.join(self.root, self.old))
        put(self.root, "src/test/java/b/A_PactTest.java", "class A_PactTest {}\n")
        self.manifest("src/test/java/b/A_PactTest.java")
        reasons = review.agent_done(self.root, self.state, "acceptance")[0]
        self.assertIn("%s is deleted: write it again at its path, or rename it to one new test file in its folder "
                      "and declare it in .temper/acceptance/manifest.json" % self.old, reasons)
        self.assertIn("only the acceptance tests may change; these changed too: src/test/java/b/A_PactTest.java",
                      reasons)


class Decisions(unittest.TestCase):
    """The first review says, for each decision record of the intent, if the change obeys it."""

    RECORD = "docs/decisions/0003-a-failed-read-fails-the-request.md"

    def test_each_record_needs_an_entry(self):
        self.assertEqual(review.form_problems(GOOD, False, [], False, [self.RECORD]),
                         ["review.json has no list decisions: one entry for each decision record of the intent "
                          "(%s)" % self.RECORD])
        good = dict(GOOD, decisions=[{"file": self.RECORD, "obeyed": True, "reason": "an outage fails"}])
        self.assertEqual(review.form_problems(good, False, [], False, [self.RECORD]), [])

    def test_a_record_that_is_not_obeyed_needs_a_high_finding(self):
        bad = dict(GOOD, decisions=[{"file": self.RECORD, "obeyed": False, "reason": "an outage lists nothing"}])
        self.assertIn("decisions says that the change does not obey %s: write a finding at the level high or "
                      "critical with \"record\": \"%s\"" % (self.RECORD, self.RECORD),
                      review.form_problems(bad, False, [], False, [self.RECORD]))
        named = dict(bad, findings=[{"level": "high", "file": "Search.java", "line": 1,
                                     "claim": "breaks 0003-a-failed-read-fails-the-request.md"}])
        self.assertEqual(len(review.form_problems(named, False, [], False, [self.RECORD])), 1)  # words do not count
        found = dict(bad, findings=[{"level": "high", "file": "Search.java", "line": 1, "claim": "x",
                                     "record": self.RECORD}])
        self.assertEqual(review.form_problems(found, False, [], False, [self.RECORD]), [])


class RepairDesign(unittest.TestCase):
    """A repair declares one closed fact before it ends: `repair design same` or `repair design changed`."""

    def state(self, step="review-repair-agent", **more):
        return dict({"step": step, "review_repairs": [{"n": 1, "for": [1], "commit": None, "files": 0}]}, **more)

    def test_the_closed_values(self):
        with mock.patch.object(store, "save_state"):
            state = self.state()
            review.cmd_design("/x", state, "same", "")
            self.assertEqual((state["review_repairs"][-1]["design"], state["review_repairs"][-1]["design_reason"]),
                             ("same", None))
            with self.assertRaises(store.Stop) as stop:
                review.cmd_design("/x", self.state(), "bigger", "")
            self.assertEqual(stop.exception.line, "Give same or changed: temper.py repair design same|changed")

    def test_changed_needs_the_reason(self):
        with mock.patch.object(store, "save_state"):
            with self.assertRaises(store.Stop) as stop:
                review.cmd_design("/x", self.state(), "changed", " \n")
            self.assertIn("Give the reason on standard input", stop.exception.line)
            state = self.state()
            review.cmd_design("/x", state, "changed", "a new flag\n")
            self.assertEqual(state["review_repairs"][-1]["design_reason"], "a new flag")

    def test_only_while_a_repair_runs_or_waits_at_agent_failed(self):
        with self.assertRaises(store.Stop):
            review.cmd_design("/x", self.state(step="task-agent"), "same", "")
        with mock.patch.object(store, "save_state"):
            state = self.state(step="agent-failed", failed_agent="repair")
            review.cmd_design("/x", state, "same", "")
            self.assertEqual(state["review_repairs"][-1]["design"], "same")

    def test_the_row_repairs_says_what_the_person_chose(self):
        r = {"n": 1, "for": [1], "commit": "abc1234", "files": 2, "design": "changed", "design_answer": "kept"}
        self.assertEqual(review.fix_line({}, "repair", r), "repair 1 (abc1234, 2 files): #1; it changed the design: "
                                                            "you kept it")
        self.assertEqual(review.fix_line({}, "repair", dict(r, design="same")), "repair 1 (abc1234, 2 files): #1")


class RetryByRule(unittest.TestCase):
    """No impossible task: one more start by rule goes only to an agent that may change the failed files."""

    def test_the_agent_of_each_fix(self):
        self.assertEqual(review.retry_step("repair", {"n": 1}), "review-repair-agent")  # the build agent: the code
        self.assertEqual(review.retry_step("change", {"n": 1}), "change-agent")
        # the acceptance agent may change only the test; its new test fails until the code is repaired
        self.assertIsNone(review.retry_step("repair", {"n": 1, "rewrite": ["tests/ac01.sh"]}))

    def test_the_advice_of_the_question(self):
        locked = dict(finding(1), file="tests/ac01.sh")
        state = {"acceptance": [{"path": "tests/ac01.sh"}], "review_repairs": []}
        self.assertEqual(review.advice(state, [review.WRITE, review.ACCEPT, "Stop"], [locked, finding(2)], [locked]),
                         ["What to do: 1. Write the test again. The new test can fail until the code is repaired: "
                          "that is right. 2. Then Repair these findings (#2)."])
        failed = dict(finding(3, source="build"), effect="acceptance")
        state["review_repairs"] = [{"n": 1, "rewrite": ["tests/ac01.sh"], "for": [1]}]
        self.assertEqual(review.advice(state, [review.REPAIR, review.ACCEPT, "Stop"], [failed, finding(2)]),
                         ["The new test fails because the code is not repaired yet (#2 is open). What to do: Repair "
                          "these findings."])


    def test_a_test_finding_below_the_blocking_level_is_a_note(self):
        """The owner (2026-12-16): Write the test again comes first only for a blocking finding on a test."""
        locked = dict(finding(1), file="tests/ac01.sh")
        state = {"acceptance": [{"path": "tests/ac01.sh"}], "review_repairs": []}
        self.assertEqual(review.advice(state, [review.WRITE, review.REPAIR, review.ACCEPT, "Stop"],
                                       [locked, finding(2)], [finding(2)]),
                         ["What to do: Repair these findings (#2). #1 on an acceptance test file is below the blocking "
                          "level: it stays open as a note, and Write the test again stays offered."])
        self.assertEqual(review.advice(state, [review.WRITE, review.GO_ON, "Stop"], [locked], []),
                         ["What to do: Go on: the report lists #1. Write the test again only when you want the test "
                          "changed."])


class CheckTries(unittest.TestCase):
    def test_the_repairs_of_a_check_row_count_for_its_new_finding(self):
        """A real run (2026-12-16): a Check row passed, then failed again as a new finding, and Repair was offered
        after two repairs of that row."""
        old = dict(finding(3, source="check"), status="repaired", check="coverage")
        new = dict(finding(7, source="check"), check="coverage")
        other = dict(finding(8, source="check"), check="lint")
        state = {"findings": [old, new, other], "review_repairs": [{"n": 1, "for": [3]}, {"n": 2, "for": [3]}]}
        self.assertEqual(review.tries(state, new), 2)
        self.assertEqual(review.repairable(state, [new]), [])
        self.assertEqual(review.tries(state, other), 0)


class RepairMessage(unittest.TestCase):
    def test_no_word_of_temper_in_the_history(self):
        """A real run (2026-12-08): `repair 2: Unrequested global logger switch-off` named the finding and Temper."""
        f = dict(finding(5, "low"), file="application.yaml", line=191, title="Unrequested global logger switch-off")
        text = review.repair_message("ABC-1", 2, [f])
        self.assertEqual(text.splitlines()[0], "fix(ABC-1): repair of: Unrequested global logger switch-off")
        self.assertNotIn("repair 2", text)

    def test_the_claim_of_the_owners_run(self):
        f = dict(finding(1), file="cart/cart.py", line=45, claim='A live-looking payment key PAYMENT_API_KEY = '
                 '"sk_live_sample_0000000000000000" is hard-coded in source.')
        text = review.repair_message("limit-the-quantity-of-one", 1, [f, finding(4, "medium", source="build")])
        title, body = text.split("\n\n")
        self.assertEqual(title, "fix(limit-the-quantity-of-one): repair of 2 review findings")
        self.assertLessEqual(len(title), 73)
        self.assertEqual(body.splitlines(), [
            "The findings of the review that this commit repairs:",
            "- #1 [high] cart/cart.py:45: A live-looking payment key PAYMENT_API_KEY",
            "  =\u2026",
            "- #4 [build check] src/a.py:4: claim 4"])

    def test_a_short_claim_is_not_cut(self):
        self.assertTrue(review.repair_message("s", 2, [finding(1)]).startswith("fix(s): repair of: "
                                                                              "claim 1\n\n"))



class ScopeAndTitle(unittest.TestCase):
    """The scope of a review and the title of a finding."""

    def test_the_first_review_has_a_list_scope(self):
        self.assertEqual(review.form_problems(GOOD, False, [], True), ["review.json has no list scope"])
        good = dict(GOOD, scope=[{"item": "remove the old classes", "done": True, "reason": "deleted"}])
        self.assertEqual(review.form_problems(good, False, [], True), [])
        bad = dict(GOOD, scope=[{"item": "x", "done": "no"}])
        self.assertEqual(review.form_problems(bad, False, [], True),
                         ["entry 1 of scope in review.json needs item, done (true or false) and reason"])
        self.assertEqual(review.form_problems(dict(GOOD, scope=[]), False, [], True),
                         ["scope in review.json is empty: write one entry for each item of In scope"])

    def test_an_item_that_is_not_done_is_a_high_finding(self):
        state = {"findings": []}
        review.merge(state, dict(GOOD, scope=[{"item": "remove the old classes", "done": False,
                                               "reason": "FeeComponents is still there"}]), False)
        self.assertEqual([(f["level"], f["claim"]) for f in state["findings"]][0],
                         ("high", "In scope, not done: remove the old classes: FeeComponents is still there"))

    def test_a_title_is_kept_and_cut(self):
        state = {"findings": []}
        long = "The demo page names a view that the reader does not ask for any more"
        review.merge(state, dict(GOOD, findings=[{"level": "low", "file": "a", "line": 1, "title": long,
                                                  "claim": "x"}]), False)
        self.assertEqual(state["findings"][0]["title"], "The demo page names a view that the reader does\u2026")

    def test_the_repair_title_uses_the_title(self):
        one = dict(finding(2, level="low"), title="Demo names the views that are asked for")
        message = review.repair_message("ABC-377", 1, [one, finding(3, level="low"), finding(4, level="low")])
        self.assertEqual(message.splitlines()[0], "fix(ABC-377): repair of 3 review findings")
        self.assertIn("- #2 [low] src/a.py:2: Demo names the views that are asked for", message)
        long_scope = review.repair_message("make-the-cart-better-for", 1, [dict(one, title="Deeply nested file raises "
                                                                                       "RecursionError")])
        self.assertLessEqual(len(long_scope.splitlines()[0]), 73)
        self.assertEqual(long_scope.splitlines()[2], "The findings of the review that this commit repairs:")
        self.assertEqual(review.repair_message("S", 1, [finding(2)]).splitlines()[0],
                         "fix(S): repair of: claim 2")

    def test_a_test_that_proves_nothing_is_on_its_acceptance_test(self):
        """A real run (2026-12-07): so the question offers Write the test again, not Repair."""
        state = {"findings": [], "acceptance": [{"path": "t/test_ac.py", "criteria": ["AC-01"]}]}
        data = dict(GOOD, findings=[], criteria=[{"id": "AC-01", "implemented": True, "test_proves_it": False,
                                                  "reason": "it never opens the file"}])
        review.merge(state, data, False)
        self.assertEqual(state["findings"][0]["file"], "t/test_ac.py")
        self.assertTrue(review._locked(state, state["findings"][0]))

    def test_a_finding_on_an_acceptance_test_is_not_out_of_scope(self):
        f = dict(finding(1, level="medium"), file="t/AcceptanceTest.java")
        state = {"findings": [f], "acceptance": [{"path": "t/AcceptanceTest.java"}], "review_repairs": []}
        review.merge(state, {"answers": [{"number": 1, "still_open": True, "reason": "r", "out_of_scope": True}],
                             "findings": []}, True)
        self.assertNotIn("out_of_scope", f)
        self.assertEqual(review.scope_lines(state), [])


class LostTest(unittest.TestCase):
    def test_a_lost_test_gets_no_repair_by_rule(self):
        """A real run (2026-12-16): the repair by rule of "a test of the project is gone" renamed new tests back to
        the old names. Only the person knows if a test was replaced on purpose, so the question comes at once."""
        import shutil
        root = git_project()
        self.addCleanup(shutil.rmtree, root, True)
        finding = {"number": 1, "level": "high", "file": None, "line": None, "claim": "a test of the project is gone",
                   "status": "open", "reason": None, "source": "check", "check": "tests", "row": "tests"}
        state = {"slug": "run", "stage": "check", "step": "findings", "findings": [finding], "review_repairs": []}
        self.assertFalse(review.first_repair(root, state, lambda root, state: "the summary"))
        self.assertEqual(state["review_repairs"], [])
        state["findings"][0].update(check="lint", claim="the command lint failed", row="lint")
        self.assertTrue(review.first_repair(root, state, lambda root, state: "the summary"))

    def test_in_review_a_check_finding_is_not_below_the_blocking_level(self):
        """A real run (2026-12-16): in Review, the question listed a high finding of Check under "below the blocking
        level ... They do not block"; it blocks at Check."""
        import shutil
        root = git_project()
        self.addCleanup(shutil.rmtree, root, True)
        check = {"number": 13, "level": "high", "file": None, "line": None, "claim": "a test of the project is gone",
                 "status": "open", "reason": None, "source": "check", "check": "tests", "row": "tests"}
        low = {"number": 17, "level": "low", "file": "a.py", "line": 1, "claim": "a name", "status": "open",
               "reason": None, "source": "review", "title": "a name"}
        state = {"slug": "run", "stage": "review", "step": "findings", "findings": [check, low], "review_repairs": []}
        text = review._findings_ask(root, state)["question"]
        below, _, later = text.partition("Check found 1 failed row. Check runs again after Review, and it blocks")
        self.assertIn("Review found 1 finding below the blocking level", below)
        self.assertIn("#17", below)
        self.assertNotIn("#13", below)
        self.assertIn("#13", later)

    def test_a_failed_row_of_check_is_a_row_not_a_command(self):
        import shutil
        root = git_project()
        self.addCleanup(shutil.rmtree, root, True)
        rows = [{"number": n, "level": "high", "file": None, "line": None, "claim": "c", "status": "open",
                 "reason": None, "source": "check", "check": name, "row": name} for n, name in ((1, "tests"), (2, "lint"))]
        state = {"slug": "run", "stage": "check", "step": "findings", "findings": rows, "review_repairs": []}
        self.assertIn("Check found 1 command and 1 row that failed:", review._findings_ask(root, state)["question"])


class VerifyResults(unittest.TestCase):
    """What the CLI does with each result of the verify agent."""

    def setUp(self):
        import subprocess
        from clihelp import Project
        self.p = Project()
        self.addCleanup(self.p.remove)
        self.p.write("cart.py", "LIMIT = None\n")
        subprocess.run(["git", "-C", self.p.path, "add", "-A"], check=True)
        subprocess.run(["git", "-C", self.p.path, "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit",
                        "-q", "-m", "start"], check=True)
        self.root = self.p.path
        found = [{"number": n, "level": "high", "file": "cart.py", "line": 1, "claim": "no limit %d" % n,
                  "status": "open", "source": "review", "defect": True} for n in (1, 2)]
        self.state = {"slug": "run", "stage": "review", "step": "review-checks", "base": "HEAD", "acceptance": [],
                      "test_command": "make test", "start_dirty": {}, "findings": found, "review_repairs": []}
        store.save_state(self.root, self.state)
        verify.start(self.state, found)

    def test_a_proven_finding_keeps_its_test_and_a_finding_that_is_not_confirmed_waits_for_the_person(self):
        report = '<testsuite><testcase classname="a" name="b"><failure message="11 taken"/></testcase></testsuite>'
        self.p.write("tests/test_proof.py", "a test\n")
        verify.cmd_run(self.root, self.state, 1, "tests/test_proof.py",
                       "echo '%s' > .temper/r.xml; exit 1 # --outputFile=.temper/r.xml" % report)
        store.write_file(verify.path(self.root, self.state), json.dumps({"findings": [
            {"finding": 1, "result": "proven", "test": "tests/test_proof.py", "why_no_test": None,
             "evidence": "the cart takes 11", "expect": "11 taken"},
            {"finding": 2, "result": "not-confirmed", "test": None, "why_no_test": "the code checks it",
             "evidence": "cart.py:1 has a limit", "expect": None}]}))
        self.assertEqual(verify.done(self.root, self.state), [])
        one, two = self.state["findings"]
        self.assertEqual((one["verify"], one["proof"]["path"], two["verify"]), ("proven", "tests/test_proof.py",
                                                                              "not-confirmed"))
        self.assertTrue(os.path.isfile(os.path.join(self.root, "tests", "test_proof.py")))
        self.assertIn("#1 [high, proven]", review.finding_line(one))
        self.assertIn("#2 [high, not confirmed]  cart.py:1   no limit 2 (not confirmed: cart.py:1 has a limit)",
                      review.finding_line(two))
        self.assertTrue(review.first_repair(self.root, self.state, lambda root, state: "the summary"))
        self.assertEqual(self.state["review_repairs"][-1]["for"], [1])  # the person decides about #2
        self.assertEqual(verify.facts(self.state), "proven:1,confirmed:0,not:1")

    def prove(self, report, expect, rel="tests/test_proof.py"):
        """One verify run of #1 whose command writes the report, then verify.json with result proven."""
        self.p.write(rel, "a test\n")
        verify.cmd_run(self.root, self.state, 1, rel, "echo '%s' > .temper/r.%s; exit 1 # --outputFile=.temper/r.%s"
                       % (report, "json" if report.startswith("{") else "xml", "json" if report.startswith("{")
                          else "xml"))
        store.write_file(verify.path(self.root, self.state), json.dumps({"findings": [
            {"finding": n, "result": "proven" if n == 1 else "confirmed", "test": rel if n == 1 else None,
             "why_no_test": None if n == 1 else "by reading", "evidence": "the cart takes 11",
             "expect": expect if n == 1 else None} for n in (1, 2)]}))
        self.assertEqual(verify.done(self.root, self.state), [])
        return self.state["findings"][0], os.path.isfile(os.path.join(self.root, rel))

    def test_verify_json_gives_the_expected_message_of_a_proven_finding_only(self):
        entry = {"finding": 1, "result": "proven", "test": "t.py", "why_no_test": None, "evidence": "e"}
        self.assertIn("expect", " ".join(verify.form({"findings": [dict(entry, expect=None)]}, [1])))
        self.assertIn("expect", " ".join(verify.form({"findings": [dict(entry, result="confirmed", expect="x")]}, [1])))
        self.assertEqual(verify.form({"findings": [dict(entry, expect="expected 10 but was 11")]}, [1]), [])

    def test_an_error_in_the_report_is_no_proof(self):
        f, kept = self.prove('<testsuite><testcase classname="a" name="b"><error message="expected 10 but was 11"/>'
                             '</testcase></testsuite>', "expected 10 but was 11")
        self.assertEqual((f["verify"], kept), ("not-confirmed", False))

    def test_a_failure_without_the_expected_message_is_no_proof(self):
        f, kept = self.prove('<testsuite><testcase classname="a" name="b"><failure message="expected 10 but was 0"/>'
                             '</testcase></testsuite>', "expected 10 but was 11")
        self.assertEqual((f["verify"], kept), ("not-confirmed", False))

    def test_a_report_with_no_kind_of_failure_gives_no_proof(self):
        jest = json.dumps({"testResults": [{"name": "x", "assertionResults": [
            {"fullName": "cart limit", "status": "failed", "failureMessages": ["expected 10 but was 11"]}]}]})
        f, kept = self.prove(jest, "expected 10 but was 11")
        self.assertEqual((f["verify"], kept), ("not-confirmed", False))

    def test_a_proven_finding_shows_the_message_of_the_report(self):
        from temper_lib import finish
        f, kept = self.prove('<testsuite><testcase classname="a" name="b"><failure message="expected: &lt;10&gt; but '
                             'was: &lt;11&gt;"/></testcase></testsuite>', "but was: <11>")
        self.assertEqual((f["verify"], kept), ("proven", True))
        self.assertIn("(the report: expected: <10> but was: <11>)", review.finding_line(f))
        self.assertIn("the report: expected: <10> but was: <11>", finish._findings(self.root, self.state)[0])

    def test_an_accepted_proven_finding_loses_its_test_and_the_report_names_it(self):
        self.p.write("tests/test_proof.py", "a test\n")
        f = self.state["findings"][0]
        f.update(verify="proven", proof={"path": "tests/test_proof.py", "command": "x", "digest": "d"})
        verify.accept(self.root, f)
        self.assertFalse(os.path.exists(os.path.join(self.root, "tests", "test_proof.py")))
        self.state["verify_failed"] = 1
        self.assertEqual(verify.report_lines(self.state), [
            "- #1: its proof test tests/test_proof.py was removed when you accepted the finding: no limit 1",
            "- Verify did not run for 1 Review: the verify agent failed two times."])


if __name__ == "__main__":
    unittest.main()


class WrongCalls(unittest.TestCase):
    """0.2.0 FG: two `task wrong` calls in one repair keep the path and the reason of each one."""

    def state(self, calls=None):
        s = {"findings": [{"number": 1, "file": "src/a.py"}, {"number": 2, "file": "src/b.py"}],
             "wrong_reason": "b is wrong", "wrong_findings": [1, 2]}
        if calls is not None:
            s["wrong_calls"] = calls
        return s

    def test_each_finding_gets_its_own_test_and_reason(self):
        state = self.state([{"path": "tests/acceptance/a_test.py", "for": [1], "reason": "a is wrong"},
                            {"path": "tests/acceptance/b_test.py", "for": [2], "reason": "b is wrong"}])
        last = {"for": [1, 2]}
        review._tie_wrong(state, last, ["tests/acceptance/a_test.py", "tests/acceptance/b_test.py"])
        self.assertEqual([(f["test_file"], f["wrong_reason"]) for f in state["findings"]],
                         [("tests/acceptance/a_test.py", "a is wrong"), ("tests/acceptance/b_test.py", "b is wrong")])
        self.assertNotIn("wrong_calls", state)

    def test_a_state_of_an_earlier_version_keeps_one_path(self):
        state = self.state()
        review._tie_wrong(state, {"for": [1, 2]}, ["tests/acceptance/a_test.py"])
        self.assertEqual(set(f["test_file"] for f in state["findings"]), {"tests/acceptance/a_test.py"})

    def test_a_call_with_numbers_wins_over_a_call_with_none(self):
        """task wrong A #1, then task wrong B with no number (each finding): #1 keeps A, #2 gets B."""
        state = self.state([{"path": "tests/acceptance/a_test.py", "for": [1], "reason": "a is wrong"},
                            {"path": "tests/acceptance/b_test.py", "for": None, "reason": "b is wrong"}])
        state["wrong_findings"] = [1]
        last = {"for": [1, 2]}
        review._tie_wrong(state, last, ["tests/acceptance/a_test.py", "tests/acceptance/b_test.py"])
        self.assertEqual([(f["test_file"], f["wrong_reason"]) for f in state["findings"]],
                         [("tests/acceptance/a_test.py", "a is wrong"), ("tests/acceptance/b_test.py", "b is wrong")])
        self.assertEqual(last["wrong_for"], [1, 2])


class ChangedBefore(unittest.TestCase):
    """0.2.0 B706: a later review names the earlier repairs that changed the file of a kept finding, but only the
    repairs after the review that found it (a real run, 2026-12-22: #15 was about the change of repair 3, and the
    line named repair 3)."""

    def test_only_the_repairs_after_the_finding_count(self):
        repairs = [{"n": 1, "commit": "a", "from": "0"}, {"n": 2, "commit": "b", "from": "a"},
                   {"n": 3, "commit": "c", "from": "b"}, {"n": 4, "commit": "d", "from": "c"}]
        state = {"review_repairs": repairs, "findings": []}
        f = {"number": 15, "file": "F.java", "status": "open"}
        with mock.patch.object(review, "_changed", return_value=["F.java"]):
            self.assertEqual(review.changed_before("/r", state, f, repairs[-1]), [1, 2, 3])  # no field: each
            self.assertEqual(review.changed_before("/r", state, dict(f, after_repairs=3), repairs[-1]), [])
            self.assertEqual(review.changed_before("/r", state, dict(f, after_repairs=1), repairs[-1]), [2, 3])
            self.assertEqual(review.changed_before("/r", state, dict(f, status="repaired"), repairs[-1]), [])

    def test_a_new_finding_records_the_repairs_before_it(self):
        state = {"review_repairs": [{"n": 1}, {"n": 2}, {"n": 3}], "findings": []}
        review._add(state, "low", "F.java", 9, "a claim")
        self.assertEqual(state["findings"][0]["after_repairs"], 3)
