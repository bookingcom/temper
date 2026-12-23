"""The question plan-decide offers the choices that the review of the plan wrote for a finding of the person.

A real run (2026-12-22): the finding named two choices, (a) and (b), in its claim. The question offered only the
general options, so the person had to map each choice to an option alone."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import shutil
import sys
import tempfile
import unittest

from clihelp import ROOT

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))
from temper_lib import planreview  # noqa: E402
import forward  # noqa: E402

KEEP = {"label": "Keep AC-01 and ask Core", "does": "plan",
        "text": "Keep AC-01. Record the confirmation from Core as an open question in ADR-0023."}
MOVE = {"label": "Send it as amount_original", "does": "intent",
        "text": "Send the payout as amount_original and a reporting currency value in amount."}


def finding(choices):
    return {"level": "high", "section": "G3 / T4", "title": "usage.amount currency", "claim": "the currency",
            "decide": "person", "choices": choices}


class Choices(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)

    def state(self, choices):
        state = {"slug": "run", "plan_round": 1}
        planreview.done(self.root, state, {"findings": [finding(choices)]})
        return state

    def test_the_form_takes_at_most_two_choices_with_a_label_a_kind_and_a_text(self):
        self.assertEqual(planreview.form_problems({"findings": [finding([KEEP, MOVE])]}), [])
        self.assertTrue(planreview.form_problems({"findings": [finding([KEEP, MOVE, KEEP])]}))
        self.assertTrue(planreview.form_problems({"findings": [finding([dict(KEEP, does="code")])]}))
        self.assertTrue(planreview.form_problems({"findings": [finding([dict(KEEP, label="")])]}))
        self.assertTrue(planreview.form_problems({"findings": [finding([dict(KEEP, label="x" * 41)])]}))
        plan_finding = dict(finding([KEEP]), decide="plan")
        self.assertTrue(planreview.form_problems({"findings": [plan_finding]}))

    def test_the_question_offers_each_choice_and_says_what_to_do(self):
        state = self.state([KEEP, MOVE])
        ask = planreview.decide_ask(self.root, state)
        labels = [o["label"] for o in ask["options"]]
        self.assertEqual(labels, ["A: " + KEEP["label"], "B: " + MOVE["label"], planreview.TO_APPROVAL, "Stop"])
        self.assertIn(KEEP["text"], ask["options"][0]["description"])
        self.assertIn("What to do:", ask["question"])
        self.assertEqual(forward.problems(ask), [])

    def test_one_choice_keeps_the_change_of_the_intent(self):
        ask = planreview.decide_ask(self.root, self.state([KEEP]))
        self.assertEqual([o["label"] for o in ask["options"]],
                         ["A: " + KEEP["label"], planreview.INTENT, planreview.TO_APPROVAL, "Stop"])

    def test_no_choices_keep_the_options_of_before(self):
        ask = planreview.decide_ask(self.root, self.state([]))
        self.assertEqual([o["label"] for o in ask["options"]],
                         [planreview.INTENT, planreview.CHOOSE, planreview.TO_APPROVAL, "Stop"])
        self.assertIn("What to do:", ask["question"])

    def test_a_plan_choice_starts_the_plan_agent_with_the_choice(self):
        state = self.state([KEEP, MOVE])
        self.assertEqual(planreview.choice(state, "A: " + KEEP["label"]), KEEP)
        self.assertFalse(planreview.decided(self.root, state, "A: " + KEEP["label"]))
        self.assertEqual(state["step"], "plan-agent")
        self.assertIn(KEEP["text"], state["agent_note"])
        self.assertIn("Choices", state["agent_note"])
        self.assertEqual(state["plan_reviews"][-1]["decided"], "A: " + KEEP["label"])

    def test_an_intent_choice_is_known_by_its_kind(self):
        state = self.state([KEEP, MOVE])
        self.assertEqual(planreview.choice(state, "B: " + MOVE["label"])["does"], "intent")
        self.assertIsNone(planreview.choice(state, planreview.TO_APPROVAL))

    def test_an_intent_choice_starts_the_intent_agent_with_its_text(self):
        from temper_lib import flow
        state = dict(self.state([KEEP, MOVE]), stage="plan")
        os.makedirs(os.path.join(self.root, ".temper", "specs", "run"))
        with open(os.path.join(self.root, ".temper", "specs", "run", "intent.md"), "w") as f:
            f.write("# Intent: x\n\n- Status: approved\n")
        state["step"] = planreview.DECIDE_ID
        flow._choose(self.root, state, "B: " + MOVE["label"], False)
        self.assertEqual((state["stage"], state["step"]), ("intent", "intent-agent"))
        self.assertIn(MOVE["text"], state["agent_note"])


if __name__ == "__main__":
    unittest.main()
