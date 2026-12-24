"""The CLI: start, next, agent-done, answer, with the Intent stage and approval 1."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import sys
import unittest

from clihelp import Project

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "plugin", "scripts"))
from temper_lib import flow  # noqa: E402

INTENT = """# Intent: hello

## Summary
- What: the change of the request.
- Who: the users of the cart.
- Why: the problem below.
- How: a small change in the code of the cart.
- Done when: each criterion passes.

## Request
hello

## Problem
Nobody says hello. Example: the program starts and prints nothing.

## Users
- A person: starts the program -> reads hello

## What exists today
Nothing.

## Entry points
- `Cart.add` in `cart/cart.py` (existing)

## Acceptance criteria
- AC-01 [required] [unit test]: it says hello. Why: a test.
  - Proved by: running it

## Scope
- In scope: the greeting.
- Not in scope: None.
- Must keep working: None.

## Constraints
None.

## Assumptions
None.

## Open questions
None.

## Decisions
None.

## Other repositories
No code search tool is connected.

## Complexity
not simple
Why: one file and two criteria.
"""
TRICKY = 'it\'s "quoted" $(touch /tmp/temper-pwned) `id` and \'single\'\nsecond line'
START_LINE = "Temper · Intent · agent: intent (opus) · started"
APPROVAL_1 = ["Approve the intent", "Share it", "More"]
MORE_1 = ["Change", "Grill me, Teach me or Stop", "Back to the approval"]
LEARN_1 = ["Grill me", "Teach me", "Back to the approval", "Stop"]


class UrlRequest(unittest.TestCase):
    """A request that is only a URL: the slug comes from the title of intent.md, before its summary and questions."""

    def setUp(self):
        self.p = Project()
        self.assertEqual(self.p.run("start", "--stdin", stdin="https://tickets.example.com/browse/ABC-7").returncode, 0)

    def tearDown(self):
        self.p.remove()

    def test_the_slug_comes_from_the_title_before_approval_1(self):
        out = self.p.next()
        self.assertIn(".temper/specs/abc-7/intent.md", out["agent"]["prompt"])
        text = INTENT.replace("# Intent: hello", "# Intent: Limit the cart to ten items").replace(
            "## Complexity", "## Source Traceability\n- Request: the ticket ABC-7, its description.\n\n## Complexity")
        self.p.write(".temper/specs/abc-7/intent.md", text)
        self.assertEqual(self.p.run("agent-done", "intent").returncode, 0)
        ask = self.p.next()["ask"]
        self.assertEqual((ask["id"], ask["question"].splitlines()[0]),
                         ("approval-1", "Approve the intent of abc-7-limit-the-cart-to-ten-items?"))
        self.assertTrue(os.path.exists(self.p.file(".temper/specs/abc-7-limit-the-cart-to-ten-items/intent.md")))
        self.assertEqual(self.p.run("answer", "approval-1", "1").returncode, 0)
        self.assertTrue(os.path.exists(self.p.file(".temper/specs/abc-7-limit-the-cart-to-ten-items/intent.md")))
        self.assertFalse(os.path.exists(self.p.file(".temper/specs/abc-7")))
        with open(self.p.file(".temper/state.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["slug"], "abc-7-limit-the-cart-to-ten-items")
        self.assertIn(".temper/specs/abc-7-limit-the-cart-to-ten-items/plan.md", self.p.next()["agent"]["prompt"])


class WordsRequest(unittest.TestCase):
    """A request of words: the slug comes from the title of intent.md too, not from the words (a real run,
    2026-12-15)."""

    def setUp(self):
        self.p = Project()
        result = self.p.run("start", "--stdin", stdin="implement ABC-1 (don't look at the other branch)")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def tearDown(self):
        self.p.remove()

    def test_the_slug_comes_from_the_title_not_the_words(self):
        self.assertIn(".temper/specs/abc-1-implement-don-t-look-at-the/intent.md", self.p.next()["agent"]["prompt"])
        text = INTENT.replace("# Intent: hello", "# Intent: Limit the cart to ten items")
        self.p.write(".temper/specs/abc-1-implement-don-t-look-at-the/intent.md", text)
        self.assertEqual(self.p.run("agent-done", "intent").returncode, 0)
        ask = self.p.next()["ask"]
        self.assertEqual((ask["id"], ask["question"].splitlines()[0]),
                         ("approval-1", "Approve the intent of abc-1-limit-the-cart-to-ten-items?"))
        self.assertFalse(os.path.exists(self.p.file(".temper/specs/abc-1-implement-don-t-look-at-the")))


class IntentRun(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        result = self.p.run("start", "--stdin", stdin="hello")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def tearDown(self):
        self.p.remove()

    def to_approval(self):
        self.p.next()
        self.p.write(".temper/specs/hello/intent.md", INTENT)
        self.assertEqual(self.p.run("agent-done", "intent").returncode, 0)
        return self.p.next()

    def status(self):
        return json.loads(self.p.run("start", "--stdin", stdin="status").stdout)["show"]

    def test_the_last_show_is_kept_for_the_hook(self):
        """The CLI keeps the last show that is not empty in .temper/show.txt, with the rows of where under the
        start line of an agent: on the screen only, the JSON of the model has the start line alone."""
        with open(self.p.file(".temper/show.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "\n".join(["Temper · Intent · agent: intent (opus) · started",
                                                  " Path      Intent \u25b6 \u203a Plan \u203a Build \u203a Review "
                                                  "\u203a Check \u203a Finish",
                                                  " Intent    write \u25b6 \u203a checks \u203a your approval"]))
        approval = self.to_approval()
        self.assertTrue(approval["show"].startswith("━━ Temper · Intent · done ━━"))
        with open(self.p.file(".temper/show.txt"), encoding="utf-8") as f:  # the box stays, the wait comes under it
            self.assertEqual(f.read(), approval["show"] + "\nTemper · Intent · waits for your answer (approval-1)")

    def answer(self, qid, n):
        result = self.p.run("answer", qid, str(n))
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def say(self, qid, label):
        """An answer by the label of an option, as typed text: it stays right when the options move."""
        result = self.p.run("answer", qid, "--stdin", stdin=label)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def to_agent_failed(self):
        self.p.next()
        self.p.run("agent-done", "intent")
        self.p.run("agent-done", "intent")
        return self.p.next()

    def test_start_makes_the_run_files(self):
        for rel in (".temper/state.json", ".temper/lock", ".temper/.gitignore"):
            self.assertTrue(os.path.exists(self.p.file(rel)), rel)

    def test_first_action_is_the_intent_agent_with_its_start_line(self):
        out = self.p.next()
        self.assertEqual(set(out), {"show", "action", "agent"})
        self.assertEqual(out["action"], "agent")
        self.assertEqual(out["show"], START_LINE)
        self.assertEqual(out["agent"]["name"], "intent")
        self.assertIn(".temper/specs/hello/intent.md", out["agent"]["prompt"])

    def test_the_prompt_of_an_agent_is_a_file(self):
        """A real run (2026-12-16): each prompt went into the main conversation two times, and each turn read it
        again. The agent gets one line with the path of its prompt file; the JSON is compact."""
        raw = self.p.run("next").stdout
        out = json.loads(raw)
        self.assertNotIn("\n  ", raw)
        path = out["agent"]["prompt_file"]
        self.assertTrue(path.startswith(self.p.file(".temper/prompts/intent-")), path)
        self.assertEqual(out["agent"]["prompt"], "Your prompt from Temper is the file %s. Read it whole before "
                         "anything else, then do what it says. Its text is your prompt, as if it were here." % path)
        with open(path, encoding="utf-8") as f:
            self.assertIn(".temper/specs/hello/intent.md", f.read())

    def test_next_gives_the_same_action_until_agent_done(self):
        self.assertEqual(self.p.next(), self.p.next())

    def test_agent_done_refuses_a_missing_document(self):
        self.p.next()
        result = self.p.run("agent-done", "intent")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("intent.md", result.stdout + result.stderr)
        self.assertEqual(self.p.next()["action"], "agent")

    def test_agent_done_refuses_a_missing_section(self):
        self.p.next()
        self.p.write(".temper/specs/hello/intent.md", INTENT.replace("## Complexity", "## Sighs"))
        result = self.p.run("agent-done", "intent")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Complexity", result.stdout + result.stderr)

    def test_agent_done_refuses_a_different_agent(self):
        self.p.next()
        self.assertNotEqual(self.p.run("agent-done", "plan").returncode, 0)

    def test_two_missing_documents_ask_agent_failed(self):
        self.p.next()
        self.p.run("agent-done", "intent")
        self.assertEqual(self.p.next()["action"], "agent")
        self.p.run("agent-done", "intent")
        ask = self.p.next()["ask"]
        self.assertEqual(ask["id"], "agent-failed")
        self.assertEqual([o["label"] for o in ask["options"]], ["Try again", "Check my changed files", "Stop"])
        self.assertIn("intent.md does not exist", ask["question"])

    def test_a_missing_output_says_to_wait_for_the_report(self):
        """agent-done before a background agent wrote its file: the line says that the agent may still run. It
        counts as an attempt, and the reason in the next prompt has no such line."""
        self.p.next()
        result = self.p.run("agent-done", "intent")
        self.assertEqual(result.stdout.strip(), "Temper: intent.md does not exist. " + flow.WAIT_TEXT)
        self.assertIn("wait for its report", flow.WAIT_TEXT)
        prompt = self.p.next()["agent"]["prompt"]
        self.assertIn("intent.md does not exist", prompt)
        self.assertNotIn(flow.WAIT_TEXT, prompt)

    def test_a_new_run_refuses_a_criterion_with_no_proved_by_line(self):
        """0.2.0 FB: a run that starts now needs the value; a run of an earlier version keeps its intent valid."""
        self.p.next()
        self.p.write(".temper/specs/hello/intent.md", INTENT.replace("  - Proved by: running it\n", ""))
        self.assertEqual(self.p.run("agent-done", "intent").returncode, 0)
        self.assertIn("AC-01 has no line `  - Proved by: ", self.p.next()["agent"]["prompt"])
        with open(self.p.file(".temper/state.json"), encoding="utf-8") as f:
            state = json.load(f)
        self.assertTrue(state["proof_required"])
        del state["proof_required"]  # a run that started before 0.2.0 FB
        self.p.write(".temper/state.json", json.dumps(state))
        self.assertEqual(self.p.run("agent-done", "intent").returncode, 0)
        self.assertTrue(self.p.next()["show"].startswith("━━ Temper · Intent · done ━━"))

    def test_the_second_start_gets_the_reason(self):
        self.p.next()
        self.p.run("agent-done", "intent")
        self.assertIn("intent.md does not exist", self.p.next()["agent"]["prompt"])

    def test_try_again_starts_the_agent_once_then_asks_at_once(self):
        self.p.next()
        self.p.run("agent-done", "intent")
        self.p.run("agent-done", "intent")
        self.p.next()
        self.answer("agent-failed", 1)
        self.assertEqual(self.p.next()["action"], "agent")
        self.p.run("agent-done", "intent")
        self.assertEqual(self.p.next()["ask"]["id"], "agent-failed")

    def test_try_again_then_a_good_document(self):
        self.p.next()
        self.p.run("agent-done", "intent")
        self.p.run("agent-done", "intent")
        self.p.next()
        self.answer("agent-failed", 1)
        self.assertEqual(self.to_approval()["ask"]["id"], "approval-1")

    def test_agent_failed_stop_keeps_the_run_at_that_question(self):
        self.p.next()
        self.p.run("agent-done", "intent")
        self.p.run("agent-done", "intent")
        self.p.next()
        self.say("agent-failed", "Stop")
        self.assertEqual(self.p.next()["action"], "done")
        self.assertEqual(self.p.next()["ask"]["id"], "agent-failed")

    def test_check_my_changed_files_goes_to_approval_1_with_no_agent(self):
        """The intent agent failed two times. You write a correct intent.md and choose Check my changed files. The
        same checks pass. No agent starts. The run goes to approval 1."""
        self.to_agent_failed()
        self.p.write(".temper/specs/hello/intent.md", INTENT)
        self.say("agent-failed", "Check my changed files")
        out = self.p.next()
        self.assertEqual(out["action"], "ask")
        self.assertEqual(out["ask"]["id"], "approval-1")
        self.assertEqual(out["ask"]["options"][0]["label"], "Approve the intent")

    def test_summary_and_approval_question(self):
        """The summary comes alone with the action show; then the question is short, so that a dialog that cuts a
        long text shows all of it."""
        self.p.next()
        self.p.write(".temper/specs/hello/intent.md", INTENT)
        self.p.run("agent-done", "intent")
        self.shown, out = self.p.next(raw=True), self.p.next(raw=True)
        self.assertEqual(set(out), {"show", "action", "ask"})
        self.assertEqual(out["show"], "")
        self.assertEqual(out["ask"]["question"], "Approve the intent of hello?")
        self.assertEqual(self.shown["action"], "show")
        summary = self.shown["show"]
        self.assertTrue(summary.startswith("━━ Temper · Intent · done "))
        self.assertIn("\n Complexity not simple: one file and two criteria. A plan splits the\n"
                      "             work, and you approve it before any code.\n", summary)
        self.assertTrue(summary.endswith("\n━━━━━━"))
        self.assertIn(" Next      Your approval of the intent", summary)
        self.assertEqual(self.p.next(raw=True), out)  # the same question again, with no summary
        for part in (" Stage 1 of 6 ", "agent: intent (opus)", " Made ", " Checks    [pass]",
                     "intent.md: 1 criterion\n", " Criteria  AC-01 it says hello (proved by a unit test)\n",
                     " Baseline  no test command was found in your project\n"):
            self.assertIn(part, summary)
        ask = out["ask"]
        self.assertEqual(ask["id"], "approval-1")
        self.assertEqual(ask["header"], "Temper")
        self.assertFalse(ask["free_text"])
        self.assertEqual([o["label"] for o in ask["options"]], APPROVAL_1)
        self.assertIn(" Next      Your approval of the intent", self.status())

    def test_the_summary_is_in_the_question_only_while_it_is_shown(self):
        self.to_approval()
        self.answer("approval-1", 3)
        more = self.p.next()
        self.assertEqual((more["show"], more["ask"]["question"]), ("", "More for the intent of hello"))

    def test_a_part_in_brackets_stays_on_one_line(self):
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))), "plugin", "scripts"))
        from temper_lib import terminal
        lines = terminal.wrap("AC-01 A customer can save the cart and load it on the next visit, with each "
                              "item (proved by a test)", 6)
        self.assertTrue(lines[-1].endswith("(proved by a test)"))
        self.assertTrue(all(len(l) <= terminal.WIDTH for l in lines))

    def test_a_short_agent_time_is_in_seconds(self):
        self.assertRegex(self.to_approval()["show"].splitlines()[1], r"agent: intent \(opus\)      \d+ s$")

    def test_no_lite_option_when_not_simple(self):
        labels = [o["label"] for o in self.to_approval()["ask"]["options"]]
        self.assertFalse([l for l in labels if "lite" in l])

    def test_the_intent_checks_are_rows_of_gates_json(self):
        self.to_approval()
        with open(self.p.file(".temper/gates.json")) as f:
            rows = json.load(f)["rows"]
        self.assertEqual([(r["stage"], r["check"], r["result"]) for r in rows],
                         [("intent", "each section exists", "pass"),
                          ("intent", "each criterion has an id and a validation", "pass"),
                          ("intent", "each criterion has a Why", "pass"),
                          ("intent", "each user has a chain", "pass"),
                          ("intent", "no blocking question is left", "pass"),
                          ("intent", "each project rule has its form and its source", "pass")])

    def test_the_cli_writes_the_header_and_accepts_the_intent(self):
        """Created, Author and Status by the CLI; accepted at approval 1."""
        import subprocess
        subprocess.run(["git", "-C", self.p.path, "config", "user.name", "Ana Lee"], check=True)
        subprocess.run(["git", "-C", self.p.path, "config", "user.email", "ana@example.com"], check=True)
        self.to_approval()
        with open(self.p.file(".temper/specs/hello/intent.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("- Request: hello\n- Created: ", text)
        self.assertIn("- Author: Ana Lee <ana@example.com>\n- Status: draft\n", text)
        self.answer("approval-1", 1)
        with open(self.p.file(".temper/specs/hello/intent.md"), encoding="utf-8") as f:
            self.assertIn("- Status: accepted\n", f.read())

    def test_lite_keeps_the_status_accepted_after_the_branch(self):
        """The approval that lifts the hold wrote approved into intent.md in lite."""
        self.p.next()
        text = INTENT.replace("## Complexity\nnot simple\nWhy:", "## Complexity\n- Level: simple\n- Why:")
        self.p.write(".temper/specs/hello/intent.md", text.replace("- Created: ", "- Created: <the CLI writes it>"))
        self.assertEqual(self.p.run("agent-done", "intent").returncode, 0)
        self.p.next()
        self.answer("approval-1", 2)
        for _ in range(4):  # the baseline question, then the hold lifts (one branch only here: no question)
            out = self.p.next(raw=True)
            if out["action"] == "agent":
                break
            if out["action"] == "ask":
                self.answer(out["ask"]["id"], 1)
        self.assertEqual(out["agent"]["name"], "acceptance")
        with open(self.p.file(".temper/specs/hello/intent.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("- Status: accepted\n", text)
        self.assertRegex(text, r"- Created: \d{4}-\d\d-\d\d\n")

    def test_a_deferred_question_is_not_asked_and_is_in_the_summary(self):
        self.p.next()
        text = INTENT.replace("## Open questions\nNone.", "## Open questions\n- Deferred: Does it say hello in "
                              "French?\n  - Why the work can go on: all users read English.\n  - Needed by: [after merge]")
        self.p.write(".temper/specs/hello/intent.md", text)
        self.assertEqual(self.p.run("agent-done", "intent").returncode, 0)
        out = self.p.next()
        self.assertEqual(out["ask"]["id"], "approval-1")
        self.assertIn("\n Deferred  Does it say hello in French? (needed by: after merge)\n", out["show"])

    def test_next_gives_the_same_question_until_answer(self):
        self.assertEqual(self.to_approval()["ask"], self.p.next()["ask"])

    def test_approve_starts_the_plan_agent_and_keeps_the_intent(self):
        self.to_approval()
        self.answer("approval-1", 1)
        out = self.p.next()
        self.assertEqual(out["action"], "agent")
        self.assertEqual(out["show"], "Temper · Plan · agent: plan (opus) · started")
        self.assertEqual(out["agent"]["name"], "plan")
        self.assertIn(self.p.file(".temper/specs/hello/intent.md"), out["agent"]["prompt"])
        self.assertTrue(os.path.exists(self.p.file(".temper/lock")))
        with open(self.p.file(".temper/specs/hello/intent.md"), encoding="utf-8") as f:
            self.assertIn("## Acceptance criteria", f.read())

    def share_ask(self):
        self.to_approval()
        self.answer("approval-1", 2)
        return self.p.next()

    def test_share_asks_how(self):
        out = self.share_ask()
        self.assertEqual(out["ask"]["id"], "share")
        self.assertEqual([o["label"] for o in out["ask"]["options"]], ["Publish it", "Keep the file"])
        self.assertEqual(self.p.next(), out)

    def test_share_then_the_same_question(self):
        self.share_ask()
        self.answer("share", 2)
        out = self.p.next()
        self.assertEqual(set(out), {"show", "action", "share"})
        document, page = out["share"]["document"], out["share"]["page"]
        self.assertIsNone(out["share"]["where"])
        self.assertEqual(document, self.p.file(".temper/saved/share/hello-intent.md"))
        with open(document, encoding="utf-8") as f:
            copy = f.read()
        self.assertNotIn("## Complexity", copy)
        self.assertIn("## Acceptance criteria", copy)
        self.assertFalse(page.startswith(self.p.path))
        self.assertTrue(page.endswith(os.path.join("temper-share", "hello", "intent.html")))
        again = self.p.next()
        self.assertEqual(again["ask"]["id"], "approval-1")
        self.assertEqual(again["show"], "The page of the intent: %s" % page)
        self.assertEqual([o["label"] for o in again["ask"]["options"]], APPROVAL_1)
        self.answer("approval-1", 3)
        self.assertEqual(self.p.next()["show"], "")

    def test_an_older_page_is_removed_before_a_new_share(self):
        self.share_ask()
        self.answer("share", 2)
        page = self.p.next()["share"]["page"]
        self.addCleanup(lambda: os.path.exists(page) and os.remove(page))
        os.makedirs(os.path.dirname(page), exist_ok=True)
        with open(page, "w") as f:
            f.write("old page")
        self.answer("approval-1", 2)
        self.answer("share", 2)
        self.assertEqual(self.p.next()["share"]["page"], page)
        self.assertFalse(os.path.exists(page))

    def test_publish_it_takes_where_as_typed_text(self):
        self.share_ask()
        self.answer("share", 1)
        ask = self.p.next()["ask"]
        self.assertEqual(ask["id"], "share")
        self.assertTrue(ask["free_text"])
        self.assertIn("Where must the page go?", ask["question"])
        result = self.p.run("answer", "share", "--stdin", stdin="the wiki of the team, space 'CART'\n")
        self.assertEqual(result.returncode, 0, result.stdout)
        out = self.p.next()
        self.assertEqual(out["action"], "share")
        self.assertEqual(out["share"]["where"], "the wiki of the team, space 'CART'")
        self.assertEqual(self.p.next()["ask"]["id"], "approval-1")

    def test_typed_text_at_share_is_where(self):
        self.share_ask()
        result = self.p.run("answer", "share", "--stdin", stdin="on the wiki of my team")
        self.assertEqual(result.returncode, 0, result.stdout)
        out = self.p.next()
        self.assertEqual((out["action"], out["share"]["where"]), ("share", "on the wiki of my team"))

    def test_typed_share_it_at_the_approval_shares_at_once(self):
        self.to_approval()
        result = self.p.run("answer", "approval-1", "--stdin", stdin="Share it on the wiki of my team\n")
        self.assertEqual(result.returncode, 0, result.stdout)
        out = self.p.next()
        self.assertEqual((out["action"], out["share"]["where"]), ("share", "on the wiki of my team"))
        self.assertEqual(self.p.next()["ask"]["id"], "approval-1")

    def test_typed_share_it_alone_asks_how(self):
        self.to_approval()
        self.p.run("answer", "approval-1", "--stdin", stdin="share it")
        self.assertEqual(self.p.next()["ask"]["id"], "share")

    def test_more_gives_the_second_menu_with_the_same_id(self):
        self.to_approval()
        self.answer("approval-1", 3)
        ask = self.p.next()["ask"]
        self.assertEqual(ask["id"], "approval-1")
        self.assertEqual([o["label"] for o in ask["options"]], MORE_1)
        self.say("approval-1", "Grill me, Teach me or Stop")
        ask = self.p.next()["ask"]
        self.assertEqual(ask["id"], "approval-1")
        self.assertEqual([o["label"] for o in ask["options"]], LEARN_1)

    def test_back_to_the_approval_changes_nothing(self):
        """Back to the approval, in the menu More, gives approval 1 again. No agent starts. The intent stays."""
        before = self.to_approval()
        with open(self.p.file(".temper/specs/hello/intent.md"), encoding="utf-8") as f:
            text = f.read()
        self.say("approval-1", "More")
        self.say("approval-1", "Back to the approval")
        again = self.p.next()
        self.assertEqual(again["action"], "ask")
        self.assertEqual(again["ask"]["id"], "approval-1")
        self.assertEqual(again["ask"]["options"], before["ask"]["options"])
        with open(self.p.file(".temper/specs/hello/intent.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), text)

    def test_grill_me_and_teach_me_then_the_same_approval(self):
        self.to_approval()
        for label, name in (("Grill me", "grill-me"), ("Teach me", "teach-me")):
            self.say("approval-1", "More")
            self.say("approval-1", "Grill me, Teach me or Stop")
            self.say("approval-1", label)
            out = self.p.next()
            self.assertEqual(out["action"], "skill")
            self.assertEqual(out["skill"], {"name": name, "document": self.p.file(".temper/specs/hello/intent.md")})
            self.assertEqual(self.p.next()["ask"]["options"][0]["label"], "Approve the intent")

    def test_change_takes_typed_text_and_the_intent_agent_runs_again(self):
        self.to_approval()
        self.answer("approval-1", 3)
        self.answer("approval-1", 1)
        ask = self.p.next()["ask"]
        self.assertTrue(ask["free_text"])
        self.assertNotIn("options", ask)
        result = self.p.run("answer", "approval-1", "--stdin", stdin=TRICKY + "\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        out = self.p.next()
        self.assertEqual(out["action"], "agent")
        self.assertEqual(out["show"], "Temper · Intent · change for your text · agent: intent (opus) · started")
        self.assertIn("<<<\n%s\n>>>" % TRICKY, out["agent"]["prompt"])
        self.assertFalse(os.path.exists("/tmp/temper-pwned"))
        self.assertEqual(self.p.run("agent-done", "intent").returncode, 0)
        again = self.p.next()
        self.assertTrue(again["show"].startswith("━━ Temper · Intent · done "))
        self.assertEqual(again["ask"]["question"], "Approve the intent of hello?")

    def test_stop_keeps_the_run(self):
        self.to_approval()
        self.say("approval-1", "More")
        self.say("approval-1", "Grill me, Teach me or Stop")
        self.say("approval-1", "Stop")
        self.assertEqual(self.p.next()["action"], "done")
        self.assertTrue(os.path.exists(self.p.file(".temper/state.json")))
        self.assertTrue(os.path.exists(self.p.file(".temper/lock")))
        again = self.p.next()
        self.assertEqual(again["action"], "ask")
        self.assertEqual(again["ask"]["id"], "approval-1")
        self.assertEqual(again["ask"]["options"][0]["label"], "Approve the intent")

    def test_typed_text_that_names_an_option_counts_as_that_option(self):
        self.to_approval()
        self.p.run("answer", "approval-1", "--stdin", stdin="share it\n")
        self.assertEqual(self.p.next()["ask"]["id"], "share")

    def test_other_typed_text_at_approval_counts_as_change(self):
        self.to_approval()
        self.p.run("answer", "approval-1", "--stdin", stdin="Add a goodbye too.")
        out = self.p.next()
        self.assertEqual(out["action"], "agent")
        self.assertIn("Add a goodbye too.", out["agent"]["prompt"])

    def test_wrong_id_or_number_changes_nothing(self):
        before = self.to_approval()
        self.assertNotEqual(self.p.run("answer", "approval-2", "1").returncode, 0)
        self.assertNotEqual(self.p.run("answer", "approval-1", "4").returncode, 0)
        self.assertNotEqual(self.p.run("answer", "approval-1", "x").returncode, 0)
        self.assertEqual(self.p.next()["ask"], before["ask"])

    def test_state_holds_the_hold_and_timestamps(self):
        self.to_approval()
        with open(self.p.file(".temper/state.json"), encoding="utf-8") as f:
            state = json.load(f)
        self.assertTrue(state["hold"])
        self.assertEqual(state["slug"], "hello")
        self.assertTrue(state["times"])


class NoRun(unittest.TestCase):
    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.remove()

    def test_next_with_no_run_is_done(self):
        out = self.p.next()
        self.assertEqual(out["action"], "done")
        self.assertIn("No run is active", out["show"])

    def test_start_needs_text(self):
        self.assertNotEqual(self.p.run("start", "--stdin", stdin="  \n").returncode, 0)

    def test_start_needs_stdin_flag(self):
        self.assertNotEqual(self.p.run("start").returncode, 0)

    def test_start_outside_git_is_one_clear_line(self):
        q = Project(git=False)
        try:
            result = q.run("start", "--stdin", stdin="hello")
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(len(result.stdout.strip().splitlines()), 1)
        finally:
            q.remove()

    def test_request_with_shell_text_is_kept_as_typed(self):
        result = self.p.run("start", "--stdin", stdin=TRICKY)
        self.assertEqual(result.returncode, 0, result.stderr)
        with open(self.p.file(".temper/state.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["request"], TRICKY)

    def test_unknown_command(self):
        self.assertNotEqual(self.p.run("frobnicate").returncode, 0)


PLAN = """# Plan: hello

## Summary
- What: the change of the request.
- Who: the users of the cart.
- Why: the problem below.
- How: a small change in the code of the cart.
- Done when: each criterion passes.

## Request
hello

## Groups

### G1: the greeting
- Files: `hello.py`, `test_hello.py`
- Check: `python3 -m unittest test_hello`

#### T1: say hello
- Files: `hello.py`, `test_hello.py`
- Test: `python3 -m unittest test_hello`

## Scenarios

### AC-01: completed by G1
- S1: it says hello
  - Then: the output is hello
  - Test: `python3 -m unittest test_hello`
"""


class IntentSelfCheck(unittest.TestCase):
    """The intent agent runs the checks of agent-done intent before it ends: 3 of 5 starts in a real run only
    repaired the form (2026-12-10)."""

    def setUp(self):
        self.p = Project()
        self.p.run("start", "--stdin", stdin="hello")

    def tearDown(self):
        self.p.remove()

    def test_the_intent_agent_checks_its_file(self):
        prompt = self.p.next()["agent"]["prompt"]
        self.assertIn("The command that checks the file, with the checks of the CLI (it changes no file): ", prompt)
        self.assertIn(" check intent", prompt)
        self.assertTrue(self.p.run("check", "intent").stdout.strip().endswith(
            "/.temper/specs/hello/intent.md does not exist."))
        self.p.write(".temper/specs/hello/intent.md", INTENT.split("## Acceptance criteria")[0])
        out = self.p.run("check", "intent").stdout
        self.assertTrue(out.startswith("Temper: repair each failed check, then run this command again:\n- "), out)
        self.assertEqual(self.p.next()["agent"]["name"], "intent")  # the check changed no step
        self.p.write(".temper/specs/hello/intent.md", INTENT)
        self.assertEqual(self.p.run("check", "intent").stdout.strip(), "Temper: the checks of intent.md pass.")
        self.p.run("agent-done", "intent")
        result = self.p.run("check", "intent")
        self.assertEqual((result.returncode, result.stdout.strip()), (2, "No intent agent is running now."))


class PlanRun(unittest.TestCase):
    """The Plan stage in a project with no test command."""

    def setUp(self):
        self.p = Project()
        self.p.run("start", "--stdin", stdin="hello")
        self.p.next()
        self.p.write(".temper/specs/hello/intent.md", INTENT)
        self.p.run("agent-done", "intent")
        self.p.next()
        self.p.run("answer", "approval-1", "1")

    def tearDown(self):
        self.p.remove()

    def test_agent_done_plan_needs_groups_tasks_and_scenarios(self):
        self.assertEqual(self.p.next()["agent"]["name"], "plan")
        result = self.p.run("agent-done", "plan")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.strip(), "Temper: plan.md does not exist. " + flow.WAIT_TEXT)
        self.p.write(".temper/specs/hello/plan.md", PLAN)
        self.assertEqual(self.p.next()["action"], "agent")
        self.assertEqual(self.p.run("agent-done", "plan").returncode, 0)

    def test_no_test_command_asks_baseline(self):
        self.p.next()
        self.p.write(".temper/specs/hello/plan.md", PLAN)
        self.p.run("agent-done", "plan")
        out = self.p.next()  # a small plan: plan.review auto starts no review
        summary = out["show"]
        self.assertIn(" Review    not run: a small plan (1 task, 1 group; plan.review auto).\n", summary)
        self.assertNotIn("━━", out["ask"]["question"])
        self.assertIn("━━ Temper · Plan · done ━━", summary)
        self.assertIn(" Flow      G1 the greeting\n              T1 say hello (2 files)\n", summary)
        self.assertIn(" Proves    1 scenario for 1 criterion, 0 by hand\n", summary)
        self.assertIn(" After     Build: 1 test writer, then 1 builder start, one for each\n"
                      "             task (sonnet)\n"
                      "           Review: 1 reviewer (opus)\n"
                      "           Check: the CLI runs your commands, no model\n"
                      "           Finish: your approval of the result\n", summary)
        self.assertIn(" Baseline  no test command was found in your project", summary)
        ask = out["ask"]
        self.assertEqual(ask["id"], "baseline")
        self.assertEqual(ask["question"], "No test command was found in your project.\nOr type the test command of your "
                                          "project (for example: mvn -q test): it is kept for this run.")
        with open(self.p.file(".temper/specs/hello/plan.md"), encoding="utf-8") as f:
            self.assertIn("## Overview\n", f.read())
        self.assertEqual(ask["options"][0], {"label": "Go on", "description": "Each check that needs a test run "
                                                                               "is not measured, never passed."})
        self.assertEqual(self.p.next()["ask"], out["ask"])
        self.p.run("answer", "baseline", "1")
        again = self.p.next()
        self.assertEqual((again["show"], again["ask"]["id"]), ("", "approval-2"))
        self.assertEqual([o["label"] for o in again["ask"]["options"]][-2:], ["Share it", "More"])



class TypedWord(unittest.TestCase):
    """Typed text names an option by its label, or by the part of its label before ":"."""

    def choose(self, labels, text):
        import sys
        from clihelp import ROOT
        sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
        from temper_lib import flow
        return flow._choose_by_text({"options": [{"label": l} for l in labels]}, text)

    def test_the_word_before_the_colon_names_the_option(self):
        self.assertEqual(self.choose(["Allow: add this file to group G1", "Stop"], "allow"), 1)

    def test_a_word_of_two_options_names_none(self):
        self.assertIsNone(self.choose(["Approve: new branch", "Approve: current branch", "Share it"], "Approve"))

    def test_a_word_with_no_colon_in_the_label_must_be_whole(self):
        self.assertIsNone(self.choose(["Share it", "More"], "share"))


if __name__ == "__main__":
    unittest.main()
