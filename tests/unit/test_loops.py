"""The limits of each loop of a run. A change that raises one fails here, on purpose.

- An agent whose document fails a check starts one more time with the reasons; then the person gets agent-failed.
- A failed task or group gets one repair by rule; then the person gets build-failed.
- A repair whose tests fail gets one more start by rule; then the findings question.
- A finding that 2 repairs left open is not offered for Repair again; nor one whose repair went back and forth.
- The review of the plan gives the plan agent at most one more start for its findings; then the person decides.
- The verify agent: one start for each Review with new blocking findings, one test file and one run for each
  finding (one more with no report), no test on a protected path, and each finding as before when it fails.
- A move back to an earlier stage (Change the plan, Change at approval 3) comes only from an answer of the person.
"""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import sys
import unittest

from clihelp import ROOT

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import flow, planreview, repo, review, store, verify  # noqa: E402


class Limits(unittest.TestCase):
    def test_an_agent_starts_at_most_two_times_before_a_question(self):
        state = {"stage": "plan", "step": "plan-checks"}
        flow._failed(state, ["a source is not confirmed"])
        self.assertEqual(state["step"], "plan-agent")
        flow._failed(state, ["a source is not confirmed"])
        self.assertEqual(state["step"], "agent-failed")
        self.assertEqual(state["loops"], {"plan": 2})

    def test_a_finding_gets_at_most_two_repairs(self):
        self.assertEqual(review.TRIES, 2)
        state = {"findings": [], "review_repairs": [{"n": 1, "for": [1]}, {"n": 2, "for": [1]}]}
        f = {"number": 1, "status": "open", "source": "review", "file": "a.py", "level": "high"}
        state["findings"].append(f)
        self.assertEqual(review.repairable(state, [f]), [])
        self.assertEqual(review.repairable(dict(state, review_repairs=[{"n": 1, "for": [1]}]), [dict(f, stuck=True)]),
                         [])

    def test_the_review_of_the_plan_starts_the_plan_agent_at_most_one_time(self):
        import shutil
        import tempfile
        self.assertEqual(planreview.ROUNDS, 2)
        root = tempfile.mkdtemp()
        try:
            high = {"findings": [{"level": "high", "section": "G1", "title": "no metric", "claim": "add the metric"}]}
            state = {"slug": "run", "plan_round": 1}
            self.assertFalse(planreview.done(root, state, high))
            self.assertEqual(state["step"], "plan-agent")
            self.assertIn("add the metric", state["agent_note"])
            state["plan_round"] = 2
            self.assertFalse(planreview.done(root, state, high))  # FD: an open blocking finding asks the person
            self.assertEqual(state["step"], planreview.DECIDE_ID)
            self.assertEqual([r["round"] for r in state["plan_reviews"]], [1, 2])
            again = "This is the review after the plan agent changed the plan"
            self.assertIn(again, planreview.prompt(root, state, [], []))
            state["plan_round"] = 1  # a new plan (approval 2 Change, a replan): its first review has no old findings
            self.assertNotIn(again, planreview.prompt(root, state, [], []))
        finally:
            shutil.rmtree(root)

    def test_plan_review_auto_runs_for_one_large_task(self):
        import shutil
        import tempfile
        root = tempfile.mkdtemp()
        try:
            one = {"groups": [{"tasks": [{"files": ["f%d" % i for i in range(12)]}]}]}
            self.assertIn("a small plan", planreview.skip_reason(root, {}, one, []))
            one["groups"][0]["tasks"][0]["files"].append("f12")  # 13 files: a large task
            self.assertIsNone(planreview.skip_reason(root, {}, one, []))
        finally:
            shutil.rmtree(root)

    def test_the_report_and_the_facts_tell_how_the_review_of_the_plan_ran(self):
        from temper_lib import finish
        self.assertEqual(planreview.start({}), "none")
        small = {"plan_review_skipped": "not run: a small plan (1 task, 1 group; plan.review auto)"}
        self.assertEqual(planreview.start(small), "small")
        self.assertEqual(finish._plan_reviews(small),
                         ["- The review of the plan did not run: a small plan (1 task, 1 group; plan.review auto)."])
        self.assertEqual(planreview.start({"plan_review_skipped": "not run: plan.review is never"}), "never")
        import shutil
        import tempfile
        root = tempfile.mkdtemp()
        try:
            state = {"slug": "run", "plan_round": 1, "plan_review_asked": True}  # More > Review the plan
            high = {"findings": [{"level": "high", "section": "T6", "title": "too large", "claim": "split T6"}]}
            planreview.done(root, state, high)
            state["plan_round"] = 2
            planreview.done(root, state, {"findings": []})
            self.assertEqual(planreview.start(state), "asked")
            lines = finish._plan_reviews(state)
            self.assertEqual(lines[0], "- Review 1 of the plan (you asked for it at the approval of the plan): "
                                       "1 finding")
            self.assertIn("- Review 2 of the plan: 0 findings", lines)
            self.assertIn("Plan: 1 start again after the review of the plan", finish.loop_lines(state))
            state["plan_review_asked"] = False
            del state["plan_reviews"][0]["asked"]
            self.assertEqual(planreview.start(state), "auto")
        finally:
            shutil.rmtree(root)

    def test_only_an_answer_moves_a_run_back_to_an_earlier_stage(self):
        """Each assignment of an earlier stage in the code is in a function that handles an answer."""
        import ast
        # _intent_again: the typed answer of plan-decide (Change the intent)
        allowed = {"replan", "change", "_choose", "_answer_interrupt", "begin", "choose", "make_plan", "_intent_again"}
        for name in ("build.py", "review.py", "finish.py", "check.py", "flow.py", "lite.py", "fix.py"):
            path = os.path.join(ROOT, "plugin", "scripts", "temper_lib", name)
            with open(path, encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
                for node in ast.walk(fn):
                    if isinstance(node, ast.Dict) and any(isinstance(k, ast.Constant) and k.value == "stage"
                                                          for k in node.keys):
                        value = node.values[[getattr(k, "value", None) for k in node.keys].index("stage")]
                        if isinstance(value, ast.Constant) and value.value in ("intent", "plan"):
                            self.assertIn(fn.name, allowed, "%s: %s moves the run back to %s" % (
                                name, fn.name, value.value))



class PlanReviewDecide(unittest.TestCase):
    """A real run, 2026-12-14: a high finding said "this needs a decision from the person", and the plan agent
    got it with five notes, for 14 minutes, and chose a design alone."""
    def setUp(self):
        import tempfile
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.root)

    HIGH = {"level": "high", "section": "G1", "title": "needs a person", "claim": "AC-08 or ADR 0009"}
    LOW = {"level": "low", "section": "G2", "title": "a note", "claim": "log the refusal"}

    def test_a_finding_that_needs_the_person_asks_the_person_and_starts_no_agent(self):
        state = {"slug": "run", "plan_round": 1}
        self.assertFalse(planreview.done(self.root, state, {"findings": [dict(self.HIGH, decide="person"), self.LOW]}))
        self.assertEqual(state["step"], planreview.DECIDE_ID)
        self.assertIsNone(state.get("agent_note"))
        ask = planreview.decide_ask(self.root, state)
        self.assertIn("AC-08 or ADR 0009", ask["question"])
        self.assertEqual([o["label"] for o in ask["options"]],
                         [planreview.INTENT, planreview.CHOOSE, planreview.TO_APPROVAL, "Stop"])
        self.assertIn("(needs your decision)", state["plan_box"])
        state["plan_round"] = 2  # the plan agent had its one more start: no Let the plan agent choose
        self.assertNotIn(planreview.CHOOSE, [o["label"] for o in planreview.decide_ask(self.root, state)["options"]])

    def test_only_the_blocking_findings_go_to_the_plan_agent_and_the_box_shows_all(self):
        state = {"slug": "run", "plan_round": 1}
        self.assertFalse(planreview.done(self.root, state, {"findings": [self.HIGH, self.LOW]}))
        self.assertEqual(state["step"], "plan-agent")
        self.assertIn("AC-08 or ADR 0009", state["agent_note"])
        self.assertNotIn("log the refusal", state["agent_note"])
        self.assertEqual(state["plan_repair"], 1)
        box = state["plan_box"].splitlines()
        self.assertEqual(box[0], "━━ Temper · Plan · review of the plan · 2 findings ━━")
        self.assertEqual(box[1:3], [" Blocks    [high] G1: needs a person", " Notes     [low] G2: a note"])
        self.assertTrue(box[3].startswith(" Next      The plan agent changes the plan for 1 blocking finding"))

    def test_let_the_plan_agent_choose_starts_it_with_the_rule_of_choices(self):
        state = {"slug": "run", "plan_round": 1}
        planreview.done(self.root, state, {"findings": [dict(self.HIGH, decide="person")]})
        self.assertFalse(planreview.decided(self.root, state, planreview.CHOOSE))
        self.assertEqual(state["step"], "plan-agent")
        self.assertIn("section Choices", state["agent_note"])
        self.assertEqual(state["plan_reviews"][-1]["decided"], planreview.CHOOSE)
        self.assertTrue(planreview.decided(self.root, state, planreview.TO_APPROVAL))

    def test_an_open_blocking_finding_of_the_last_review_asks_the_person_and_reaches_the_code_review(self):
        """FD (a real run): the second review found a new high finding, and the plan went to approval with it as a
        note only. Now the question plan-decide names it, with no agent start, and the code review checks it."""
        from temper_lib import review
        state = {"slug": "run", "plan_round": 2, "plan_reviews": [{"n": 1, "round": 1, "findings": [self.LOW]}]}
        mvn = {"level": "high", "section": "T8", "title": "gate step calls bare mvn", "claim": "use ./mvnw"}
        self.assertFalse(planreview.done(self.root, state, {"findings": [mvn, self.LOW]}))
        self.assertEqual(state["step"], planreview.DECIDE_ID)
        self.assertIsNone(state.get("agent_note"))
        ask = planreview.decide_ask(self.root, state)
        self.assertIn("[high] T8: gate step calls bare mvn", ask["question"])
        self.assertIn("use ./mvnw", ask["question"])
        self.assertNotIn("log the refusal", ask["question"])
        self.assertEqual([o["label"] for o in ask["options"]], [planreview.INTENT, planreview.TO_APPROVAL, "Stop"])
        self.assertIn("still open", state["plan_box"])
        self.assertTrue(planreview.decided(self.root, state, planreview.TO_APPROVAL))
        text = review.review_prompt(self.root, dict(state, route="full", review_files=[], findings=[], base="abc"), [], [])
        self.assertIn("The open findings of the review of the plan. Check each one in the code:", text)
        self.assertIn("- [high] T8: gate step calls bare mvn: use ./mvnw", text)
        self.assertIn("- [low] G2: a note: log the refusal", text)
        self.assertNotIn("open findings of the review of the plan", review.review_prompt(
            self.root, {"slug": "run", "route": "full", "review_files": [], "findings": [], "base": "abc"}, [], []))

    def test_the_box_names_the_round_of_its_review(self):
        """A review of a new plan (after Change the intent) is a first review, also when an older review is in the
        state: the box and the start line agree."""
        state = {"slug": "run", "plan_round": 1, "plan_reviews": [{"n": 1, "round": 1, "findings": [self.LOW]}]}
        planreview.done(self.root, state, {"findings": [self.HIGH]})
        self.assertEqual(state["plan_box"].splitlines()[0], "━━ Temper · Plan · review of the plan · 1 finding ━━")
        state = {"slug": "run", "plan_round": 2, "plan_reviews": [{"n": 1, "round": 1, "findings": [self.HIGH]}]}
        planreview.done(self.root, state, {"findings": [dict(self.HIGH, decide="person")]})
        self.assertEqual(state["plan_box"].splitlines()[0],
                         "━━ Temper · Plan · second review of the plan · 1 finding ━━")

    def test_the_prompt_names_the_tasks_that_can_merge(self):
        spec = store.spec_dir(self.root, "run")
        os.makedirs(spec)
        with open(os.path.join(spec, "plan.md"), "w") as f:
            f.write("## Groups\n\n### G1: one\n- Files: `a.py`, `b.py`\n- Check: `true`\n\n#### T1: big\n"
                    "- Files: `a.py`, `b.py`\n- Test: `true`\n- Does: x.\n\n#### T2: small\n- Files: `a.py`\n"
                    "- Test: `true`\n- Does: y.\n")
        text = planreview.prompt(self.root, {"slug": "run"}, [], [])
        self.assertIn("Each of these tasks changes only files that another task of its group changes too: T2 (into "
                      "T1).", text)
        os.remove(os.path.join(spec, "plan.md"))
        self.assertNotIn("Each of these tasks", planreview.prompt(self.root, {"slug": "run"}, [], []))

    def test_decide_has_two_values(self):
        self.assertEqual(planreview.form_problems({"findings": [dict(self.HIGH, decide="maybe")]}),
                         ["finding 1 of plan-review.json has a decide that is not plan or person"])
        self.assertEqual(planreview.form_problems({"findings": [self.HIGH]}), [])  # no decide is plan
        self.assertIn('"decide": "plan|person"', planreview.prompt(self.root, {"slug": "run"}, [], []))


class PlanReviewLine(unittest.TestCase):
    def test_a_long_title_is_cut_at_a_word_and_marked(self):
        f = {"level": "medium", "section": "T4", "title": "AC-06 is marked complete while the wire is unchanged"}
        self.assertEqual(planreview.line(f), "[medium] T4: AC-06 is marked complete while the wire is\u2026")
        self.assertEqual(planreview.line(dict(f, title="short")), "[medium] T4: short")

class Verify(unittest.TestCase):
    """The verify agent tries to prove each new blocking finding of a Review with a test that fails, before the
    first repair by rule. Its limits."""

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
        self.state = {"slug": "run", "stage": "review", "step": "review-checks", "base": "HEAD", "acceptance": [],
                      "test_command": "make test", "start_dirty": {}, "findings": [self.finding(1)]}
        store.save_state(self.root, self.state)

    def finding(self, number, **more):
        return dict({"number": number, "level": "high", "file": "cart.py", "line": 1, "claim": "no limit",
                     "status": "open", "source": "review", "defect": True}, **more)

    def run_test(self, number, rel, command):
        self.p.write(rel, "a test\n")
        return verify.cmd_run(self.root, self.state, number, rel, command)

    def done(self, entries):
        if entries is not None:
            store.write_file(verify.path(self.root, self.state), json.dumps({"findings": entries}))
        return verify.done(self.root, self.state)

    def test_one_start_for_each_review_with_new_blocking_findings_never_for_check(self):
        self.state["findings"] += [self.finding(2, verify="proven"), self.finding(3, level="low"),
                                   self.finding(4, source="check"), self.finding(5, defect=False)]
        found = verify.new(self.state, ("critical", "high"))
        self.assertEqual([f["number"] for f in found], [1])
        verify.start(self.state, found)
        for _ in range(2):  # the start and its show again: one start
            self.assertEqual(verify.agent_action(self.root, self.state, [], [])["agent"]["name"], "verify")
        self.assertEqual(self.state["loops"], {"verify": 1})
        self.assertNotIn("verify", open(os.path.join(ROOT, "plugin", "scripts", "temper_lib", "planreview.py")).read())

    def test_the_test_folders_of_the_prompt_come_from_the_tests_that_the_run_knows(self):
        """A bug run has no acceptance test: the folders come from the test files that the reports named."""
        verify.start(self.state, self.state["findings"])
        prompt = lambda: verify.agent_action(self.root, self.state, [], [])["agent"]["prompt"]  # noqa: E731
        self.assertIn("The test folders of the project: none known yet; find them in the project.", prompt())
        store.write_file(os.path.join(self.root, ".temper", "ledger.jsonl"), json.dumps(
            {"kind": "task-red", "id": "T1", "exit": 1, "files": ["tests/unit/test_cart.py"]}) + "\n")
        self.state["acceptance"] = [{"path": "tests/acceptance/test_limit.py"}]
        self.assertIn("The test folders of the project: tests/acceptance, tests/unit.", prompt())

    def test_one_test_file_for_each_finding_and_one_run_or_two_with_no_report(self):
        verify.start(self.state, self.state["findings"])
        self.run_test(1, "tests/test_proof.py", "exit 1")  # no report: one more run
        self.run_test(1, "tests/test_proof.py", "exit 1")
        with self.assertRaises(store.Stop):
            self.run_test(1, "tests/test_proof.py", "exit 1")
        with self.assertRaises(store.Stop):
            self.run_test(1, "tests/test_other.py", "exit 1")
        self.state["verify_runs"] = {}
        report = '<testsuite><testcase classname="a" name="b"><failure message="x"/></testcase></testsuite>'
        self.run_test(1, "tests/test_proof.py", "echo '%s' > .temper/r.xml; exit 1 # --outputFile=.temper/r.xml" % report)
        with self.assertRaises(store.Stop):  # it wrote a report: no second run
            self.run_test(1, "tests/test_proof.py", "exit 1")

    def test_no_proof_test_on_a_protected_path(self):
        self.p.write(".claude/temper.config.yaml", 'autonomy.park-on-touch: ["cart.py"]\n')
        verify.start(self.state, self.state["findings"])
        with self.assertRaises(store.Stop) as stop:
            self.run_test(1, "tests/test_proof.py", "exit 1")
        self.assertIn("proof by reading", stop.exception.line)

    def test_an_agent_that_fails_two_times_leaves_each_finding_as_before(self):
        verify.start(self.state, self.state["findings"])
        self.run_test(1, "tests/test_proof.py", "exit 1")
        self.assertEqual(self.done(None), ["verify.json does not exist"])
        self.assertEqual(self.state["step"], "verify-agent")
        self.assertEqual(self.done(None), [])
        self.assertEqual((self.state["step"], self.state["findings"][0]["verify"]), ("verify-done", "not run"))
        self.assertFalse(os.path.exists(os.path.join(self.root, "tests", "test_proof.py")))
        self.assertEqual(self.state["verify_failed"], 1)

    def test_a_test_that_is_not_a_red_is_removed(self):
        """The check that each file of the run is in a commit still passes: a proof test is committed or removed."""
        verify.start(self.state, self.state["findings"])
        self.run_test(1, "tests/test_proof.py", "exit 0")
        self.assertEqual(self.done([{"finding": 1, "result": "proven", "test": "tests/test_proof.py",
                                     "why_no_test": None, "evidence": "the test passes", "expect": "x"}]), [])
        self.assertEqual(self.state["findings"][0]["verify"], "not-confirmed")
        self.assertEqual(repo.dirty(self.root), {})


if __name__ == "__main__":
    unittest.main()
