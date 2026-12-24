"""Scenarios of the start of a run, in each of the three samples (Python, Maven, Gradle).

They cover the start, the state, the words, approval 1 and its second menu. Each later step adds the
scenarios of its stage here or in a file of its own.
"""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import unittest

import conversation
from conversation import SAMPLES, changed_paths, cli, file_in_prompt, git_log, make_sample, play, remove

REQUEST = ("Limit the quantity of one item in a cart to 10. To add more than 10 of one item must fail "
           "with a clear error, and the cart must stay as it was.")
SLUG = "limit-the-quantity-of-one-item"
START_LINE = "Temper · Intent · agent: intent (opus) · started"
APPROVAL_1 = ["Approve the intent", "See it", "More"]
LEARN = "Grill me, Teach me or Stop"
MORE_1 = ["Change", LEARN, "Back to the approval"]
STOP_1 = [("approval-1", "More"), ("approval-1", LEARN), ("approval-1", "Stop")]  # Stop is in the second menu
TYPED = 'Use "MAX_QUANTITY" = 10; it\'s $(not run) and `not run` either.\nSecond line.'

INTENT = """# Intent: {title}

**Request:** {request}

## Summary
- What: the change of the request.
- Who: the users of the cart.
- Why: the problem below.
- How: a small change in the code of the cart.
- Done when: each criterion passes.

## Request
{request}

## Problem
A customer can add any quantity. Example: a script added 500 pens to one cart.

## Users
- A customer: adds items -> gets an error above 10

## What exists today
A Cart class with add, remove, codes and a total.

## Entry points
- `Cart.add` in `cart/cart.py` (existing)

## Acceptance criteria
- AC-01 [required] [unit test]: to add an 11th unit fails with a clear error. Why: the limit.
  - Proved by: running it
- AC-02 [required] [unit test]: the cart stays as it was after the error. Why: no half change.
  - Proved by: running it

## Scope
- In scope: the cart.
- Not in scope: a limit for each customer.
- Must keep working: add, remove, total.

## Constraints
None.

## Assumptions
The limit is for each item.

## Open questions
None.

## Decisions
None.

## Other repositories
No code search tool is connected.

## Source Traceability
- Request: the text of the request.

## Complexity
not simple
Why: one file and two criteria, and a new rule for the cart.
"""


def intent_fixture(path, prompt):
    target = file_in_prompt(prompt)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        f.write(INTENT.format(title="Limit the quantity of one item", request=REQUEST))


def broken_intent_fixture(path, prompt):
    target = file_in_prompt(prompt)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        f.write("# Intent\n\n## Request\nonly this\n")


FIXTURES = {"intent": intent_fixture}


def recording(prompts):
    """The intent fixture, and each prompt that it got is kept in prompts."""
    def fixture(path, prompt):
        prompts.append(prompt)
        intent_fixture(path, prompt)
    return {"intent": fixture}


class StartRun(object):
    """The scenarios. A subclass names the sample."""
    kind = None

    def setUp(self):
        self.base, self.path = make_sample(self.kind)
        self.log = git_log(self.path)

    def tearDown(self):
        remove(self.base)

    def assert_nothing_changed_outside_temper(self):
        self.assertEqual(git_log(self.path), self.log)
        self.assertEqual([p for p in changed_paths(self.path) if not p.startswith(".temper/")], [])

    def summary_of(self, transcript, stage="Intent"):
        shows = [e[1] for e in transcript if e[0] == "show" and e[1].startswith("━━ Temper · %s " % stage)]
        self.assertEqual(len(shows), 1)
        return shows[0]

    def test_approve_the_intent(self):
        t = play(self.path, FIXTURES, [("approval-1", 1), ("approval-2", 2)], request=REQUEST, until="acceptance")
        self.assertEqual(t[0], ("show", START_LINE))
        self.assertEqual(t[1:3], [("agent", "intent"), ("agent-done", "intent", 0)])
        self.assertEqual(t[4], ("ask", "approval-1", APPROVAL_1))
        self.assertEqual(t[-1], ("agent", "acceptance"))
        summary = self.summary_of(t)
        for part in ("━━ Temper · Intent · done ", " Stage 1 of 6 ", "agent: intent (opus)",
                     " Made      .temper/specs/%s/intent.md" % SLUG, " Checks    [pass] each section exists",
                     " Baseline  "):
            self.assertIn(part, summary)
        self.assertIn(" Next      Your approval of the intent\n", summary)  # the printed box has its row Next
        self.assert_nothing_changed_outside_temper()
        with open(os.path.join(self.path, ".temper", "state.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["stage"], "build")

    def test_the_summary_box_has_short_rule_lines(self):
        t = play(self.path, FIXTURES, [("approval-1", 1), ("approval-2", 2)], request=REQUEST)
        lines = self.summary_of(t).splitlines()
        self.assertEqual(lines[0], "━━ Temper · Intent · done ━━")
        self.assertEqual(lines[-1], "━━━━━━")
        for line in lines[1:-1]:
            self.assertNotIn("━", line)

    def test_more_then_change_with_typed_text(self):
        prompts = []
        t = play(self.path, recording(prompts), [("approval-1", "More"), ("approval-1", "Change"), ("approval-1", TYPED),
                                                 ("approval-1", 1), ("approval-2", 2)], request=REQUEST,
                 until="acceptance")
        asks = [e for e in t if e[0] == "ask" and e[1] == "approval-1"]
        self.assertEqual(asks, [("ask", "approval-1", APPROVAL_1), ("ask", "approval-1", MORE_1),
                                ("ask", "approval-1", None), ("ask", "approval-1", APPROVAL_1)])
        self.assertEqual(len(prompts), 2)
        self.assertIn("<<<\n%s\n>>>" % TYPED, prompts[1])
        self.assertFalse(os.path.exists(os.path.join(self.base, "not run")))
        self.assertEqual(t[-1], ("agent", "acceptance"))
        self.assert_nothing_changed_outside_temper()

    def test_typed_text_at_the_approval_counts_as_change(self):
        prompts = []
        play(self.path, recording(prompts), [("approval-1", TYPED), ("approval-1", 1), ("approval-2", 2)], request=REQUEST)
        self.assertIn(TYPED, prompts[1])

    def test_see_it_then_the_same_approval_comes_again(self):
        questions = []
        t = play(self.path, dict(FIXTURES, picture=conversation.picture_fixture),
                 [("approval-1", "See it"), ("see", "Back to the approval"), ("approval-1", 1), ("approval-2", 2)],
                 request=REQUEST, questions=questions)
        page = ".temper/specs/%s/pictures/index.html" % SLUG
        at = t.index(("open", page))
        self.assertEqual(t[at - 3:at], [("show", "Temper · Intent · the picture of the change · agent: picture "
                                                 "(sonnet) · started"), ("agent", "picture"), ("agent-done", "picture", 0)])
        self.assertEqual(t[at + 1:at + 3], [("ask", "see", ["Back to the approval", "Make a video (15 s)", "Publish it",
                                                            "Stop"]), ("ask", "approval-1", APPROVAL_1)])
        self.assertEqual(questions[0].splitlines()[-1], "What to do: open the picture of the change (See it) before "
                                                        "you approve.")  # the change is not simple

    def test_stop_then_continue_at_the_same_question(self):
        t = play(self.path, FIXTURES, STOP_1, request=REQUEST)
        self.assertIn("Temper stopped", t[-2][1])
        again = play(self.path, FIXTURES, [("approval-1", 1), ("approval-2", 2)])
        self.assertEqual(again[0], ("ask", "approval-1", APPROVAL_1))
        self.assertEqual(again[-1], ("done",))

    def test_status_and_report_during_the_run(self):
        t = play(self.path, FIXTURES, STOP_1, request=REQUEST)
        summary = self.summary_of(t)
        status = json.loads(cli(self.path, "start", "--stdin", stdin="status").stdout)["show"]
        self.assertIn(summary, status)
        report = json.loads(cli(self.path, "start", "--stdin", stdin="report").stdout)["show"]
        self.assertIn("approval-1: More", report)
        self.assertIn("approval-1: Stop", report)

    def test_an_agent_that_fails_two_times_asks_agent_failed(self):
        t = play(self.path, {"intent": broken_intent_fixture}, [("agent-failed", "Stop")], request=REQUEST)
        self.assertEqual([e for e in t if e[0] == "agent-done"],
                         [("agent-done", "intent", 1), ("agent-done", "intent", 1)])
        self.assertIn(("ask", "agent-failed", ["Try again", "Check my changed files", "Stop"]), t)
        self.assertNotIn("approval-1", [e[1] for e in t if e[0] == "ask"])
        self.assertIn("Temper stopped", t[-2][1])
        self.assert_nothing_changed_outside_temper()

    def test_a_second_request_while_a_run_is_active(self):
        play(self.path, FIXTURES, STOP_1, request=REQUEST)
        t = play(self.path, FIXTURES, [("second-start", 3)],
                 request="Make the cart better for customers who come back often.")
        self.assertEqual(t[0], ("ask", "second-start", ["Continue the run %s" % SLUG,
                                                         "Abandon it and start the new one", "Stop"]))
        self.assertIn("Temper stopped", t[-2][1])

    def test_abandon_then_a_new_run(self):
        play(self.path, FIXTURES, STOP_1, request=REQUEST)
        t = play(self.path, FIXTURES, [("abandon", 1)], request="abandon")
        self.assertIn("is abandoned", t[-2][1])
        self.assert_nothing_changed_outside_temper()
        again = play(self.path, FIXTURES, [("approval-1", 1), ("approval-2", 2)], request=REQUEST)
        self.assertEqual(again[0], ("show", START_LINE))


for _kind in SAMPLES:
    _name = "StartRun" + _kind.capitalize()
    globals()[_name] = type(_name, (StartRun, unittest.TestCase), {"kind": _kind})


if __name__ == "__main__":
    unittest.main()
