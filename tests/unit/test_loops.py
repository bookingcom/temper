"""The limits of each loop of a run. A change that raises one fails here, on purpose.

- An agent whose document fails a check starts one more time with the reasons; then the person gets agent-failed.
- A failed task or group gets one repair by rule; then the person gets build-failed.
- A repair whose tests fail gets one more start by rule; then the findings question.
- A finding that 2 repairs left open is not offered for Repair again; nor one whose repair went back and forth.
- The review of the plan gives the plan agent at most one more start for its findings; then the person decides.
- A move back to an earlier stage (Change the plan, Change at approval 3) comes only from an answer of the person.
"""
import os
import sys
import unittest

from clihelp import ROOT

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import flow, planreview, review  # noqa: E402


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
            self.assertTrue(planreview.done(root, state, high))  # the second review goes to the person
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
        allowed = {"replan", "change", "_choose", "_answer_interrupt", "begin", "choose", "make_plan"}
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



class PlanReviewLine(unittest.TestCase):
    def test_a_long_title_is_cut_at_a_word_and_marked(self):
        f = {"level": "medium", "section": "T4", "title": "AC-06 is marked complete while the wire is unchanged"}
        self.assertEqual(planreview.line(f), "[medium] T4: AC-06 is marked complete while the wire is\u2026")
        self.assertEqual(planreview.line(dict(f, title="short")), "[medium] T4: short")

if __name__ == "__main__":
    unittest.main()
