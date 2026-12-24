"""Scenarios of the bug run, /temper:fix, in each of the three samples."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import re
import subprocess
import unittest

from conversation import (SAMPLES, changed_paths, cli, file_in_prompt, git_log, make_sample, play, remove, reported,
                          write)

BUG = ("The code SAVE10 can be applied two times to one cart, and then the total is 20% lower. A code must "
       "count one time only.")
SLUG = "the-code-save10-counts-two-times"  # the slug comes from the title of rca.md
TITLE = "The code SAVE10 counts two times"
RCA_LINE = "Temper · Root cause · agent: rca (opus) · started"
FIX_LINE = "Temper · Fix · agent: fix (sonnet) · started"
NEW, CURRENT = "Approve: new branch", "Approve: current branch"
APPROVAL_1 = [NEW, CURRENT, "Share it", "More"]
MORE_1 = ["Change", "Grill me, Teach me or Stop", "Back to the approval"]
LEARN_1 = ["Grill me", "Teach me", "Back to the approval", "Stop"]
STOP_1 = [("approval-1", "More"), ("approval-1", "Grill me, Teach me or Stop"), ("approval-1", "Stop")]

RCA = """# {title}

- Request: The code SAVE10 can be applied two times
- Date: 2026-12-02
- Status: draft

## Request
{bug}

## Symptom
Two calls of apply_code('SAVE10') give 20% off in place of 10%.

## Root cause
cart/cart.py appends the code to the list of codes with no check that it is there already. Evidence: the
list holds SAVE10 two times after two calls.

## Proposed fix
Keep the codes in a set, so a second call changes nothing.

## Files
- `cart/fixed.txt`

## Test command
`{test}`
"""


def rca_text(title=TITLE, test="test -s cart/fixed.txt", drop=None):
    text = RCA.format(title=title, bug=BUG, test=test)
    if drop:
        text = re.sub(r"## %s\n.*?(?=\n## |\Z)" % re.escape(drop), "", text, flags=re.S)
    return text


def rcas(*texts):
    """An rca agent that writes the next text at each start, and keeps each prompt."""
    queue, prompts = list(texts) or [rca_text()], []

    def fixture(path, prompt):
        prompts.append(prompt)
        write(path, os.path.relpath(file_in_prompt(prompt), path),
              reported(path, queue.pop(0) if len(queue) > 1 else queue[0]))
    fixture.prompts = prompts
    return fixture


def fixer(works=(True,)):
    """A fix agent: task red, then the fix (when works[n] is true for its start n), then task green."""
    prompts = []

    def fixture(path, prompt):
        n = len(prompts)
        prompts.append(prompt)
        cli(path, "task", "red", "T1")
        if works[n] if n < len(works) else works[-1]:
            write(path, "cart/fixed.txt", "a code counts one time\n")
        cli(path, "task", "green", "T1")
    fixture.prompts = prompts
    return fixture


def git(path, *args):
    out = subprocess.run(["git", "-C", path] + list(args), capture_output=True, text=True)
    return out.stdout.strip()


class Fix(object):
    kind = None

    def setUp(self):
        self.base, self.path = make_sample(self.kind)
        self.log = git_log(self.path)

    def tearDown(self):
        remove(self.base)

    def play(self, answers, rca=None, fix=None, request=BUG, **kwargs):
        self.rca, self.fix = rca or rcas(), fix or fixer()
        self.questions = []
        if request is not None:
            started = cli(self.path, "start", "--fix", "--stdin", stdin=request)
            self.assertEqual(started.returncode, 0, started.stdout)
            first = json.loads(started.stdout)
            self.assertEqual((first["show"], first["action"], first["agent"]["name"]), (RCA_LINE, "agent", "rca"))
        return play(self.path, {"rca": self.rca, "fix": self.fix}, answers, questions=self.questions, **kwargs)

    def asks(self, t):
        return [(e[1], e[2]) for e in t if e[0] == "ask"]

    def shows(self, t):
        return [e[1] for e in t if e[0] == "show"]

    def box(self, t, title):
        found = [s for s in self.shows(t) if "━━ Temper · %s · done ━━" % title in s]
        self.assertTrue(found, "no summary of %s in %r" % (title, t))
        text = found[0]
        begin = text.index("━━ Temper · %s · done ━━" % title)
        return text[begin:text.index("\n━━━━━━", begin) + 7]

    def project_changes(self):
        return [p for p in changed_paths(self.path) if not p.startswith(".temper/")]

    def command(self):
        """The test command of rca.md as the run shows it (with its report for Maven and Gradle)."""
        return reported(self.path, "- Test: `test -s cart/fixed.txt`")[9:-1]

    def config(self, text):
        write(self.path, ".claude/temper.config.yaml", text)

    def test_bug_run(self):
        t = self.play([("approval-1", 1), ("approval-3", 1)])
        self.assertEqual(self.asks(t)[0], ("approval-1", APPROVAL_1))
        root_cause = self.box(t, "Root cause")
        self.assertIn(" Stage 1 of 5      agent: rca (opus)", root_cause)
        self.assertIn("Made .temper/specs/%s/rca.md: 1 file, test: %s " % (SLUG, self.command()),
                      " ".join(root_cause.split()) + " ")  # the box wraps the line where it fits
        self.assertIn("[pass] rca.md has each section and a title", root_cause)
        self.assertIn("[pass] rca.md names the files and one test command", root_cause)
        self.assertIn(" Cause     cart/cart.py appends the code", root_cause)
        self.assertIn(" Next      Your approval of the root cause and the fix", root_cause)
        question = self.questions[0]
        self.assertTrue(question.startswith("Approve the root cause and the fix of %s? From here, Temper writes "
                                            "project files and makes local commits on the branch. Nothing is "
                                            "pushed." % SLUG), question)
        self.assertIn(FIX_LINE, self.shows(t))
        fix = self.box(t, "Fix")
        self.assertIn(" Stage 2 of 5      agent: fix (sonnet)", fix)
        self.assertIn("[pass] each task has a red run then a green run", fix)
        self.assertIn("Test %s: failed before the fix, then passed" % self.command(), " ".join(fix.split()))
        self.assertIn(" Stage 3 of 5      agent: review (opus)", self.box(t, "Review"))
        self.assertIn(" Stage 4 of 5      the CLI, no model", self.box(t, "Check"))
        self.assertIn(" Stage 5 of 5      the CLI, no model", self.box(t, "Finish"))
        self.assertEqual(git_log(self.path), ["fix(%s): %s" % (SLUG, TITLE)] + self.log)
        self.assertEqual(git(self.path, "branch", "--show-current"), "fix/" + SLUG)
        for name in ("rca.md", "report.md"):  # the record of the run stays on disk, not committed
            self.assertTrue(os.path.exists(os.path.join(self.path, ".temper", "specs", SLUG, name)), name)
        self.assertEqual(git(self.path, "ls-files", ".temper"), "")
        self.assertEqual(git(self.path, "show", "--name-only", "--format=", "HEAD"), "cart/fixed.txt")
        self.assertEqual(self.project_changes(), [])
        with open(os.path.join(self.path, ".temper", "specs", SLUG, "report.md"), encoding="utf-8") as f:
            report = f.read()
        for part in ("- Route: bug", "\n- Root cause 1 file, ", "\n- Fix        1 commit, 0 repairs, ",
                     "\n- Review     0 findings", "## Tasks\n\n- T1: red, then green"):
            self.assertIn(part, report)

    def test_a_long_test_command_stays_in_the_box(self):
        long = "python3 -m unittest tests.test_cart.CartTest.test_the_same_code_two_times_counts_one_time"
        t = self.play([("approval-1", 2), ("approval-3", 1)], rca=rcas(rca_text(test="test -s cart/fixed.txt && "
                                                                                     "true " + long.split()[-1])))
        for title in ("Root cause", "Fix", "Finish"):
            box = self.box(t, title)
            self.assertEqual([line for line in box.splitlines() if len(line) > 74], [], box)
        flow = self.box(t, "Finish").split(" Flow      ", 1)[1].split("\n Branch ", 1)[0]
        self.assertTrue(flow.startswith("Root cause 1 file, "), flow)
        self.assertNotIn("test_the_same_code", flow)
        self.assertIn("\n           Fix        1 commit, 0 repairs, ", flow)

    def test_two_approvals_only(self):
        t = self.play([("approval-1", 2), ("approval-3", 1)])
        self.assertEqual([a for a, _ in self.asks(t)], ["approval-1", "approval-3"])
        self.assertEqual(git(self.path, "branch", "--show-current"), "main")
        self.assertEqual(t[-1], ("done",))

    def test_nothing_changes_before_the_click(self):
        t = self.play(STOP_1)
        self.assertEqual(self.asks(t), [("approval-1", APPROVAL_1), ("approval-1", MORE_1), ("approval-1", LEARN_1)])
        self.assertEqual(self.project_changes(), [])
        self.assertEqual(git_log(self.path), self.log)
        with open(os.path.join(self.path, ".temper", "state.json"), encoding="utf-8") as f:
            state = json.load(f)
        self.assertEqual((state["route"], state["hold"], state["step"]), ("bug", True, "approval-1"))
        t = play(self.path, {}, [("approval-1", 2), ("approval-3", 1)], until="fix")
        self.assertEqual(self.asks(t), [("approval-1", APPROVAL_1)])

    def test_red_baseline_recorded(self):
        self.config("check.commands:\n  test: echo 'FAIL: one'; exit 1\n")
        t = self.play([("approval-1", 2), ("approval-3", 1)])
        self.assertEqual([a for a, _ in self.asks(t)], ["approval-1", "approval-3"])
        with open(os.path.join(self.path, ".temper", "baseline.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["status"], "failed")

    def test_change_at_approval_1(self):
        typed = "The cause is in apply_code, not in total. Look again."
        t = self.play([("approval-1", typed), ("approval-1", 2), ("approval-3", 1)])
        self.assertEqual(len(self.rca.prompts), 2)
        self.assertIn("<<<\n%s\n>>>" % typed, self.rca.prompts[1])
        self.assertIn("Change rca.md for it", self.rca.prompts[1])
        self.assertEqual([a for a, _ in self.asks(t)], ["approval-1", "approval-1", "approval-3"])

    def test_a_failing_rca_goes_back_to_its_agent(self):
        t = self.play([("approval-1", 2), ("approval-3", 1)], rca=rcas(rca_text(drop="Test command"), rca_text()))
        self.assertEqual(len(self.rca.prompts), 2)
        self.assertIn("rca.md has no section: Test command", self.rca.prompts[1])
        self.assertEqual([a for a, _ in self.asks(t)], ["approval-1", "approval-3"])

    def test_two_test_commands_fail_the_check(self):
        t = self.play([("agent-failed", "Stop")], rca=rcas(rca_text(test="make a`\n`make b")))
        self.assertEqual(len(self.rca.prompts), 2)
        self.assertIn("the section Test command of rca.md must hold one command line", self.rca.prompts[1])
        self.assertEqual([a for a, _ in self.asks(t)], ["agent-failed"])

    def test_fix_prompt(self):
        self.play([("approval-1", 2), ("approval-3", 1)])
        prompt = self.fix.prompts[0]
        rca = os.path.join(self.path, ".temper", "specs", SLUG, "rca.md")
        self.assertIn("The approved root cause and fix: %s." % rca, prompt)
        self.assertIn("The test command of your task: " + self.command(),
                      prompt)
        self.assertIn("task red T1", prompt)
        self.assertIn("task green T1", prompt)

    def test_a_repair_by_rule_then_build_failed(self):
        t = self.play([("approval-1", 2), ("build-failed", "Stop")], fix=fixer(works=(False,)))
        self.assertEqual(len(self.fix.prompts), 2)
        self.assertIn("Your last attempt failed", self.fix.prompts[1])
        self.assertEqual(self.asks(t)[-1], ("build-failed", ["Repair again", "Check again", "Stop"]))
        question = self.questions[-1]
        self.assertTrue(question.startswith("The fix (T1) failed again after one repair"), question)
        self.assertIn("Temper · Fix · T1 failed: the test of T1 failed at task green", "\n".join(self.shows(t)))
        self.assertEqual(git_log(self.path), self.log)

    def test_repair_again_then_it_passes(self):
        t = self.play([("approval-1", 2), ("build-failed", 1), ("approval-3", 1)], fix=fixer(works=(False, False, True)))
        self.assertEqual(len(self.fix.prompts), 3)
        self.assertEqual(git_log(self.path)[0], "fix(%s): %s" % (SLUG, TITLE))
        self.assertIn("T1 repair 2 (your answer)", self.box(t, "Fix"))

    def test_task_need_is_refused(self):
        def needer(path, prompt):
            out = cli(path, "task", "need", "T1", "cart/cart.py", stdin="the cause is there")
            self.assertEqual(out.returncode, 2)
            self.assertIn("This route has no groups", out.stdout)
            fixer()(path, prompt)
        self.play([("approval-1", 2), ("approval-3", 1)], fix=needer)

    def test_review_judges_against_rca(self):
        prompts = []

        def reviewer(path, prompt):
            prompts.append(prompt)
            data = {"files_read": ["cart/fixed.txt"], "criteria": [], "findings": []}
            write(path, os.path.relpath(file_in_prompt(prompt), path), json.dumps(data))
        self.rca, self.fix = rcas(), fixer()
        cli(self.path, "start", "--fix", "--stdin", stdin=BUG)
        t = play(self.path, {"rca": self.rca, "fix": self.fix, "review": reviewer},
                 [("approval-1", 2), ("approval-3", 1)])
        rca = os.path.join(self.path, ".temper", "specs", SLUG, "rca.md")
        self.assertIn("route: bug. The approved root cause and fix: %s." % rca, prompts[0])
        self.assertIn("The criteria: none", prompts[0])
        review = self.box(t, "Review")
        self.assertIn("[pass] Review read each changed file", review)
        self.assertNotIn("each criterion and the scope have a Review entry", review)

    def test_an_issue_number_names_the_branch(self):
        self.play([("approval-1", 1), ("approval-3", 1)], request="#12 " + BUG)
        self.assertEqual(git(self.path, "branch", "--show-current"), "fix/12-" + SLUG)

    def test_a_typed_branch_name(self):
        self.play([("approval-1", "branch: fix/save10-once"), ("approval-1", 1), ("approval-3", 1)])
        self.assertEqual(git(self.path, "branch", "--show-current"), "fix/save10-once")

    def test_status_counts_five_stages(self):
        self.play(STOP_1)
        out = cli(self.path, "start", "--stdin", stdin="status")
        self.assertIn(" Stage     Root cause (1 of 5)", json.loads(out.stdout)["show"])

    def test_second_start_with_fix_starts_a_bug_run(self):
        self.play(STOP_1)
        out = cli(self.path, "start", "--fix", "--stdin", stdin="The total is wrong with SAVE25 and a pen.")
        self.assertEqual(json.loads(out.stdout)["ask"]["id"], "second-start")
        cli(self.path, "answer", "second-start", "2")
        cli(self.path, "next")
        nxt = json.loads(cli(self.path, "next").stdout)
        self.assertEqual((nxt["show"], nxt["agent"]["name"]), (RCA_LINE, "rca"))


class NoTests(unittest.TestCase):
    """With no test command (baseline none), the bug run asks the question baseline."""

    def setUp(self):
        self.base, self.path = make_sample("python")
        os.remove(os.path.join(self.path, "Makefile"))
        os.remove(os.path.join(self.path, ".claude", "temper.config.yaml"))
        subprocess.run(["git", "-C", self.path, "commit", "-qam", "no make"], check=True)

    def tearDown(self):
        remove(self.base)

    def test_the_question_baseline_comes(self):
        cli(self.path, "start", "--fix", "--stdin", stdin=BUG)
        t = play(self.path, {"rca": rcas(), "fix": fixer()},
                 [("baseline", "echo 'FAIL: x'; exit 1"), ("approval-1", 2), ("approval-3", 1)])
        self.assertEqual([e[1] for e in t if e[0] == "ask"], ["baseline", "approval-1", "approval-3"])


for _kind in SAMPLES:
    _name = "Fix" + _kind.capitalize()
    globals()[_name] = type(_name, (Fix, unittest.TestCase), {"kind": _kind})


if __name__ == "__main__":
    unittest.main()
