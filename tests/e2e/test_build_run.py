"""Scenarios of Build, the normal path, in each of the three samples."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import re
import subprocess
import unittest

from conversation import (SAMPLES, cli, file_in_prompt, git_log, make_sample, plan_fixture, play, remove, reported,
                          reported_body)
from conversation import write as cwrite
from test_start_run import FIXTURES, REQUEST, SLUG

PLAN = """# Plan: the quantity limit

- Request: Limit the quantity
- Date: 2026-11-30
- Status: draft

## Request
Limit the quantity of one item in a cart to 10.

## Groups

### G1: the limit in the cart
- Files: `cart/limit.txt`, `tests/limit_test.txt`
- Check: `test -f tests/limit_test.txt && grep -q 10 cart/limit.txt`

#### T1: the limit of 10
- Files: `cart/limit.txt`, `tests/limit_test.txt`
- Test: `grep -q 10 cart/limit.txt`
- Does: the limit is 10.

### G2: the error text
- Files: `cart/error.txt`
- Check: `grep -q stays cart/error.txt`

#### T2: the error names the limit
- Files: `cart/error.txt`
- Test: `grep -q limit cart/error.txt`
- Does: the error names the limit.

#### T3: the cart stays as it was
- Files: `cart/error.txt`
- Test: `grep -q stays cart/error.txt`
- Does: the error says that the cart stays as it was.

## Scenarios

### AC-01: completed by G1
- S1: an 11th unit fails
  - Then: the limit is 10
  - Test: `grep -q 10 cart/limit.txt`

### AC-02: completed by G2
- S2: the cart stays as it was
  - Then: the error says so
  - Test: `grep -q stays cart/error.txt`
"""

# The acceptance tests: ac01 completes AC-01 (G1); ac02 has AC-01 and AC-02, so it is due at G2, the later group.
AC01 = ("tests/acceptance/ac01.sh", ["AC-01"], "grep -q 10 cart/limit.txt\n")
AC02 = ("tests/acceptance/ac02.sh", ["AC-01", "AC-02"], "grep -q limit cart/error.txt && grep -q 10 cart/limit.txt\n")
WORK = {"T1": [("cart/limit.txt", "10\n"), ("tests/limit_test.txt", "the limit is 10\n")],
        "T2": [("cart/error.txt", "more than the limit of 10\n")],
        "T3": [("cart/error.txt", "more than the limit of 10; the cart stays as it was\n")]}
ACCEPTANCE_LINE = "Temper · Build · G1 · acceptance tests · agent: acceptance (sonnet) · started"
TO_BUILD = [("approval-1", 1), ("approval-2", 2)]
TITLES = ["feat(%s): the error text" % SLUG, "feat(%s): the limit in the cart" % SLUG, "The sample project"]


def write(path, rel, text):
    target = os.path.join(path, rel)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        f.write(text)


def acceptance_fixture(tests=(AC01, AC02), record=True, also=None, again=None, support=None, cases=None):
    """The acceptance agent: when a group starts, the tests of the criteria of its prompt; for Write the test again,
    the text of again (path: text) for each test that the prompt names."""
    prompts, outputs = [], []

    def fixture(path, prompt):
        prompts.append(prompt)
        rewrite = re.search(r"^Your work: write again (.*?)\. (?:The end of the group|The task )", prompt, re.M)
        if rewrite:
            for rel in rewrite.group(1).split(", "):
                write(path, rel, reported_body(path, (again or {})[rel]))
            return
        line = re.search(r"^The criteria with a test validation: (.*)\.$", prompt, re.M)
        wanted = set(re.findall(r"AC-\d+", line.group(1))) if line else set()
        there = [t for t in tests if git_tracked(path, t[0]) and not set(t[1]) <= wanted]  # of earlier groups
        covered = wanted | set(c for t in there for c in t[1])  # a test of a later criterion waits for its group
        chosen = [t for t in tests if set(t[1]) & wanted and set(t[1]) <= covered and t not in there] \
            if line else list(tests)
        for rel, _, text in chosen:
            write(path, rel, reported_body(path, text))
        for rel, text in (also or {}).items():
            write(path, rel, text)
        for rel, _, _ in chosen:
            for helper, text in ((support or {}).get(rel) or {}).items():
                write(path, helper, text)
        manifest = {"tests": [dict({"path": rel, "criteria": crit, "command": "sh " + rel},
                                   **dict({"support": sorted((support or {})[rel])} if (support or {}).get(rel) else {},
                                          **({"cases": (cases or {})[rel]} if (cases or {}).get(rel) else {})))
                              for rel, crit, _ in chosen]}
        write(path, ".temper/acceptance/manifest.json", json.dumps(manifest))
        if record:
            out = cli(path, "acceptance", "record")
            assert out.returncode == 0, out.stdout
            outputs.append(out.stdout)
    fixture.prompts, fixture.outputs = prompts, outputs
    return fixture


def git_tracked(path, rel):
    return subprocess.run(["git", "-C", path, "ls-files", "--error-unmatch", rel], capture_output=True).returncode == 0


def build_fixture(work=WORK):
    """A builder: task red, then the files of the task, then task green. It notes the acceptance files that it
    sees at each task, and each prompt."""
    seen, prompts = {}, []

    def fixture(path, prompt):
        prompts.append(prompt)
        found = re.search(r"^Your task: (T\d+) ", prompt, re.M)
        if found is None:  # a repair of a group: this builder repairs nothing
            return
        task = found.group(1)
        seen[task] = [rel for rel, _, _ in (AC01, AC02) if os.path.exists(os.path.join(path, rel))]
        cli(path, "task", "red", task)
        for rel, text in work[task]:
            write(path, rel, text)
        cli(path, "task", "green", task)
    fixture.seen, fixture.prompts = seen, prompts
    return fixture


def fixtures(accept=None, builder=None, text=PLAN):
    plan = lambda path, prompt: plan_fixture(path, prompt, text)  # noqa: E731
    return dict(FIXTURES, plan=plan, acceptance=accept or acceptance_fixture(), build=builder or build_fixture())


def git(path, *args):
    out = subprocess.run(["git", "-C", path] + list(args), capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def ledger(path):
    with open(os.path.join(path, ".temper", "ledger.jsonl"), encoding="utf-8") as f:
        return [json.loads(line) for line in f]


class Build(object):
    kind = None

    def setUp(self):
        self.base, self.path = make_sample(self.kind)

    def tearDown(self):
        remove(self.base)

    def shows(self, t):
        return [e[1] for e in t if e[0] == "show"]

    def box(self, t, title):
        found = [s[s.index(title):] for s in self.shows(t) if title in s]
        self.assertEqual(len(found), 1, title)
        return found[0][:found[0].index("\n━━━━━━") + 7]

    def committed(self, ref):
        return sorted(git(self.path, "show", "--name-only", "--format=", ref).splitlines())

    def test_group_commit(self):
        t = play(self.path, fixtures(), TO_BUILD, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual(git_log(self.path), TITLES)
        self.assertEqual(self.committed("HEAD~1"), ["cart/limit.txt", "tests/acceptance/ac01.sh", "tests/limit_test.txt"])
        self.assertEqual(self.committed("HEAD"), ["cart/error.txt", "tests/acceptance/ac02.sh"])
        self.assertEqual(git(self.path, "branch", "--show-current"), "main")
        self.assertEqual(git(self.path, "status", "--porcelain", "--untracked-files=all", "--", ".", ":!.temper", ":!.claude"), "")
        kinds = [(r["kind"], r["id"]) for r in ledger(self.path) if r["kind"] in ("group-check", "acceptance")]
        self.assertEqual(kinds, [("acceptance", AC01[0]), ("group-check", "G1"), ("acceptance", AC01[0]),
                                 ("acceptance", AC02[0]), ("group-check", "G2"), ("acceptance", AC02[0])])  # each
        # test is written (its red run) when its group starts
        # the full test suite runs once in Build: at the end of the last group, not after acceptance record
        self.assertEqual([(r["kind"], r["id"]) for r in ledger(self.path) if r["kind"] == "project-test"],
                         [("project-test", "G2")])

    def test_the_build_agent_reads_a_pack_file_of_the_project(self):
        # B1: packs: [tdd, .claude/team-rules.md]. The file has no line stages:, so each agent reads it.
        os.makedirs(os.path.join(self.path, ".claude"), exist_ok=True)
        with open(os.path.join(self.path, ".claude", "team-rules.md"), "w", encoding="utf-8") as f:
            f.write("# Team rules\n\n- Each error names the item.\n")
        # The config keeps the test command of the sample: in the Maven and Gradle samples it runs the acceptance
        # tests too, and acceptance record refuses a new acceptance file that the test command does not run.
        cwrite(self.path, ".claude/temper.config.yaml", "packs: [tdd, .claude/team-rules.md]\n")
        builder = build_fixture()
        play(self.path, fixtures(builder=builder), TO_BUILD, request=REQUEST)
        line = [l for l in builder.prompts[1].splitlines() if l.startswith("Read these packs")][0]
        self.assertIn(os.path.join(self.path, ".claude", "team-rules.md"), line)
        self.assertIn("tdd.md", line)
        self.assertIn("a pack file wins over a built-in pack", line)

    def test_commits_on_a_new_branch(self):
        t = play(self.path, fixtures(), [("approval-1", 1), ("approval-2", 1)], request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual(git(self.path, "branch", "--show-current"), "feature/" + SLUG)
        self.assertEqual(git_log(self.path), TITLES)
        self.assertEqual(git(self.path, "log", "-1", "--format=%s", "main"), "The sample project")

    def test_one_start_for_each_task(self):
        builder = build_fixture()
        t = play(self.path, fixtures(builder=builder), TO_BUILD, request=REQUEST)
        agents = [e[1] for e in t if e[0] == "agent"]
        self.assertEqual(agents, ["intent", "plan", "acceptance", "build", "acceptance", "build", "build", "review"])
        lines = [line for s in self.shows(t) for line in s.splitlines() if line.startswith("Temper · Build · ")]
        ends = [line for line in lines if " · end of the group: " in line]  # the commands, before they run
        self.assertEqual(len(ends), 2)
        self.assertTrue(ends[0].startswith("Temper · Build · G1 · end of the group: the check of G1, acceptance test "
                                           "ac01.sh"), ends[0])
        self.assertTrue(ends[1].startswith("Temper · Build · G2 · end of the group: the check of G2, acceptance test "
                                           "ac02.sh"), ends[1])
        starts = [line for line in lines if line not in ends]
        self.assertEqual(starts, [ACCEPTANCE_LINE,
                                  "Temper · Build · G1 · task 1 of 1 · agent: build (sonnet) · started",
                                  "Temper · Build · G2 · acceptance tests · agent: acceptance (sonnet) · started",
                                  "Temper · Build · G2 · task 1 of 2 · agent: build (sonnet) · started",
                                  "Temper · Build · G2 · task 2 of 2 · agent: build (sonnet) · started"])
        runs = [(r["kind"], r["id"], r["exit"] == 0) for r in ledger(self.path) if r["kind"].startswith("task-")]
        self.assertEqual(runs, [("task-red", "T1", False), ("task-green", "T1", True), ("task-red", "T2", False),
                                ("task-green", "T2", True), ("task-red", "T3", False), ("task-green", "T3", True)])
        prompt = builder.prompts[1]
        for part in ("Your task: T2 the error names the limit, in the group G2 the error text.",
                     "The files of the group G2: cart/error.txt. Change these. A file that is in no group: change "
                     "it when your work needs it, and go on: Temper asks the person after you (question B). Give the "
                     "reason for the person: run ",
                     "task need T2 <path>   (why your work needs the file, on standard input). Do not wait for an "
                     "answer.",
                     "Do not change these files: cart/limit.txt, tests/limit_test.txt (files of other groups); "
                     "tests/acceptance/ac01.sh, tests/acceptance/ac02.sh (acceptance tests).",
                     "The test command of your task: " + reported(self.path, "- Test: `grep -q limit cart/error.txt`")[9:-1],
                     "The acceptance tests that must pass when G2 ends: tests/acceptance/ac02.sh (AC-01, AC-02).",
                     'task red T2"   (the test must fail)'.replace('"', ""),
                     "Read these packs, and obey their rules for the Build stage: "):
            self.assertIn(part, prompt.replace('"', ""))

    def test_the_show_of_an_agent_is_its_start_line(self):
        """A model skips a long show that comes with an agent. The boxes and the
        lines of an approval come alone, with the action show; the agent comes with its start line only."""
        t = play(self.path, fixtures(), TO_BUILD, request=REQUEST)
        for n, entry in enumerate(t):
            if entry[0] == "agent":
                self.assertEqual(t[n - 1][0], "show", t[n - 1])
                self.assertEqual(len(t[n - 1][1].splitlines()), 1, t[n - 1][1])
                self.assertTrue(t[n - 1][1].startswith("Temper · "), t[n - 1][1])
        printed = [t[n - 1][1] for n, e in enumerate(t) if e == ("printed",)
                   and " · end of the group: " not in t[n - 1][1]]  # the line before the commands of a group end
        self.assertTrue(printed[0].startswith("You approved the plan of %s." % SLUG), printed[0])
        self.assertTrue(printed[1].startswith("━━ Temper · Build · G1 · done ━━"), printed[1])
        self.assertTrue(printed[2].startswith("━━ Temper · Build · G2 · done ━━"), printed[2])
        self.assertIn("━━ Temper · Build · done ━━", printed[2])
        self.assertEqual(t[t.index(("agent", "review")) - 2], ("printed",))

    def test_acceptance_record(self):
        true = ("tests/acceptance/ac02.sh", ["AC-01", "AC-02"], "true\n")
        accept = acceptance_fixture(tests=(AC01, true))
        t = play(self.path, fixtures(accept=accept), TO_BUILD, request=REQUEST)
        self.assertEqual([e[1] for e in t if e[0] == "ask"], ["approval-1", "approval-2", "approval-3", "approval-3"])
        g1 = self.box(t, "━━ Temper · Build · G1 · done ━━")
        self.assertIn(" Written   1 acceptance test from the intent: 1 red, as it must be\n", g1)
        g2 = " ".join(self.box(t, "━━ Temper · Build · G2 · done ━━").split())
        self.assertIn("Written 1 acceptance test from the intent: 1 already true: tests/acceptance/ac02.sh (AC-01, "
                      "AC-02)", g2)
        records = [(r["id"], r["exit"] == 0) for r in ledger(self.path) if r["kind"] == "acceptance"]
        self.assertEqual(records, [(AC01[0], False), (AC01[0], True), (true[0], True), (true[0], True)])
        self.assertIn("The criteria with a test validation: AC-02 (unit test).", accept.prompts[1])
        self.assertIn("These acceptance tests exist already: tests/acceptance/ac01.sh.", accept.prompts[1])
        prompt = accept.prompts[0]
        self.assertIn("The approved intent: %s" % os.path.join(self.path, ".temper", "specs", SLUG, "intent.md"),
                      prompt)
        self.assertNotIn("plan.md", prompt)
        self.assertIn("The criteria with a test validation: AC-01 (unit test).", prompt)
        self.assertIn("Write the tests of these criteria only: the group G1 the limit in the cart starts now", prompt)
        self.assertIn('acceptance record', prompt)
        self.assertIn("The checks of agent-done acceptance pass.", accept.outputs[0])

    def test_acceptance_files_move(self):
        builder = build_fixture()
        play(self.path, fixtures(builder=builder), TO_BUILD, request=REQUEST)
        self.assertEqual(builder.seen, {"T1": [AC01[0]], "T2": [AC01[0], AC02[0]], "T3": [AC01[0], AC02[0]]})

    def test_the_test_of_a_later_group_is_written_when_it_starts(self):
        t = play(self.path, fixtures(), TO_BUILD, request=REQUEST, until="build")
        self.assertEqual(t[-1], ("agent", "build"))
        self.assertTrue(os.path.exists(os.path.join(self.path, AC01[0])))
        self.assertFalse(os.path.exists(os.path.join(self.path, AC02[0])))
        self.assertFalse(os.path.exists(os.path.join(self.path, ".temper", "acceptance", "files")))

    def test_acceptance_new_files_only(self):
        calls = []
        good = acceptance_fixture()
        bad = acceptance_fixture(tests=(AC01,), also={"REQUESTS.md": "changed by the agent\n"})

        def accept(path, prompt):
            calls.append(prompt)
            if len(calls) == 1:
                bad(path, prompt)
            else:
                subprocess.run(["git", "-C", path, "checkout", "--", "REQUESTS.md"], check=True)
                good(path, prompt)
        t = play(self.path, fixtures(accept=accept), TO_BUILD, request=REQUEST)
        self.assertIn(("agent-done", "acceptance", 1), t)
        self.assertEqual(t[-1], ("done",))
        self.assertIn("- you changed files that were there before you started: REQUESTS.md. Put them back as "
                      "they were", calls[1])

    def test_acceptance_that_fails_two_times_asks_agent_failed(self):
        accept = acceptance_fixture(tests=(("README.md", ["AC-01"], "# Cart\n"),))
        t = play(self.path, fixtures(accept=accept), TO_BUILD + [("agent-failed", "Stop")], request=REQUEST)
        self.assertIn(("ask", "agent-failed", ["Try again", "Check my changed files", "Stop"]), t)
        self.assertEqual(git_log(self.path), ["The sample project"])
        self.assertIn("The checks of agent-done acceptance fail now. Repair each one, then run this command again:\n"
                      "- README.md is not the name of an acceptance test", accept.outputs[0])  # 0.2.0 FA
        self.assertIn("\n- README.md is a file that was there before you started: write new files only",
                      accept.outputs[0])  # the agent sees them before it ends

    def test_a_red_that_passed_first_is_named(self):
        """Red passed first, then failed."""
        base = build_fixture()

        def builder(path, prompt):
            if re.search(r"^Your task: T1 ", prompt, re.M):
                write(path, "cart/limit.txt", "a first try: 10\n")  # not the final code: no order problem
                cli(path, "task", "red", "T1")  # it passes: the test does not check the new behavior yet
                os.remove(os.path.join(path, "cart/limit.txt"))
            return base(path, prompt)
        t = play(self.path, fixtures(builder=builder), TO_BUILD, request=REQUEST)
        box = self.box(t, "━━ Temper · Build · done ━━")
        self.assertIn(" Red runs  T1: red passed first, then failed: the test changed between\n", box)

    def test_a_red_run_recovered_with_stash_is_named(self):
        """0.2.0 FE: the builder wrote the code first; task green asked for a red run, and it moved the code aside
        for it. The summary of Build says so."""
        base = build_fixture()

        def builder(path, prompt):
            if not re.search(r"^Your task: T1 ", prompt, re.M):
                return base(path, prompt)
            for rel, text in WORK["T1"]:
                write(path, rel, text)
            cli(path, "task", "green", "T1")  # refused: no red run
            os.remove(os.path.join(path, "cart/limit.txt"))
            cli(path, "task", "red", "T1")
            write(path, "cart/limit.txt", "10\n")
            cli(path, "task", "green", "T1")
        t = play(self.path, fixtures(builder=builder), TO_BUILD, request=REQUEST)
        box = " ".join(self.box(t, "━━ Temper · Build · done ━━").split())
        self.assertIn("T1: the red run came after the code (recovered with stash)", box)
        self.assertNotIn("T2: the red run came after", box)

    def _moved_aside(self, how):
        """The builder writes the code first, moves it aside for task red, and puts it back."""
        base, outputs = build_fixture(), []

        def builder(path, prompt):
            if not re.search(r"^Your task: T1 ", prompt, re.M):
                return base(path, prompt)
            for rel, text in WORK["T1"]:
                write(path, rel, text)
            code, aside = os.path.join(path, "cart/limit.txt"), os.path.join(path, "..", "limit.aside")
            if how == "cut":
                cli(path, "task", "red", "T1")  # it passes: the code is there
                os.remove(code)
            else:
                os.rename(code, aside)  # a move keeps the time of change of the file
            cli(path, "task", "red", "T1")
            if how == "cut":
                write(path, "cart/limit.txt", "10\n")
            else:
                os.rename(aside, code)
            outputs.append(cli(path, "task", "green", "T1"))
        t = play(self.path, fixtures(builder=builder), TO_BUILD + [("build-failed", "Stop")], request=REQUEST)
        self.assertIn(("ask", "build-failed", ["Repair again", "Change the plan", "Check again", "Stop"]), t)
        self.assertEqual(outputs[0].returncode, 1)
        self.assertIn("the red run of T1 does not prove that the test came first: cart/limit.txt had its final "
                      "content before the task red run and not at it", outputs[0].stdout)
        self.assertEqual(git_log(self.path), ["The sample project"])

    def test_code_cut_out_for_the_red_run_and_put_back_is_refused(self):
        self._moved_aside("cut")

    def test_code_moved_aside_for_the_red_run_and_back_is_refused(self):
        self._moved_aside("move")

    def test_a_stub_before_the_red_run_is_allowed(self):
        base = build_fixture()

        def builder(path, prompt):
            if re.search(r"^Your task: T1 ", prompt, re.M):
                write(path, "cart/limit.txt", "no limit yet\n")  # a stub: the test fails on it
            return base(path, prompt)
        play(self.path, fixtures(builder=builder), TO_BUILD, request=REQUEST)
        self.assertEqual(git_log(self.path), TITLES)

    def test_summaries(self):
        t = play(self.path, fixtures(), TO_BUILD, request=REQUEST)
        g1 = self.box(t, "━━ Temper · Build · G1 · done ━━")
        sha1, sha2 = git(self.path, "rev-parse", "--short", "HEAD~1"), git(self.path, "rev-parse", "--short", "HEAD")
        for part in (" Stage 3 of 6      agent: build (sonnet) ",
                     " Made      commit %s: 3 files\n" % sha1,
                     " Checks    [pass] each task has a red run then a green run\n"
                     "           [pass] the check command of the group passes\n"
                     "           [pass] each acceptance test passes and is unchanged\n"
                     "           [pass] each task changed only the files of its group\n",
                     " Tasks     T1 the limit of 10: red, then green\n",
                     " Proves    tests/acceptance/ac01.sh passes: it proves AC-01\n",
                     " Next      G2 the error text: 2 tasks\n"):
            self.assertIn(part, g1)
        last = [s for s in self.shows(t) if "━━ Temper · Build · done ━━" in s][0]
        g2 = self.box(t, "━━ Temper · Build · G2 · done ━━")
        build = self.box(t, "━━ Temper · Build · done ━━")
        self.assertLess(last.index(g2), last.index(build))
        self.assertIn(" Next      The summary of Build\n", g2)
        self.assertIn(" Written   1 acceptance test from the intent: 1 red, as it must be\n", g2)
        for part in (" Made      2 commits on the branch main\n",
                     " Checks    [pass] each task has a red run then a green run\n"
                     "           [pass] each acceptance test passes and is unchanged\n"
                     "           [pass] each task changed only the files of its group\n",
                     " Groups    G1 the limit in the cart: %s (3 files)\n"
                     "           G2 the error text: %s (2 files)\n" % (sha1, sha2),
                     " Proves    tests/acceptance/ac01.sh passes: it proves AC-01\n"
                     "           tests/acceptance/ac02.sh passes: it proves AC-01, AC-02\n",
                     " Next      Review: 1 reviewer (opus)\n"):
            self.assertIn(part, build)
        self.assertTrue(last.endswith("━━━━━━"), last)
        for box in (g1, g2, build):
            self.assertTrue(all(len(line) <= 74 for line in box.splitlines()), box)

    def test_baseline_again_on_a_new_base(self):
        bare = os.path.join(self.base, "origin.git")
        other = os.path.join(self.base, "other")
        git(self.base, "clone", "-q", "--bare", self.path, bare)
        git(self.path, "remote", "add", "origin", bare)
        git(self.base, "clone", "-q", bare, other)
        git(other, "-c", "user.name=o", "-c", "user.email=o@example.invalid", "commit", "-q", "--allow-empty",
            "-m", "a commit of someone else")
        git(other, "push", "-q", "origin", "main")
        t = play(self.path, fixtures(), [("approval-1", 1), ("approval-2", 1)], request=REQUEST)
        again = [s for s in self.shows(t) if "Temper · Baseline · runs again on the start of the branch" in s]
        self.assertEqual(len(again), 1)
        shows = self.shows(t)
        self.assertEqual(shows.index(again[0]) + 1, shows.index(ACCEPTANCE_LINE))
        with open(os.path.join(self.path, ".temper", "baseline.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["commit"], git(self.path, "rev-parse", "origin/main"))
        self.assertIn(" Baseline  ran again on the start of the branch: your project's",
                      self.box(t, "━━ Temper · Build · G1 · done ━━"))
        self.assertNotIn("baseline", [e[1] for e in t if e[0] == "ask"])

    def test_abandon_keeps_the_acceptance_files(self):
        play(self.path, fixtures(), TO_BUILD, request=REQUEST, until="build")
        cli(self.path, "start", "--stdin", stdin="abandon")
        self.assertEqual(cli(self.path, "answer", "abandon", "1").returncode, 0)
        self.assertIn("is abandoned", json.loads(cli(self.path, "next").stdout)["show"])
        self.assertTrue(os.path.exists(os.path.join(self.path, AC01[0])))
        self.assertFalse(os.path.exists(os.path.join(self.path, AC02[0])))  # its group did not start
        self.assertFalse(os.path.exists(os.path.join(self.path, ".temper", "acceptance")))
        self.assertFalse(os.path.exists(os.path.join(self.path, ".temper", "state.json")))
        self.assertEqual(git_log(self.path), ["The sample project"])

    def test_fail_rows_of_a_group(self):
        careless = build_fixture(work=dict(WORK, T1=[("cart/limit.txt", "10\n"), (AC01[0], "true\n")]))
        t = play(self.path, fixtures(builder=careless), TO_BUILD + [("file-no-group", 1), ("build-failed", "Stop")],
                 request=REQUEST)
        self.assertIn(("ask", "build-failed", ["Repair again", "Change the plan", "Check again", "Stop"]), t)
        with open(os.path.join(self.path, ".temper", "gates.json"), encoding="utf-8") as f:
            rows = [(r["check"], r["result"]) for r in json.load(f)["rows"] if r["stage"] == "build G1"]
        self.assertEqual(rows, [("each task has a red run then a green run", "pass"),
                                ("the check command of the group passes", "fail"),
                                ("each acceptance test passes and is unchanged", "pass"),
                                ("each task changed only the files of its group", "pass")])
        self.assertEqual(git_log(self.path), ["The sample project"])


    def guard(self):
        """The project test command with a repo guard first: no file of cart/ or tests/ has the word printf. The
        guard writes a JUnit report with the failed test guard.no_printf when it fails."""
        with open(os.path.join(self.path, ".git", "info", "exclude"), "a", encoding="utf-8") as f:
            f.write(".guard.sh\n")
        write(self.path, ".guard.sh", "rm -f .temper/guard.xml\ngrep -rqs printf cart tests || exit 0\nmkdir -p "
              ".temper\necho \"<testsuite><testcase classname='guard' name='no_printf'><failure message='printf'/>"
              "</testcase></testsuite>\" > .temper/guard.xml\nexit 1\n")
        config = os.path.join(self.path, ".claude", "temper.config.yaml")
        with open(config, encoding="utf-8") as f:
            command = f.read().split("test: ", 1)[1].strip()
        with open(config, "w", encoding="utf-8") as f:
            f.write("check.commands:\n  test: sh .guard.sh --outputFile=.temper/guard.xml && %s\n" % command)

    def test_an_acceptance_test_that_the_test_command_does_not_run(self):
        """The reports of the test command of the project name no test of an acceptance file: CI will not run it,
        so the end of Build fails. Write the test again gives a file that the command runs."""
        config = os.path.join(self.path, ".claude", "temper.config.yaml")
        with open(config, encoding="utf-8") as f:
            command = f.read().split("test: ", 1)[1].strip()
        if ".acceptance.sh" not in command:  # the Maven and Gradle samples run it already
            with open(config, "w", encoding="utf-8") as f:
                f.write("check.commands:\n  test: %s && sh .acceptance.sh --outputFile=.temper/acc.xml\n" % command)
        bad = acceptance_fixture(tests=(("tests/other/ac01_acceptance.sh", ["AC-01"], AC01[2]),),
                                 support={"tests/other/ac01_acceptance.sh": {"tests/acceptance/extra.sh": "true\n"}})
        g2 = acceptance_fixture(tests=(("tests/other/ac01_acceptance.sh", ["AC-01"], AC01[2]), AC02))
        questions = []
        t = play(self.path, fixtures(accept=lambda path, prompt: (g2 if bad.outputs else bad)(path, prompt)),
                 TO_BUILD + [("build-failed", "Stop")], request=REQUEST, questions=questions)
        wanted = "the test command of the project does not run tests/other/ac01_acceptance.sh; CI will not run it"
        self.assertNotIn("does not run", " ".join(bad.outputs))  # acceptance record runs no full suite
        asks = [e for e in t if e[:2] == ("ask", "build-failed")]
        self.assertEqual(asks[0][2], ["Write the test again", "Change the plan", "Check again", "Stop"])
        self.assertTrue(any(wanted in s for s in self.shows(t) + questions))
        # no build agent may change an acceptance test: the question comes at once, with no repair by rule
        self.assertFalse([e for e in t if e[:2] == ("agent", "build")][len(WORK):])  # one start for each task

    def test_write_the_test_again_at_a_path_that_the_test_command_runs(self):
        """The only repair of a test that the test command does not run is a new path: Write the test again declares
        it in the manifest. The test keeps its criteria, and the commit of the group holds the new file and the
        removal of the old one."""
        config = os.path.join(self.path, ".claude", "temper.config.yaml")
        with open(config, encoding="utf-8") as f:
            command = f.read().split("test: ", 1)[1].strip()
        if ".acceptance.sh" not in command:  # the Maven and Gradle samples run it already
            with open(config, "w", encoding="utf-8") as f:
                f.write("check.commands:\n  test: %s && sh .acceptance.sh --outputFile=.temper/acc.xml\n" % command)
        old, new = "tests/other/ac01_acceptance.sh", AC01[0]
        bad = acceptance_fixture(tests=((old, ["AC-01"], AC01[2]),))
        g2 = acceptance_fixture(tests=((old, ["AC-01"], AC01[2]), AC02))
        prompts = []

        def accept(path, prompt):
            if prompt.startswith("Your work: write again") or "\nYour work: write again" in prompt:
                prompts.append(prompt)
                os.remove(os.path.join(path, old))
                write(path, new, reported_body(path, AC01[2]))
                write(path, ".temper/acceptance/manifest.json", json.dumps(
                    {"tests": [{"path": new, "criteria": ["AC-01"], "command": "sh " + new}]}))
                return
            (g2 if bad.outputs else bad)(path, prompt)
        t = play(self.path, fixtures(accept=accept), TO_BUILD + [("build-failed", "Write the test again")],
                 request=REQUEST, until="review")
        self.assertEqual(len(prompts), 1)
        self.assertIn("write the manifest", prompts[0])
        self.assertEqual([e[1] for e in t if e[0] == "ask"], ["approval-1", "approval-2", "build-failed"])
        self.assertEqual(git_log(self.path), TITLES)
        self.assertEqual(sorted(git(self.path, "show", "--name-only", "--no-renames", "--format=").splitlines()),
                         sorted([AC02[0], "cart/error.txt", new, old]))
        self.assertEqual(git(self.path, "ls-files", "tests/other", new), new)
        with open(os.path.join(self.path, ".temper", "state.json"), encoding="utf-8") as f:
            entries = json.load(f)["acceptance"]
        self.assertEqual([(e["path"], e["command"], e["criteria"]) for e in entries][0], (new, "sh " + new, ["AC-01"]))

    def test_a_formatter_in_the_group_check_changes_an_acceptance_file(self):
        """A check command that formats the files (ruff format . && pytest) rewrites an acceptance file: no build
        agent changed it, so Temper records it as it is now, with one line, and the group goes on."""
        text = PLAN.replace("- Check: `test -f tests/limit_test.txt", "- Check: `printf '\\n' >> %s && test -f "
                                                                       "tests/limit_test.txt" % AC01[0])
        t = play(self.path, fixtures(text=text), TO_BUILD, request=REQUEST, until="review")
        self.assertNotIn(("ask", "build-failed"), [e[:2] for e in t])
        self.assertTrue(any("Temper · Build · G1 · the group check changed %s: Temper records it as it is now"
                            % AC01[0] in s for s in self.shows(t)))
        self.assertEqual(git_log(self.path), TITLES)

    def test_project_test_at_group_end(self):
        """A group whose code breaks another test of the project fails at the end of Build, the end of the last
        group: the full test suite runs there only."""
        self.guard()
        careless = build_fixture(work=dict(WORK, T1=[("cart/limit.txt", "10 printf\n"),
                                                     ("tests/limit_test.txt", "the limit is 10\n")]))
        t = play(self.path, fixtures(builder=careless), TO_BUILD + [("build-failed", "Stop")], request=REQUEST)
        self.assertIn(("ask", "build-failed", ["Repair again", "Change the plan", "Check again", "Stop"]), t)
        self.assertTrue(any("guard.no_printf" in s for s in self.shows(t)))
        self.assertEqual(git_log(self.path), TITLES[1:])  # G1 is committed; G2 fails at its end

    def test_a_failed_suite_at_the_end_of_build_may_repair_an_earlier_group(self):
        """G1 breaks a test of the project; the full test suite finds it at the end of G2, the end of Build. The
        repair by rule may change the files of G1 too, and the commit of G2 holds them."""
        self.guard()
        careless = build_fixture(work=dict(WORK, T1=[("cart/limit.txt", "10 printf\n"),
                                                     ("tests/limit_test.txt", "the limit is 10\n")]))
        repairs = []

        def builder(path, prompt):
            if "the cause can be in the code of an earlier group" in prompt:
                repairs.append(prompt)
                write(path, "cart/limit.txt", "10\n")
                return
            careless(path, prompt)
        t = play(self.path, fixtures(builder=builder), TO_BUILD, request=REQUEST, until="review")
        self.assertEqual(len(repairs), 1)
        self.assertNotIn("cart/limit.txt (files of other groups)", repairs[0])
        self.assertNotIn(("ask", "build-failed"), [e[:2] for e in t])
        self.assertEqual(git_log(self.path), TITLES)
        self.assertIn("cart/limit.txt", git(self.path, "show", "--name-only", "--format=", "HEAD"))

    def test_acceptance_follows_the_plan(self):
        """The acceptance agent gets the Choices and the task test commands of the plan; a case that a task test
        command names must be in the list cases of the file, and in the file."""
        text = PLAN.replace("## Groups", "## Choices\n- [note]: the limit is one line of cart/limit.txt.\n\n## Groups")
        text = text.replace("- Test: `grep -q 10 cart/limit.txt`\n- Does", "- Test: `sh tests/acceptance/ac01.sh "
                            "ac01_limit`\n- Does")
        ac01 = (AC01[0], AC01[1], "case=${1:-ac01_limit}\n" + AC01[2])
        calls = []
        bad = acceptance_fixture(tests=(ac01, AC02))
        good = acceptance_fixture(tests=(ac01, AC02), cases={AC01[0]: ["ac01_limit"]})

        def accept(path, prompt):
            calls.append(prompt)
            (bad if len(calls) == 1 else good)(path, prompt)
        t = play(self.path, fixtures(accept=accept, text=text), TO_BUILD, request=REQUEST)
        self.assertIn("the limit is one line of cart/limit.txt", calls[0])
        # the plan command as written: the Maven and Gradle samples wrap it so that it writes its report
        self.assertIn("T1: " + reported(self.path, "- Test: `sh tests/acceptance/ac01.sh ac01_limit`")[9:-1], calls[0])
        self.assertIn(("agent-done", "acceptance", 1), t)
        self.assertIn("ac01_limit", bad.outputs[0])
        self.assertIn("ac01_limit", calls[1])
        self.assertEqual(t[-1], ("done",))

    def test_a_check_that_cannot_go_red_is_refused(self):
        """0.2.0 FJ: a real run (2026-12-20), `check "name_$(basename "$rel")" "$?"` always got 0 while the file
        failed for its other checks. At acceptance record each listed case runs alone with its task test command
        (or the reports name it) and must be red before the code exists."""
        text = PLAN.replace("- Test: `grep -q 10 cart/limit.txt`\n- Does", "- Test: `sh tests/acceptance/ac01.sh "
                            "ac01_limit`\n- Does")
        always = (AC01[0], AC01[1], '[ "$1" = ac01_limit ] && exit 0\n' + AC01[2])
        ac01 = (AC01[0], AC01[1], "case=${1:-ac01_limit}\n" + AC01[2])
        calls = []
        bad = acceptance_fixture(tests=(always, AC02), cases={AC01[0]: ["ac01_limit"]})
        good = acceptance_fixture(tests=(ac01, AC02), cases={AC01[0]: ["ac01_limit"]})

        def accept(path, prompt):
            calls.append(prompt)
            (bad if len(calls) == 1 else good)(path, prompt)
        t = play(self.path, fixtures(accept=accept, text=text), TO_BUILD, request=REQUEST)
        self.assertIn("the case ac01_limit passed alone before the code exists", bad.outputs[0])
        self.assertIn("cannot go red", bad.outputs[0])
        self.assertIn(("agent-done", "acceptance", 1), t)
        self.assertNotIn("cannot go red", good.outputs[0])
        self.assertEqual(t[-1], ("done",))


    def test_a_plan_check_that_no_test_case_runs(self):
        """0.2.0 FF: a real run, the plan said that a test checks a sha256 of an unchanged body, and no test did.
        A line - Checks: names the case; the group stops at its end when no test case of that name ran."""
        text = PLAN.replace("- Test: `grep -q stays cart/error.txt`\n- Does",
                            "- Test: `grep -q stays cart/error.txt`\n- Checks: test_body_sha_unchanged\n- Does")
        if self.kind == "python":  # the tests of this sample write no report: Temper cannot tell, and says so
            t = play(self.path, fixtures(text=text), TO_BUILD, request=REQUEST)
            self.assertEqual(t[-1], ("done",))
            self.assertIn("Temper cannot tell", self.box(t, "Temper · Build · G2 · done").replace("\n            ", " "))
            return
        t = play(self.path, fixtures(text=text), TO_BUILD + [("build-failed", "Stop")], request=REQUEST)
        self.assertIn(("ask", "build-failed", ["Repair again", "Change the plan", "Check again", "Stop"]), t)
        wanted = "T3 says that its test checks test_body_sha_unchanged, and no test case test_body_sha_unchanged ran"
        self.assertTrue(any(wanted in s for s in self.shows(t)))
        self.assertEqual(git_log(self.path), TITLES[1:])  # G1 is done; G2 stops

for _kind in SAMPLES:
    _name = "Build" + _kind.capitalize()
    globals()[_name] = type(_name, (Build, unittest.TestCase), {"kind": _kind})


if __name__ == "__main__":
    unittest.main()
