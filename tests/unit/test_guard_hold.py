"""The write hold: it only denies, or says nothing."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import subprocess
import sys
import unittest

from clihelp import GUARD, Project


class Hold(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.assertEqual(self.p.run("start", "--stdin", stdin="hello").returncode, 0)

    def tearDown(self):
        self.p.remove()

    def guard(self, tool="Write", path="src/app.py", key="file_path", cwd=None, raw=None):
        data = raw if raw is not None else json.dumps(
            {"hook_event_name": "PreToolUse", "tool_name": tool, "cwd": cwd or self.p.path,
             "tool_input": {key: path}})
        result = subprocess.run([sys.executable, "-I", GUARD], input=data, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def assertDenied(self, out):
        data = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(data["hookEventName"], "PreToolUse")
        self.assertEqual(data["permissionDecision"], "deny")
        self.assertIn("hello", data["permissionDecisionReason"])

    def test_denies_a_project_file(self):
        self.assertDenied(self.guard())

    def test_deny_names_abandon(self):
        reason = json.loads(self.guard())["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("/temper:temper abandon", reason)
        self.assertIn("also while the run is stopped", reason)

    def test_denies_an_absolute_project_path(self):
        self.assertDenied(self.guard(path=self.p.file("README.md")))

    def test_denies_each_write_tool(self):
        for tool in ("Edit", "MultiEdit"):
            self.assertDenied(self.guard(tool=tool))
        self.assertDenied(self.guard(tool="NotebookEdit", key="notebook_path", path="a.ipynb"))

    def test_denies_from_a_sub_folder(self):
        os.makedirs(self.p.file("src"))
        self.assertDenied(self.guard(path="app.py", cwd=self.p.file("src")))

    def test_denies_a_path_that_leaves_temper(self):
        self.assertDenied(self.guard(path=".temper/../src/app.py"))

    def test_allows_temper_files(self):
        self.assertEqual(self.guard(path=".temper/specs/hello/intent.md"), "")
        self.assertEqual(self.guard(path=self.p.file(".temper/specs/hello/intent.md")), "")

    def test_says_nothing_outside_the_project(self):
        self.assertEqual(self.guard(path="/tmp/elsewhere.txt"), "")
        self.assertEqual(self.guard(path="../outside.txt"), "")

    def test_says_nothing_with_no_run(self):
        os.remove(self.p.file(".temper/state.json"))
        self.assertEqual(self.guard(), "")

    def test_says_nothing_when_the_hold_is_lifted(self):
        path = self.p.file(".temper/state.json")
        with open(path, encoding="utf-8") as f:
            state = json.load(f)
        state["hold"] = False
        with open(path, "w", encoding="utf-8") as f:
            json.dump(state, f)
        self.assertEqual(self.guard(), "")

    def test_fails_open_on_bad_input(self):
        self.assertEqual(self.guard(raw="not json"), "")
        self.assertEqual(self.guard(raw=json.dumps({"tool_name": "Write"})), "")

    def test_fails_open_on_a_broken_state(self):
        with open(self.p.file(".temper/state.json"), "w", encoding="utf-8") as f:
            f.write("{broken")
        self.assertEqual(self.guard(), "")

    def test_fails_open_when_temper_is_a_symlink(self):
        q = Project()
        try:
            os.rename(self.p.file(".temper"), q.file("moved"))
            os.symlink(q.file("moved"), self.p.file(".temper"))
            self.assertEqual(self.guard(), "")
        finally:
            q.remove()

    def test_says_nothing_outside_git(self):
        q = Project(git=False)
        try:
            self.assertEqual(self.guard(cwd=q.path, path="a.txt"), "")
        finally:
            q.remove()


if __name__ == "__main__":
    unittest.main()


INTENT_DOC = """# Intent: hello

## Summary
- What: the change of the request.
- Who: the users of the cart.
- Why: the problem below.
- How: a small change in the code of the cart.
- Done when: each criterion passes.

## Request
hello

## Problem
Nobody says hello.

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

## Constraints
None.

## Assumptions
None.

## Open questions
{questions}

## Decisions
None.

## Complexity
not simple
Why: one file and two criteria, and a new rule for the cart.
"""


class Words(unittest.TestCase):
    """The same hook holds the words of a question."""

    def setUp(self):
        self.p = Project()
        self.p.run("start", "--stdin", stdin="hello")
        self.p.next()

    def tearDown(self):
        self.p.remove()

    def to_ask(self, questions="None."):
        self.p.write(".temper/specs/hello/intent.md", INTENT_DOC.format(questions=questions))
        self.p.run("agent-done", "intent")
        return self.p.next()["ask"]

    def guard(self, tool_input, tool="AskUserQuestion"):
        data = json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool, "cwd": self.p.path,
                           "tool_input": tool_input})
        result = subprocess.run([sys.executable, "-I", GUARD], input=data, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    @staticmethod
    def exact(ask):
        return {"questions": [{"header": ask["header"], "question": ask["question"], "multiSelect": False,
                               "options": [dict(o) for o in ask["options"]]}]}

    def test_the_exact_question_passes(self):
        self.assertEqual(self.guard(self.exact(self.to_ask())), "")

    def test_a_changed_question_or_label_is_denied_with_the_exact_question(self):
        ask = self.to_ask()
        for change in ("question", "label", "description", "extra"):
            given = self.exact(ask)
            q = given["questions"][0]
            if change == "question":
                q["question"] = "Approve it?"
            elif change == "label":
                q["options"][0]["label"] += " (Recommended)"
            elif change == "description":
                q["options"][1]["description"] = "Share."
            else:
                q["options"].append({"label": "Other", "description": "x"})
            out = json.loads(self.guard(given))["hookSpecificOutput"]
            self.assertEqual(out["permissionDecision"], "deny", change)
            reason = out["permissionDecisionReason"]
            self.assertIn("ask the question of the CLI word for word", reason)
            self.assertEqual(json.loads(reason.split("\n", 1)[1]), self.exact(ask))

    def test_moved_line_breaks_pass(self):
        """The model moved line breaks in the box of a long question, and kept each
        word. The words count, not the spaces between them."""
        ask = self.to_ask()
        given = self.exact(ask)
        q = given["questions"][0]
        q["question"] = q["question"].replace(" ", "\n   ", 2).replace(" ", "  ", 2)
        self.assertNotEqual(q["question"], ask["question"])
        self.assertEqual(self.guard(given), "")
        q["question"] = q["question"].replace("intent", "intnet", 1)
        self.assertIn("deny", self.guard(given))

    def test_tabs_are_compared_too(self):
        ask = self.to_ask("- Q1: Which greeting?\n  - Hello\n  - Hi")
        self.assertEqual(ask["id"], "intent-question")
        given = {"questions": [{"header": t["header"], "question": t["question"], "multiSelect": False,
                                "options": [dict(o) for o in t["options"]]} for t in ask["questions"]]}
        self.assertEqual(self.guard(given), "")
        given["questions"][0]["options"][0]["label"] = "Hello there"
        self.assertIn("deny", self.guard(given))

    def test_no_question_waits_says_nothing(self):
        self.assertEqual(self.guard({"questions": [{"header": "x", "question": "y", "options": []}]}), "")
        ask = self.to_ask()
        for label in ("More", "Grill me, Teach me or Stop", "Grill me"):
            self.p.run("answer", "approval-1", "--stdin", stdin=label)
        self.assertEqual(self.p.next()["action"], "skill")
        self.assertEqual(self.guard({"questions": [{"header": "Grill", "question": "Why?", "options": []}]}), "")
        self.assertIsNotNone(ask)

    def test_fails_open(self):
        self.to_ask()
        self.p.write(".temper/ask.json", "{broken")
        self.assertEqual(self.guard({"questions": [{"header": "x", "question": "y", "options": []}]}), "")
        self.assertEqual(self.guard("not a dict"), "")

    def test_a_long_question_is_capped_the_hook_accepts_it_and_the_facts_go_to_show(self):
        """A group failure with long test output: the host tool refuses a question over about 2,000 characters."""
        import contextlib
        import io
        sys.path.insert(0, os.path.join(os.path.dirname(GUARD)))
        from temper_lib import cli, failure, terminal
        self.to_ask()
        output = "\n".join("FAIL test_%d: AssertionError: expected %d, got %d" % (i, i, i + 1) for i in range(150))
        f = {"reason": output, "stopped": "", "repairs": 1, "acceptance": True, "kind": "other"}
        action = {"action": "ask", "show": "Build: group 1 failed.",
                  "ask": failure.ask(f, "Build of group 1 failed again after one repair:",
                                     [("Repair again", "One more repair."), ("Stop", "End the run.")])}
        self.assertGreater(len(action["ask"]["question"]), 6000)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            cli._emit(self.p.path, action)
        ask = json.loads(out.getvalue())["ask"]
        self.assertLessEqual(len(ask["question"]), terminal.QUESTION_LIMIT)
        self.assertTrue(ask["question"].startswith("Build of group 1 failed again after one repair:"))
        self.assertIn("The facts are above.", ask["question"])
        self.assertIn("What to do: read the output of the test.", ask["question"])
        self.assertEqual(self.guard(self.exact(ask)), "")
        show = open(os.path.join(self.p.path, ".temper", "show.txt"), encoding="utf-8").read()
        self.assertIn("Build: group 1 failed.", show)
        self.assertIn("FAIL test_0: AssertionError", show)
        self.assertIn("FAIL test_149: AssertionError", show)
