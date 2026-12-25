"""No dead end: each question id, in each state that can ask it, has an option that goes on with no agent start.

The table lists each question id of catalog.QUESTION_IDS and each question step of build.py, review.py,
planreview.py, lite.py, fix.py and finish.py, with a state that asks it. tests/unit/forward.py holds the rule."""
import isolate  # noqa: F401  (first: no test reads the user file)
import copy
import json
import os
import sys
import unittest

from clihelp import ROOT, Project
from forward import problems
from test_cli import INTENT, PLAN

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import build, catalog, finish, lite, pipefix, pipequality, planreview, review, terminal  # noqa: E402

FAILURE = {"unit": "T1", "reason": "the test of T1 failed (exit 1)", "repairs": 1, "red_passed": False,
           "protected": [], "stopped": None, "same": False, "leftover": []}
FINDING = {"number": 1, "level": "high", "file": "hello.py", "line": 1, "claim": "it says hi", "title": "hi",
           "status": "open", "source": "review"}
PERSON = {"level": "high", "claim": "only you can settle it", "decide": "person", "file": None, "title": "x"}


DESIGN = {"n": 1, "for": [1], "commit": None, "files": 0, "stage": "review", "design": "changed",
          "design_reason": "a new flag"}
REVIEW = {"review_repairs": [], "review_runs": 1, "changes": [], "review_decisions": [], "by_hand": []}


def agent_failed(agent):
    return {"step": "agent-failed", "failed_agent": agent, "failed_reasons": ["a check failed"], "attempts": 2}


def build_failed(**more):
    return dict({"stage": "build", "step": "build-failed", "unit": "T1", "group": "G1",
                 "failure": dict(FAILURE)}, **more)


def file_question(qid, paths, acceptance=()):
    return {"stage": "build", "step": qid, "unit": "T1", "group": "G1",
            "acceptance": [{"path": p, "criteria": ["AC-01"]} for p in acceptance],
            "file_question": {"id": qid, "paths": paths}}


# (name, the question id, the change of the state at approval 2)
CASES = [
    ("approval-2", "approval-2", {}),
    ("approval-2-more", "approval-2", {"step": "approval-2-more"}),
    ("approval-2-more with the review offered", "approval-2",
     {"step": "approval-2-more", "plan_review_skipped": "not run"}),
    ("approval-2-learn", "approval-2", {"step": "approval-2-learn"}),
    ("approval-2-change", "approval-2", {"step": "approval-2-change"}),
    ("approval-1", "approval-1", {"stage": "intent", "step": "approval-1"}),
    ("approval-1-more", "approval-1", {"stage": "intent", "step": "approval-1-more"}),
    ("approval-1-learn", "approval-1", {"stage": "intent", "step": "approval-1-learn"}),
    ("approval-1-change", "approval-1", {"stage": "intent", "step": "approval-1-change"}),
    ("see", "see", {"step": "see", "picture": {"back": "approval-2", "kind": "picture", "attempts": 0}}),
    ("see-where", "see", {"step": "see-where", "picture": {"back": "approval-2", "kind": "picture", "attempts": 0}}),
    ("commands", "commands", {"step": "commands-question", "test_command": "python3 -m unittest"}),
    ("guidelines", "guidelines", {"step": "guidelines-question"}),
    ("baseline", "baseline", {"step": "baseline-question"}),
    ("abandon", "abandon", {"interrupt": {"id": "abandon", "request": None, "route": "full"}}),
    ("handoff", "handoff", {"interrupt": {"id": "handoff", "request": None, "route": "full"}}),
    ("second-start", "second-start", {"interrupt": {"id": "second-start", "request": "x", "route": "full"}}),
] + [("agent-failed of %s" % a, "agent-failed", dict(agent_failed(a), stage=s)) for a, s in (
    ("intent", "intent"), ("plan", "plan"), ("rca", "rca"), ("acceptance", "build"), ("rewrite", "review"),
    ("review", "review"), ("plan-review", "plan"))] + [
    ("agent-failed of the request agent", "agent-failed", dict(agent_failed("request"), stage="finish")),
    ("agent-failed of a repair", "agent-failed",
     dict(agent_failed("repair"), stage="review", findings=[dict(FINDING)], review_repairs=[DESIGN])),
    ("repair-design", "repair-design", dict(REVIEW, stage="review", step="repair-design", findings=[dict(FINDING)],
                                            review_repairs=[DESIGN])),
    ("repair-design of lite, after a commit", "repair-design",
     dict(REVIEW, stage="review", step="repair-design", route="lite", findings=[dict(FINDING)],
          review_repairs=[dict(DESIGN, commit="abc1234")])),
] + [
    ("build-failed", "build-failed", build_failed()),
    ("build-failed, test passed before the code", "build-failed",
     build_failed(failure=dict(FAILURE, red_passed=True))),
    ("build-failed of a changed acceptance test", "build-failed",
     build_failed(failure=dict(FAILURE, reason="an acceptance test changed: test_hello.py"))),
    ("build-failed of lite", "build-failed", build_failed(route="lite")),
    ("build-failed of the bug run", "build-failed", build_failed(route="bug", stage="fix")),
    ("lite-limit", "lite-limit", {"route": "lite", "stage": "build", "step": "lite-limit", "lite_over": ["x"]}),
    ("file-other-group", "file-other-group", file_question("file-other-group", [["b.py", "G2"]])),
    ("file-other-group of an acceptance test", "file-other-group",
     file_question("file-other-group", [["test_hello.py", "G2"]], ["test_hello.py"])),
    ("file-no-group", "file-no-group", file_question("file-no-group", ["c.py"])),
    ("file-no-group of a support file of an acceptance test", "file-no-group",
     dict(file_question("file-no-group", ["t/Support.java"]),
          acceptance=[{"path": "t/AcIT.java", "criteria": ["AC-01"], "support": ["t/Support.java"]}])),
    ("build-change", "build-failed", dict(build_failed(), step="build-change", change_id="build-failed")),
    ("findings", "findings", dict(REVIEW, stage="review", step="findings", findings=[dict(FINDING)])),
    ("findings below the block level", "findings",
     dict(REVIEW, stage="review", step="findings", findings=[dict(FINDING, level="low")])),
    ("findings-pick", "findings", {"stage": "review", "step": "findings-pick", "findings": [dict(FINDING)]}),
    ("findings-number", "findings", {"stage": "review", "step": "findings-number", "findings": [dict(FINDING)]}),
    ("findings-reason", "findings",
     {"stage": "review", "step": "findings-reason", "accepting": 1, "findings": [dict(FINDING)]}),
    ("plan-decide", planreview.DECIDE_ID, {"step": planreview.DECIDE_ID, "plan_round": 1,
                                          "plan_reviews": [{"findings": [PERSON]}]}),
    ("plan-decide after one more start", planreview.DECIDE_ID,
     {"step": planreview.DECIDE_ID, "plan_round": 2, "plan_reviews": [{"findings": [PERSON]}]}),
    ("plan-decide for an open blocking finding", planreview.DECIDE_ID,
     {"step": planreview.DECIDE_ID, "plan_round": 2,
      "plan_reviews": [{"findings": [dict(PERSON, decide="plan")]}]}),
    ("plan-decide-intent", planreview.DECIDE_ID, {"step": planreview.DECIDE_ID + "-intent",
                                                  "plan_reviews": [{"findings": [PERSON]}]}),
    ("approval-3", "approval-3", dict(REVIEW, stage="finish", step="approval-3", branch="main", findings=[])),
    ("approval-3-more", "approval-3", {"stage": "finish", "step": "approval-3-more", "branch": "main"}),
    ("approval-3-change", "approval-3", {"stage": "finish", "step": "approval-3-change", "branch": "main"}),
    ("push-failed", "approval-3", {"stage": "finish", "step": "push-failed", "branch": "main",
                                   "push_output": "rejected"}),
]
STEPS = set(catalog.QUESTION_IDS) | set(build.QUESTIONS) | set(review.QUESTIONS) | set(lite.QUESTIONS) | \
    set(finish.QUESTIONS) | {planreview.DECIDE_ID, planreview.DECIDE_ID + "-intent"}
# The steps that the table does not set by name: approval-3-push needs two groups with commits, and branch two
# possible branches (tests/e2e plays both, and check_ask applies the same rule); each tab of intent-question has
# ready answers.
ELSEWHERE = {"approval-3-push", "intent-question", "branch"}


class NoDeadEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = Project()
        p = cls.p
        p.run("start", "--stdin", stdin="hello")
        p.next()
        p.write(".temper/specs/hello/intent.md", INTENT)
        p.run("agent-done", "intent")
        p.next()
        p.run("answer", "approval-1", "1")
        p.next()
        p.write(".temper/specs/hello/plan.md", PLAN)
        p.run("agent-done", "plan")
        p.next()
        p.run("answer", "baseline", "1")
        assert p.next()["ask"]["id"] == "approval-2"
        with open(p.file(".temper/state.json"), encoding="utf-8") as f:
            cls.state = json.load(f)

    @classmethod
    def tearDownClass(cls):
        cls.p.remove()

    def ask(self, change):
        state = copy.deepcopy(self.state)
        state.update(change)
        state.pop("frozen", None)
        with open(self.p.file(".temper/state.json"), "w", encoding="utf-8") as f:
            json.dump(state, f)
        for _ in range(3):
            result = self.p.run("next")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            out = json.loads(result.stdout)
            if out["action"] == "ask":
                return out["ask"]
        self.fail("no question: %s" % out)

    def test_each_question_has_a_way_on(self):
        for name, qid, change in CASES:
            with self.subTest(name):
                ask = self.ask(change)
                self.assertEqual(ask["id"], qid)
                self.assertEqual(problems(ask), [])

    def test_the_table_has_each_question(self):
        named = {c.get("step") or ("interrupt" if "interrupt" in c else "approval-2") for _, _, c in CASES}
        ids = {qid for _, qid, _ in CASES}
        self.assertEqual(sorted(set(catalog.QUESTION_IDS) - ids - ELSEWHERE), [])
        self.assertEqual(sorted(STEPS - named - set(catalog.QUESTION_IDS) - ELSEWHERE), [])

    def test_a_failed_rewrite_goes_back_to_the_findings(self):
        """A real run (2026-12-15): Write the test again failed two times, and the person could not go back."""
        labels = [o["label"] for o in self.ask(dict(agent_failed("rewrite"), stage="review"))["options"]]
        self.assertEqual(labels, ["Try again", review.BACK, "Check my changed files", "Stop"])

    def test_a_failed_rewrite_of_build_goes_back_to_the_failure(self):
        """Write the test again of Build failed two times: Back puts back its files and asks build-failed again."""
        labels = [o["label"] for o in self.ask(dict(agent_failed("acceptance"), stage="build",
                                                    build_rewrite={"tests": [], "group": "G1"}))["options"]]
        self.assertEqual(labels, ["Try again", build.BACK, "Check my changed files", "Stop"])

    def test_a_support_file_of_an_acceptance_test_gets_no_allow(self):
        """A real run (2026-12-16): a repair changed the helper of two acceptance tests, and Allow was offered."""
        ask = self.ask(dict(file_question("file-no-group", ["t/Support.java"]),
                            acceptance=[{"path": "t/AcIT.java", "criteria": ["AC-01"], "support": ["t/Support.java"]}]))
        self.assertEqual([o["label"] for o in ask["options"]][0], build.REMOVE)
        self.assertNotIn("Allow", " ".join(o["label"] for o in ask["options"]))
        self.assertIn("t/Support.java is a support file of an acceptance test", ask["question"])

    def test_try_again_and_stop_alone_is_a_dead_end(self):
        ask = {"id": "agent-failed", "free_text": False,
               "options": [{"label": "Try again", "description": ""}, {"label": "Stop", "description": ""}]}
        self.assertEqual(problems(ask), ["the question agent-failed has no option that goes on with no agent "
                                         "start: Try again, Stop"])

    def test_the_typed_word_stop_stops_at_an_approval(self):
        """A typed text that names no option at an approval is a change request; the word Stop is not."""
        self.ask({})
        self.assertEqual(self.p.run("answer", "approval-2", "--stdin", stdin="Stop").returncode, 0)
        with open(self.p.file(".temper/state.json"), encoding="utf-8") as f:
            state = json.load(f)
        self.assertEqual((state["step"], state["resume"]), ("stopped", "approval-2"))
        self.assertIsNone(state.get("agent_note"))

    def test_the_screen_says_that_a_question_waits(self):
        """A real run (2026-12-15): show.txt kept the last start line of an agent while build-failed waited."""
        self.ask(build_failed())
        with open(self.p.file(".temper/show.txt"), encoding="utf-8") as f:
            lines = f.read().splitlines()
        self.assertEqual(lines[0], "Temper · Build · waits for your answer (build-failed)")
        self.assertTrue(any(line.lstrip().startswith("Path") for line in lines[1:]), lines)

    def test_typed_text_takes_back(self):
        ask = self.ask({"step": "approval-2-change"})
        self.assertTrue(ask["question"].endswith("Or type Back: the question before comes again, and nothing "
                                                 "changes."), ask["question"])
        self.assertEqual(self.p.run("answer", "approval-2", "--stdin", stdin="Back").returncode, 0)
        with open(self.p.file(".temper/state.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["step"], "approval-2")


class PipelineQuestions(unittest.TestCase):
    """The questions of the Pipeline stage before a repair: each one has a way on and says what to do."""

    def test_each_question_has_a_way_on_and_says_what_to_do(self):
        row = {"name": "test", "command": "make test"}
        asks = [pipefix.dirty_ask(ROOT, ["README.md"]), pipefix.local_ask(row, "test fails only on this computer.")]
        asks += [pipefix.checkout_ask(kind, "a" * 40, "b" * 40, "feature/x")
                 for kind in ("behind", "ahead", "diverged", "unknown", "no-head")]
        asks.append(pipequality.gate_ask("code-quality"))
        for ask in asks:
            with self.subTest(ask["id"]):
                self.assertEqual(problems(ask), [])
                self.assertIn("What to do: ", ask["question"])
        key = pipequality.key_ask("code-quality")
        self.assertTrue(key["free_text"])
        self.assertTrue(key["question"].endswith(terminal.BACK_LINE))  # typed text takes Back


if __name__ == "__main__":
    unittest.main()
