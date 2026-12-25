"""Scenarios of the lite route, in each of the three samples."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import re
import subprocess
import unittest

from conversation import (SAMPLES, acceptance_fixture, changed_paths, cli, file_in_prompt, git_log, make_sample,
                          play, remove, reported, reported_body, write)
from test_start_run import INTENT, REQUEST, SLUG, STOP_1

INTENT_LINE = "Temper · Intent · agent: intent (opus) · started"
BUILD_LINE = "Temper · Build · T1 · agent: build (sonnet) · started"
NEW, CURRENT = "Approve: new branch", "Approve: current branch"
LITE_APPROVAL_1 = [NEW, CURRENT, "See it", "More"]
FULL_APPROVAL_1 = ["Approve the intent", "Approve: no plan (lite)", "See it", "More"]
BRANCH = ["Build: new branch", "Build: current branch"]
SIMPLE = "## Complexity\n- Level: simple\n- Why: one file and two criteria; no rule needs a plan.\n"
NOT_SIMPLE = "## Complexity\n- Level: not simple\n- Why: four files and a new rule for the cart.\n"
TITLE = "feat(%s): %s" % (SLUG, REQUEST)
MANY = ["cart/f%02d.txt" % n for n in range(1, 12)]


def intent_text(complexity=SIMPLE):
    text = INTENT.format(title="Limit the quantity of one item", request=REQUEST)
    return text[:text.index("## Complexity")] + complexity


def intents(complexity=SIMPLE):
    def fixture(path, prompt):
        write(path, os.path.relpath(file_in_prompt(prompt), path), intent_text(complexity))
    return fixture


def builder(works=(True,), files=("cart/limit.txt",)):
    """The build agent of lite: the files of the change (when works[n] is true for its start n), then task
    green T1. Each prompt is kept."""
    prompts = []

    def fixture(path, prompt):
        n = len(prompts)
        prompts.append(prompt)
        if re.search(r"^Your task: (T\d+) ", prompt, re.M) and "route: lite" not in prompt:  # Build of a plan
            task = re.search(r"^Your task: (T\d+) ", prompt, re.M).group(1)
            cli(path, "task", "red", task)
            return
        if works[n] if n < len(works) else works[-1]:
            for rel in files:
                write(path, rel, "10\n")
        cli(path, "task", "green", "T1")
    fixture.prompts = prompts
    return fixture


def true_acceptance(path, prompt):
    """An acceptance test that passes before the code: already true."""
    rel = "tests/acceptance_true.sh"
    write(path, rel, reported_body(path, "exit 0\n"))
    write(path, ".temper/acceptance/manifest.json", json.dumps(
        {"tests": [{"path": rel, "criteria": ["AC-01", "AC-02"], "command": "sh " + rel}]}))
    assert cli(path, "acceptance", "record").returncode == 0


PLAN = """# Plan: the quantity limit

- Request: Limit the quantity
- Date: 2026-12-03
- Status: draft

## Summary
- What: the change of the request.
- Who: the users of the cart.
- Why: the problem below.
- How: a small change in the code of the cart.
- Done when: each criterion passes.

## Request
Limit the quantity of one item in a cart to 10.

## Groups

### G1: the limit in the cart
- Files: {files}
- Check: `true`

#### T1: an 11th unit fails
- Files: {files}
- Test: `test -s cart/limit.txt`
- Does: add refuses an 11th unit of one item.

## Scenarios

### AC-01: completed by G1
- S1: an 11th unit fails
  - Then: add raises an error that names the limit of 10
  - Test: `true`

### AC-02: completed by G1
- S2: the cart stays as it was
  - Then: the quantity is 10 after the error
  - Test: `true`
"""


def planner(*file_lists):
    """A plan agent that puts the files of its start n in G1."""
    prompts = []

    def fixture(path, prompt):
        files = file_lists[min(len(prompts), len(file_lists) - 1)]
        prompts.append(prompt)
        write(path, os.path.relpath(file_in_prompt(prompt), path),
              reported(path, PLAN.format(files=", ".join("`%s`" % f for f in files))))
    fixture.prompts = prompts
    return fixture


def git(path, *args):
    return subprocess.run(["git", "-C", path] + list(args), capture_output=True, text=True).stdout.strip()


class Lite(object):
    kind = None

    def setUp(self):
        self.base, self.path = make_sample(self.kind)
        self.log = git_log(self.path)

    def tearDown(self):
        remove(self.base)

    def play(self, answers, request="lite " + REQUEST, complexity=SIMPLE, build=None, acceptance=None, plan=None,
             review=None):
        self.build = build or builder()
        self.questions = []
        fixtures = {"intent": intents(complexity), "build": self.build,
                    "acceptance": acceptance or acceptance_fixture}
        if plan:
            fixtures["plan"] = plan
        if review:
            fixtures["review"] = review
        return play(self.path, fixtures, answers, request=request, questions=self.questions)

    def asks(self, t):
        return [(e[1], e[2]) for e in t if e[0] == "ask"]

    def shows(self, t):
        return [e[1] for e in t if e[0] == "show"]

    def box(self, t, title):
        text = "\n".join(self.shows(t))
        head = "━━ Temper · %s · done ━━" % title
        self.assertIn(head, text)
        begin = text.index(head)
        return text[begin:text.index("\n━━━━━━", begin) + 7]

    def config(self, text):
        write(self.path, ".claude/temper.config.yaml", text)
        subprocess.run(["git", "-C", self.path, "add", "-A"], check=True)
        subprocess.run(["git", "-C", self.path, "commit", "-qm", "config"], check=True)
        self.log = git_log(self.path)

    def report(self):
        with open(os.path.join(self.path, ".temper", "specs", SLUG, "report.md"), encoding="utf-8") as f:
            return f.read()

    def test_lite_run(self):
        t = self.play([("approval-1", 1), ("approval-3", 1)])
        self.assertEqual([a for a, _ in self.asks(t)], ["approval-1", "approval-3"])
        self.assertEqual(self.asks(t)[0], ("approval-1", LITE_APPROVAL_1))
        self.assertTrue(self.questions[0].startswith(
            "Approve the intent of %s? From here, Temper writes project files and makes local commits on the "
            "branch. Nothing is pushed." % SLUG), self.questions[0])
        self.assertNotIn(("agent", "plan"), t)
        intent = self.box(t, "Intent")
        self.assertIn(" Stage 1 of 5      agent: intent (opus)", intent)
        self.assertIn(" Next      Your approval of the intent and the branch", intent)
        self.assertIn(BUILD_LINE, "\n".join(self.shows(t)))
        build = self.box(t, "Build")
        self.assertIn(" Stage 2 of 5      agent: build (sonnet)", build)
        self.assertIn("[pass] each task has a red run then a green run", build)
        self.assertIn("[pass] each acceptance test passes and is unchanged", build)
        self.assertIn("[pass] the change is inside the limits of lite", build)
        self.assertIn(" Task      T1: the acceptance tests failed before the code,", build)
        self.assertIn(" Stage 3 of 5      agent: review (opus)", self.box(t, "Review"))
        self.assertIn(" Stage 4 of 5      the CLI, no model", self.box(t, "Check"))
        self.assertIn(" Stage 5 of 5      the CLI, no model", self.box(t, "Finish"))
        self.assertEqual(git_log(self.path), [TITLE] + self.log)
        self.assertEqual(git(self.path, "branch", "--show-current"), "feature/" + SLUG)
        self.assertEqual(sorted(git(self.path, "show", "--name-only", "--format=", "HEAD").splitlines()),
                         ["cart/limit.txt", "tests/acceptance_limit.sh"])
        for name in ("intent.md", "report.md"):  # the record of the run stays on disk, not committed
            self.assertTrue(os.path.exists(os.path.join(self.path, ".temper", "specs", SLUG, name)), name)
        self.assertEqual(git(self.path, "ls-files", ".temper"), "")
        self.assertEqual([p for p in changed_paths(self.path) if not p.startswith(".temper/")], [])
        report = self.report()
        for part in ("- Route: lite: no plan", "\n- Intent  2 criteria, ", "\n- Build   1 commit, 1 acceptance test",
                     "## Tasks\n\n- T1: red, then green"):
            self.assertIn(part, report)
        self.assertNotIn("\n- Plan ", report)

    def test_build_prompt(self):
        self.play([("approval-1", 2), ("approval-3", 1)])
        prompt = self.build.prompts[0]
        self.assertIn("route: lite", prompt)
        self.assertIn("Your task: T1 ", prompt)
        self.assertIn("tests/acceptance_limit.sh (AC-01, AC-02)", prompt)
        self.assertIn("The test of your task is the set of acceptance tests: sh tests/acceptance_limit.sh", prompt)
        self.assertIn("task green T1", prompt)
        self.assertIn("task stop T1", prompt)
        self.assertNotIn("task red T1", prompt)

    def test_task_red_and_need_in_lite(self):
        outputs = []

        def agent(path, prompt):
            outputs.append(cli(path, "task", "red", "T1"))
            outputs.append(cli(path, "task", "need", "T1", "cart/cart.py", stdin="why"))
            builder()(path, prompt)
        self.play([("approval-1", 2), ("approval-3", 1)], build=agent)
        self.assertEqual(outputs[0].returncode, 0, outputs[0].stdout)
        self.assertIn("the recorded run of the acceptance tests", outputs[0].stdout)
        self.assertEqual(outputs[1].returncode, 2)
        self.assertIn("This route has no groups", outputs[1].stdout)

    def test_review_prompt_says_route_lite(self):
        prompts = []

        def reviewer(path, prompt):
            from conversation import clean_review
            prompts.append(prompt)
            write(path, file_in_prompt(prompt), json.dumps(clean_review(prompt)))
        self.play([("approval-1", 2), ("approval-3", 1)], review=reviewer)
        self.assertIn("route: lite.", prompts[0])
        self.assertNotIn("plan.md", prompts[0])

    def test_an_acceptance_test_that_the_test_command_does_not_run(self):
        """Lite has no end of a group: acceptance record runs the test command of the project one time, and an
        acceptance file that it does not run (CI would not run it) goes back to the acceptance agent."""
        config = os.path.join(self.path, ".claude", "temper.config.yaml")
        with open(config, encoding="utf-8") as f:
            command = f.read().split("test: ", 1)[1].strip()
        if ".acceptance.sh" not in command:  # the Maven, Gradle and TypeScript samples run it already
            self.config("check.commands:\n  test: %s && sh .acceptance.sh --outputFile=.temper/acc.xml\n" % command)
        outputs, prompts = [], []

        def acceptance(path, prompt):
            prompts.append(prompt)
            rel = "tests/other/acceptance_limit.sh" if not outputs else "tests/acceptance_limit.sh"
            if outputs and os.path.exists(os.path.join(path, "tests/other/acceptance_limit.sh")):
                os.remove(os.path.join(path, "tests/other/acceptance_limit.sh"))
            # a red that writes its report (else Temper cannot tell a file that the suite does not reach), and a
            # second test that the suite runs, so that its reports name tests
            write(path, rel, "( test -s cart/limit.txt\n); sh $E2E/.report.sh $?\n")
            write(path, "tests/acceptance_two.sh", reported_body(path, "test -s cart/limit.txt\n"))
            write(path, ".temper/acceptance/manifest.json", json.dumps(
                {"tests": [{"path": rel, "criteria": ["AC-01"], "command": "sh " + rel},
                           {"path": "tests/acceptance_two.sh", "criteria": ["AC-02"],
                            "command": "sh tests/acceptance_two.sh"}]}))
            outputs.append(cli(path, "acceptance", "record").stdout)
        t = self.play([("approval-1", 1), ("approval-3", 1)], acceptance=acceptance)
        wanted = "the test command of the project does not run tests/other/acceptance_limit.sh; CI will not run it"
        self.assertIn(wanted, outputs[0])
        self.assertEqual(len(prompts), 2)
        self.assertIn(wanted, prompts[1])
        self.assertNotIn("does not run", outputs[1])
        self.assertEqual([a for a, _ in self.asks(t)], ["approval-1", "approval-3"])

    def test_already_true(self):
        t = self.play([("approval-1", 2), ("approval-3", 1)], acceptance=true_acceptance)
        self.assertEqual(self.build.prompts, [])
        self.assertNotIn(("agent", "build"), t)
        self.assertIn(" Task      T1: each acceptance test was already true: no agent start", self.box(t, "Build"))
        self.assertEqual(git_log(self.path)[0], TITLE)
        self.assertEqual(git(self.path, "show", "--name-only", "--format=", "HEAD"), "tests/acceptance_true.sh")

    def test_a_repair_by_rule_then_build_failed(self):
        t = self.play([("approval-1", 2), ("build-failed", "Stop")], build=builder(works=(False,)))
        self.assertEqual(len(self.build.prompts), 2)
        self.assertIn("Your last attempt failed", self.build.prompts[1])
        self.assertEqual(self.asks(t)[-1], ("build-failed", ["Repair again", "Make a plan", "Check again", "Stop"]))  # the same failure
        self.assertTrue(self.questions[-1].startswith("Build (T1) failed again after one repair, with the same "
                                                      "failure as before the last repair"), self.questions[-1])
        self.assertEqual(git_log(self.path), self.log)

    def test_repair_again_then_it_passes(self):
        t = self.play([("approval-1", 2), ("build-failed", "Repair again"), ("approval-3", 1)],
                      build=builder(works=(False, False, True)))
        self.assertEqual(len(self.build.prompts), 3)
        self.assertEqual(git_log(self.path)[0], TITLE)
        self.assertIn("T1 repair 2 (your answer)", self.box(t, "Build"))

    def test_lite_limit_then_make_a_plan(self):
        files = ["cart/limit.txt"] + MANY
        plan = planner(files[:-1], files)
        t = self.play([("approval-1", 2), ("lite-limit", 1), ("approval-2", 1), ("approval-3", 1)],
                      build=builder(files=files), plan=plan)
        self.assertEqual([a for a, _ in self.asks(t)], ["approval-1", "lite-limit", "approval-2", "approval-3"])
        self.assertEqual(self.asks(t)[1], ("lite-limit", ["Make a plan", "Check again", "Stop"]))
        question = self.questions[1]
        self.assertIn("12 changed files that are not test files", question)
        self.assertIn("at most 10", question)
        self.assertEqual(len(plan.prompts), 2)
        for rel in files:
            self.assertIn(rel, plan.prompts[0])
        self.assertIn("each path that is changed already is in one group", plan.prompts[1])
        self.assertIn("cart/f11.txt", plan.prompts[1])
        self.assertEqual(self.asks(t)[2], ("approval-2", ["Approve the changed plan", "See it", "More"]))
        group = self.box(t, "Build · G1")
        self.assertIn(" Stage 3 of 6 ", group)
        self.assertIn("T1 an 11th unit fails: done before the plan", group)
        self.assertEqual(git_log(self.path)[0], "feat(%s): the limit in the cart" % SLUG)
        committed = git(self.path, "show", "--name-only", "--format=", "HEAD").splitlines()
        self.assertEqual(sorted(committed), sorted(files + ["tests/acceptance_limit.sh"]))
        report = self.report()
        self.assertIn("- Route: full (it started as lite: Make a plan)", report)
        self.assertIn("- T1: done before the plan", report)

    def test_a_protected_path_is_above_the_limit(self):
        self.config('autonomy.park-on-touch: ["cart/**"]\n')
        t = self.play([("approval-1", 2), ("lite-limit", "Stop")])
        self.assertEqual(self.asks(t)[-1], ("lite-limit", ["Make a plan", "Check again", "Stop"]))
        self.assertIn("cart/limit.txt: a path of autonomy.park-on-touch", self.questions[-1])
        self.assertEqual(git_log(self.path), self.log)

    def test_a_typed_branch_name(self):
        self.play([("approval-1", "branch: feature/limit-ten"), ("approval-1", 1), ("approval-3", 1)])
        self.assertEqual(git(self.path, "branch", "--show-current"), "feature/limit-ten")

    def test_a_ticket_key_is_the_scope_of_each_commit(self):
        """The key, not the slug, and the key is not in the slug."""
        self.play([("approval-1", 1), ("approval-3", 1)], request="lite ABC-123 " + REQUEST)
        log = git_log(self.path)
        self.assertTrue(log[0].startswith("feat(ABC-123): ABC-123 "), log)
        self.assertFalse([line for line in log if line.startswith("docs(")], log)
        self.assertEqual(git(self.path, "branch", "--show-current"), "feature/ABC-123-" + SLUG)

    def test_start_with_the_option(self):
        out = cli(self.path, "start", "--lite", "--stdin", stdin=REQUEST)
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertEqual(json.loads(out.stdout)["show"], INTENT_LINE)
        with open(os.path.join(self.path, ".temper", "state.json"), encoding="utf-8") as f:
            state = json.load(f)
        self.assertEqual((state["route"], state["slug"], state["request"]), ("lite", SLUG, REQUEST))

    def test_status_counts_five_stages(self):
        self.play(STOP_1)
        out = cli(self.path, "start", "--stdin", stdin="status")
        self.assertIn(" Stage     Intent (1 of 5)", json.loads(out.stdout)["show"])

    # Option 2 of approval 1 in the full route

    def test_option_lite_at_approval_1(self):
        t = self.play([("approval-1", 2), ("branch", 1), ("approval-3", 1)], request=REQUEST)
        self.assertEqual(self.asks(t)[:2], [("approval-1", FULL_APPROVAL_1), ("branch", BRANCH)])
        self.assertIn(" Complexity simple: one file and two criteria; no rule needs a plan.", self.box(t, "Intent"))
        self.assertTrue(self.questions[1].startswith("Build %s with no plan: on which branch?" % SLUG),
                        self.questions[1])
        self.assertNotIn(("agent", "plan"), t)
        self.assertIn(" Stage 2 of 5 ", self.box(t, "Build"))
        self.assertEqual(git(self.path, "branch", "--show-current"), "feature/" + SLUG)
        self.assertEqual(git_log(self.path)[0], TITLE)

    def test_no_lite_option_when_not_simple(self):
        t = self.play(STOP_1, request=REQUEST, complexity=NOT_SIMPLE)
        self.assertEqual(self.asks(t)[0], ("approval-1", ["Approve the intent", "See it", "More"]))

    def test_one_branch_only_no_branch_question(self):
        with open(os.path.join(self.path, "REQUESTS.md"), "a", encoding="utf-8") as f:
            f.write("\nchanged and not committed\n")
        t = self.play([("approval-1", 2), ("approval-3", 1)], request=REQUEST)
        self.assertEqual([a for a, _ in self.asks(t)], ["approval-1", "approval-3"])
        self.assertIn("The branch: main, the current branch.", "\n".join(self.shows(t)))
        self.assertIn("on the branch main", self.box(t, "Build"))


for _kind in SAMPLES:
    _name = "Lite" + _kind.capitalize()
    globals()[_name] = type(_name, (Lite, unittest.TestCase), {"kind": _kind})


if __name__ == "__main__":
    unittest.main()
