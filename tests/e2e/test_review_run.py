"""Scenarios of Review and the question findings, in each of the three samples."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import re
import subprocess
import unittest

from conversation import (SAMPLES, clean_review, cli, file_in_prompt, git_log, make_sample, plan_fixture, play,
                          prompt_list, remove, reported_body, write)
from test_build_run import PLAN, TITLES, WORK, acceptance_fixture
from test_start_run import FIXTURES, REQUEST, SLUG

VERSION = json.load(open(os.path.join(os.path.dirname(__file__), "..", "..", "plugin", ".claude-plugin",
                                      "plugin.json")))["version"]


def run_id(message):
    """The id of the run in the Temper-Run trailer of a commit message."""
    return re.search(r"Temper-Run: (t-[0-9a-f]{8})$", message).group(1)

TO_REVIEW = [("approval-1", 1), ("approval-2", 2)]
OPTIONS = ["Repair these findings", "Accept a finding", "Stop"]
AFTER_RULE = ["Repair these findings", "Accept a finding", "Change the plan", "Stop"]  # a repair by rule left it open
WRITE = "Write the test again"
BACK_LINE = "\nOr type Back: the question before comes again, and nothing changes."  # each question of typed text
REVIEW_LINE = "Temper · Review · agent: review (opus) · started"
AUTO = "Temper · Review · repair by rule: each finding can be repaired."
CHANGED = ["cart/error.txt", "cart/limit.txt", "tests/acceptance/ac01.sh", "tests/acceptance/ac02.sh",
           "tests/limit_test.txt"]


def high(file, line, claim, level="high"):
    return {"level": level, "file": file, "line": line, "claim": claim}


LIMIT = high("cart/limit.txt", 1, "the limit is not checked for admin users")
ERROR = high("cart/error.txt", 1, "the error does not name the item")
LOW = high("cart/limit.txt", 1, "the name is not clear", level="low")
LOCKED = high("tests/acceptance/ac01.sh", 1, "the test reads git status, so it fails after the commit")


def keep_open(*numbers, reason="it is still open"):
    """A review after a repair that keeps each finding of numbers open."""
    return lambda prompt: clean_review(prompt, answers=[{"number": n, "still_open": True, "reason": reason}
                                                        for n in numbers])


def reviewer(*runs):
    """A reviewer that writes one review.json for each run: a list of findings, or a function (prompt) -> data.
    After the last run, each run is clean. It keeps each prompt."""
    prompts = []

    def fixture(path, prompt):
        n = len(prompts)
        prompts.append(prompt)
        run = runs[n] if n < len(runs) else []
        data = run(prompt) if callable(run) else clean_review(prompt, findings=run)
        write(path, file_in_prompt(prompt), json.dumps(data))
    fixture.prompts = prompts
    return fixture


def builder(repairs=()):
    """A builder: each task does its normal work; repair n writes the files of repairs[n - 1]."""
    prompts = []

    def fixture(path, prompt):
        prompts.append(prompt)
        repair = re.search(r"^Your repair: repair (\d+) ", prompt, re.M)
        if repair:
            n = int(repair.group(1))
            for rel, text in (repairs[n - 1] if n <= len(repairs) else []):
                write(path, rel, text)
            return
        task = re.search(r"^Your task: (T\d+) ", prompt, re.M).group(1)
        cli(path, "task", "red", task)
        for rel, text in WORK[task]:
            write(path, rel, text)
        cli(path, "task", "green", task)
    fixture.prompts = prompts
    return fixture


def fixtures(review, build=None, acceptance=None):
    return dict(FIXTURES, plan=lambda path, prompt: plan_fixture(path, prompt, PLAN),
                acceptance=acceptance or acceptance_fixture(), build=build or builder(), review=review)


def rewriter(text="grep -q 10 cart/limit.txt && test -s cart/limit.txt\n", change=True):
    """The acceptance agent: its normal work at Build; at "Write the test again" it writes ac01.sh again."""
    base, prompts = acceptance_fixture(), []

    def fixture(path, prompt):
        if "Your work: write again " not in prompt:
            return base(path, prompt)
        prompts.append(prompt)
        if change:
            write(path, "tests/acceptance/ac01.sh", reported_body(path, text))
    fixture.prompts = prompts
    return fixture


def git(path, *args):
    out = subprocess.run(["git", "-C", path] + list(args), capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


class Review(object):
    kind = None

    def setUp(self):
        self.base, self.path = make_sample(self.kind)

    def tearDown(self):
        remove(self.base)

    def shows(self, t):
        return [e[1] for e in t if e[0] == "show"]

    def asks(self, t):
        """The questions of the run, without approval 3 at the end (test_finish.py has it)."""
        return [(e[1], e[2]) for e in t if e[0] == "ask" and e[1] != "approval-3"]

    def log(self):
        """The commit titles of git log, the last first: Finish makes no commit of its own."""
        return git_log(self.path)

    def box(self, t, title, which=-1):
        found = [s[s.index(title):] for s in self.shows(t) if title in s]
        return found[which][:found[which].index("\n━━━━━━") + 7]

    def questions(self):
        """The text of each question after the two approvals, in order, without approval 3."""
        return [q for q in self._questions[2:] if not q.startswith("Approve the result of ")]

    def play(self, review, answers, build=None, acceptance=None):
        self._questions = []
        return play(self.path, fixtures(review, build, acceptance), TO_REVIEW + list(answers) + [("approval-3", 1)],
                    request=REQUEST, questions=self._questions)

    def review_json(self):
        with open(os.path.join(self.path, ".temper", "specs", SLUG, "review.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_review_json(self):
        review = reviewer()
        t = self.play(review, [])
        self.assertEqual([e[1] for e in t if e[0] == "agent"][-1], "review")
        self.assertEqual(t[-1], ("done",))
        self.assertEqual([a for a, _ in self.asks(t)], ["approval-1", "approval-2"])
        self.assertEqual(self._questions[-1][:22], "Approve the result of ")
        shows = self.shows(t)
        self.assertIn("━━ Temper · Build · done ━━", shows[shows.index(REVIEW_LINE) - 1])
        prompt = review.prompts[0]
        spec = os.path.join(self.path, ".temper", "specs", SLUG)
        self.assertEqual(prompt_list(prompt, "The changed files"), CHANGED)
        self.assertEqual(prompt_list(prompt, "The criteria"), ["AC-01 (unit test)", "AC-02 (unit test)"])
        for part in ("The approved intent: %s" % os.path.join(spec, "intent.md"),
                     "The approved plan: %s" % os.path.join(spec, "plan.md"),
                     "Write the file %s." % os.path.join(spec, "review.json"),
                     "Read these packs, and obey their rules for the Review stage: "):
            self.assertIn(part, prompt)
        box = self.box(t, "━━ Temper · Review · done ━━")
        for part in (" Stage 4 of 6      agent: review (opus) ",
                     " Made      review.json: 5 files read, 2 criteria, 0 findings\n",
                     " Checks    [pass] Review read each changed file\n"
                     "           [pass] each criterion and the scope have a Review entry\n"
                     "           [pass] no open finding that blocks (critical, high)\n",
                     " Criteria  AC-01, AC-02: implemented, and the test proves it\n",
                     " Findings  none\n",
                     " Next      Check: the CLI runs your commands, no model\n"):
            self.assertIn(part, box)
        self.assertTrue(all(len(line) <= 74 for line in box.splitlines()), box)
        review_show = [s for s in self.shows(t) if "━━ Temper · Review · done ━━" in s][-1]
        self.assertTrue(review_show.endswith("\n━━━━━━\nTemper · Check · the CLI runs your commands, no model · "
                                             "started"), review_show)
        self.assertEqual(self.log(), TITLES)

    def test_review_form_fails_then_passes(self):
        partial = lambda prompt: dict(clean_review(prompt), files_read=["cart/limit.txt"])  # noqa: E731
        review = reviewer(lambda prompt: {"files_read": []}, partial)
        t = self.play(review, [("agent-failed", "Try again")])
        self.assertEqual(t[-1], ("done",))
        self.assertIn(("agent-done", "review", 1), t)
        self.assertIn(("ask", "agent-failed", ["Try again", "Check my changed files", "Stop"]), t)
        self.assertIn("- review.json has no list criteria", review.prompts[1])
        self.assertIn("- files_read does not name these changed files: cart/error.txt, tests/acceptance/ac01.sh",
                      review.prompts[2])
        self.assertEqual(len(review.prompts), 3)

    def test_findings_first(self):
        proves = lambda prompt: dict(clean_review(prompt, findings=[LIMIT]), criteria=[  # noqa: E731
            {"id": "AC-01", "implemented": True, "test_proves_it": True, "reason": "ok"},
            {"id": "AC-02", "implemented": True, "test_proves_it": False, "reason": "the test mocks the cart"}])
        build = builder()
        t = self.play(reviewer(proves), [("findings", 4)], build=build)
        self.assertEqual(self.asks(t)[-1], ("findings", ["Write the test again"] + OPTIONS))
        question = self.questions()[-1]
        self.assertTrue(question.startswith(  # on its acceptance test (a real run, 2026-12-07)
            "Review found 2 findings that block:\n"
            "  #1 [high]  tests/acceptance/ac02.sh   the test mocks the cart (AC-02:\n      the test proves it: no)\n"
            "  #2 [high, confirmed]  cart/limit.txt:1   the limit is not checked for\n      admin users"), question)
        self.assertNotIn("━━", question)  # the summary came alone before the question
        box = self.box(t, "━━ Temper · Review · done ━━")
        self.assertIn("[fail] no open finding that blocks (critical, high)", box)
        self.assertIn(" Criteria  AC-01: implemented, and the test proves it\n"
                      "           AC-02: implemented, but the test does not prove it\n", box)
        self.assertEqual(len(build.prompts), 3)  # the three tasks; no repair before the answer
        self.assertEqual(self.log(), TITLES)
        self.assertIn("Temper stopped.", self.shows(t)[-1])

    def test_repair(self):
        build = builder(repairs=[[("cart/limit.txt", "10, for each user\n")]])
        review = reviewer([LIMIT])
        t = self.play(review, [], build=build)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual([a for a, _ in self.asks(t)], ["approval-1", "approval-2"])  # repair 1 starts by rule
        title = "fix(%s): repair of: the limit is not checked…" % SLUG
        self.assertEqual(self.log(), [title] + TITLES)
        self.assertEqual(git(self.path, "log", "-1", "--format=%B", "HEAD"),
                         title + "\n\nThe findings of the review that this commit repairs:\n"
                         "- #1 [high] cart/limit.txt:1: the limit is not checked for admin users\n\n"
                         "Made-with: Temper " + VERSION + "\nTemper-Run: " + run_id(git(self.path, "log", "-1", "--format=%B", "HEAD")))
        self.assertEqual(git(self.path, "show", "--name-only", "--format=", "HEAD"), "cart/limit.txt")
        repair = build.prompts[-1]
        self.assertIn("#1 [high, confirmed]  cart/limit.txt:1   the limit is not checked for admin users", repair)
        self.assertIn("Do not run task red or task green.", repair)
        self.assertIn("Do not change these files: tests/acceptance/ac01.sh, tests/acceptance/ac02.sh "
                      "(acceptance tests).", repair)
        again = review.prompts[1]
        self.assertEqual(prompt_list(again, "The changed files"), ["cart/limit.txt"])
        self.assertIn("  #1 [high, confirmed]  cart/limit.txt:1   the limit is not checked for admin users (open)", again)
        self.assertEqual(prompt_list(again, "Answer each of these kept findings"), ["#1"])
        starts = [line for s in self.shows(t) for line in s.splitlines() if line.startswith("Temper · Review")]
        self.assertEqual([re.sub(r" · started( \d\d:\d\d)?$", "", s) for s in starts], [
            REVIEW_LINE[:-len(" · started")], AUTO,
            "Temper · Review · repair 1 · agent: build (sonnet)",
            "Temper · Review · checks after repair 1: acceptance test ac01.sh, acceptance test ac02.sh, the test command",
            "Temper · Review · after repair 1 · agent: review (opus)"])
        sha = git(self.path, "rev-parse", "--short", "HEAD")
        box = " ".join(self.box(t, "━━ Temper · Review · done ━━").split())
        self.assertIn("#1 [high, confirmed] cart/limit.txt:1 the limit is not checked for admin users: repaired in repair 1", box)
        self.assertIn("Repairs repair 1 (%s, 1 file): #1 " % sha, box)
        with open(os.path.join(self.path, ".temper", "specs", SLUG, "report.md"), encoding="utf-8") as f:
            report = f.read()
        self.assertIn("- Review, repair 1 (%s, 1 file): #1 [high, confirmed] cart/limit.txt:1 the limit is not checked "
                      "for admin users\n" % sha, report)
        self.assertIn("- verify: 1 start to prove the blocking findings\n", report)
        self.assertIn("- %s fix(%s): repair of: the limit is not checked…\n" % (sha, SLUG), report)
        self.assertEqual(self.review_json()["answers"], [{"number": 1, "still_open": False}])

    def test_the_first_repair_starts_with_no_question(self):
        """Each open finding can be repaired: repair 1 starts by rule, with no question findings; Review then finds
        nothing and the run goes on. A finding on an acceptance test file: the question comes first."""
        build = builder(repairs=[[("cart/limit.txt", "10, for each user\n")]])
        review = reviewer([LIMIT])
        t = self.play(review, [], build=build)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual([a for a, _ in self.asks(t)], ["approval-1", "approval-2"])
        self.assertNotIn("findings", [e[1] for e in t if e[0] == "ask"])
        lines = [line for s in self.shows(t) for line in s.splitlines()]
        self.assertIn(AUTO, lines)
        self.assertLess(lines.index(AUTO), lines.index("Temper · Review · repair 1 · agent: build (sonnet) · started"))
        self.assertRegex(build.prompts[-1], r"(?m)^Your repair: repair 1 ")
        self.assertEqual(len(review.prompts), 2)
        self.assertEqual(self.log(), ["fix(%s): repair of: the limit is not checked…" % SLUG] + TITLES)
        self.tearDown()
        self.setUp()
        build = builder()
        t = self.play(reviewer([LOCKED]), [("findings", 3)], build=build)
        self.assertEqual(self.asks(t)[2], ("findings", [WRITE, "Accept a finding", "Stop"]))
        self.assertNotIn(AUTO, " ".join(self.shows(t)))
        self.assertEqual(len(build.prompts), 3)  # the three tasks; no repair before the answer

    def test_repair_names_finding(self):
        """A finding that is still open after a repair: the same question, and it says what was tried."""
        build = builder(repairs=[[("cart/limit.txt", "10, for each user\n")]])
        still = lambda prompt: clean_review(prompt, answers=[{"number": 1, "still_open": True,  # noqa: E731
                                                              "reason": "admin users still skip the check"}])
        t = self.play(reviewer([LIMIT], still), [("findings", 4)], build=build)
        self.assertEqual(self.asks(t)[2:], [("findings", AFTER_RULE)])  # repair 1 started by rule, with no question
        self.assertIn(AUTO, " ".join(self.shows(t)))
        sha = git(self.path, "rev-parse", "--short", "HEAD")
        question = self.questions()[-1]
        self.assertTrue(question.startswith(
            "Review found 1 finding that blocks:\n"
            "  #1 [high, confirmed]  cart/limit.txt:1   the limit is not checked for\n      admin users\n"
            "Tried: repair 1 (%s, 1 file, for #1). Still open: #1.\n"
            "Review: #1 is still open: admin users still skip the check" % sha), question)

    def test_two_repairs_that_leave_a_finding_open(self):
        """The reason of Review goes to the next repair; after 2 repairs
        that left a finding open, Repair is not offered for it."""
        build = builder(repairs=[[("cart/limit.txt", "10, for each user\n")], [("cart/limit.txt", "10, all\n")]])
        still = lambda prompt: clean_review(prompt, answers=[{"number": 1, "still_open": True,  # noqa: E731
                                                              "reason": "admin users still skip the check"}])
        t = self.play(reviewer([LIMIT], still, still), [("findings", 1), ("findings", 1),
                                                        ("findings", "admins have no limit")], build=build)
        self.assertEqual(self.asks(t)[2:4], [("findings", AFTER_RULE), ("findings", ["Accept a finding", "Change the plan", "Stop"])])
        self.assertIn(AUTO, " ".join(self.shows(t)))
        self.assertIn("  Review after repair 1: still open: admin users still skip the check", build.prompts[-1])
        self.assertIn("A change that does not do what a finding asks is not a repair", build.prompts[-1])
        self.assertIn("#1: 2 repairs left it open. Repair is not offered for it again.", self.questions()[1])
        self.assertEqual(t[-1], ("done",))

    def test_accept(self):
        """After repair 1 by rule left both findings open: accept each, with a reason."""
        build = builder(repairs=[[("cart/limit.txt", "10, for each user\n")]])
        t = self.play(reviewer([LIMIT, ERROR], keep_open(1, 2)), [
            ("findings", 2), ("findings", 2), ("findings", "the item name comes in a later change"),
            ("findings", 2), ("findings", "admins have no limit, it's \"by design\"")], build=build)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual([a for a, _ in self.asks(t)].count("findings"), 5)
        self.assertEqual(self.asks(t)[-5:], [
            ("findings", AFTER_RULE), ("findings", ["#1 [high] cart/limit.txt:1", "#2 [high] cart/error.txt:1"]),
            ("findings", None), ("findings", AFTER_RULE), ("findings", None)])
        self.assertEqual(self.questions()[-3], "Why do you accept #2? Type the reason.\n"
                                               "  #2 [high, confirmed]  cart/error.txt:1   the error does not name the\n      item"
                                               + BACK_LINE)
        self.assertTrue(self.questions()[-2].startswith("Review found 1 finding that blocks:\n  #1 [high, confirmed]"))
        self.assertEqual(self.questions()[-1], "Why do you accept #1? Type the reason.\n"
                                               "  #1 [high, confirmed]  cart/limit.txt:1   the limit is not checked for\n"
                                               "      admin users" + BACK_LINE)
        box = " ".join(self.box(t, "━━ Temper · Review · done ━━").split())
        self.assertIn("[pass] no open finding that blocks (critical, high)", box)
        self.assertIn("#2 [high, confirmed] cart/error.txt:1 the error does not name the item: accepted by you: the item "
                      "name comes in a later change", box)
        self.assertIn('accepted by you: admins have no limit, it\'s "by design"', box)
        self.assertEqual(self.log(), ["fix(%s): repair of 2 review findings" % SLUG] + TITLES)

    def test_accept_by_number(self):
        six = [high("cart/limit.txt", n, "claim %d" % n) for n in range(1, 7)]
        build = builder(repairs=[[("cart/limit.txt", "10, for each user\n")]])
        t = self.play(reviewer(six, keep_open(*range(1, 7))), [
            ("findings", 2), ("findings", "#4"), ("findings", "known"), ("findings", 2), ("findings", "#9"),
            ("findings", "4"), ("findings", "3"), ("findings", "known too"), ("findings", 4)], build=build)
        self.assertIn(AUTO, " ".join(self.shows(t)))  # the question comes after repair 1
        self.assertEqual(self.questions()[1], "Type the number of the finding to accept, for example #2.\n"
                                              + "\n".join("  #%d [high, confirmed]  cart/limit.txt:%d   claim %d" % (n, n, n)
                                                          for n in range(1, 7)) + BACK_LINE)
        self.assertIn(("refused", "No open finding has the number 9. The question waits."), t)
        self.assertIn(("refused", "Finding 4 is accepted already. The question waits."), t)
        self.assertIn("Review found 5 findings that block:", self.questions()[3])
        self.assertIn("Review found 4 findings that block:", self.questions()[-1])
        self.assertEqual(self.asks(t)[-1], ("findings", AFTER_RULE))
        self.assertNotIn("#4 [high]", self.questions()[3])

    def test_low_finding(self):
        """Only a finding below the blocking level: repair 1 by rule, then Repair / Go on / Stop if it is still open;
        Go on leaves it open."""
        build = builder(repairs=[[("cart/limit.txt", "10, for each user\n")]])
        t = self.play(reviewer([LOW], keep_open(1)), [("findings", 2)], build=build)
        self.assertEqual(t[-1], ("done",))
        self.assertIn(AUTO, " ".join(self.shows(t)))
        self.assertEqual([a for a, _ in self.asks(t)].count("findings"), 1)
        self.assertEqual(self.asks(t)[-1], ("findings", ["Repair these findings", "Go on", "Stop"]))
        self.assertTrue(self.questions()[-1].startswith(
            "Review found 1 finding below the blocking level (critical, high). It does\n    not block:\n"
            "  #1 [low]  cart/limit.txt:1   the name is not clear"), self.questions()[-1])
        box = " ".join(self.box(t, "━━ Temper · Review · done ━━").split())
        self.assertIn("Findings #1 [low] cart/limit.txt:1 the name is not clear: open, below the blocking level "
                      "(you chose Go on)", box)
        self.assertEqual(self.log(), ["fix(%s): repair of: the name is not clear" % SLUG] + TITLES)

    def test_repair_takes_low_findings(self):
        build = builder(repairs=[[("cart/limit.txt", "10, for each user\n")]])
        review = reviewer([LIMIT, dict(LOW, claim="the name is not clear.")])
        t = self.play(review, [], build=build)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual([a for a, _ in self.asks(t)], ["approval-1", "approval-2"])
        self.assertIn(AUTO, " ".join(self.shows(t)))
        self.assertIn("  #2 [low]  cart/limit.txt:1   the name is not clear", build.prompts[-1])
        self.assertEqual(prompt_list(review.prompts[1], "Answer each of these kept findings"), ["#1", "#2"])
        box = " ".join(self.box(t, "━━ Temper · Review · done ━━").split())
        self.assertIn("the name is not clear: repaired in repair 1", box)
        self.assertIn("1 file): #1, #2 ", box)
        self.assertNotIn(".:", box)

    def test_acceptance_files_named_to_review(self):
        review = reviewer()
        self.play(review, [])
        self.assertIn("The acceptance tests: tests/acceptance/ac01.sh, tests/acceptance/ac02.sh. The acceptance agent "
                      "wrote them from the intent, and no task may change them. An overlap with the "
                      "tests of the tasks is expected: it is not a finding. A finding may not ask to change or remove "
                      "them. A test of theirs that proves nothing is still a finding.", review.prompts[0])

    def test_finding_on_an_acceptance_file(self):
        locked = high("tests/acceptance/ac01.sh", 1, "the test repeats the test of T1")
        t = self.play(reviewer([locked]), [("findings", 2), ("findings", "the overlap is by design")])
        self.assertEqual(self.asks(t)[2], ("findings", [WRITE, "Accept a finding", "Stop"]))
        self.assertIn("#1 is on an acceptance test file: a repair may not change it.", self.questions()[0])
        self.assertEqual(t[-1], ("done",))

    def test_write_the_test_again(self):
        """A finding on an acceptance test: the acceptance agent writes that file again.
        The CLI commits it as a repair, runs the tests, and Review reads it."""
        acceptance, review = rewriter(), reviewer([LOCKED])
        t = self.play(review, [("findings", 1)], acceptance=acceptance)
        self.assertEqual(len(acceptance.prompts), 1)
        prompt = acceptance.prompts[0]
        self.assertIn("Your work: write again tests/acceptance/ac01.sh.", prompt)
        self.assertIn("#1 [high, confirmed]  tests/acceptance/ac01.sh:1   the test reads git status", prompt)
        self.assertIn("The criteria of tests/acceptance/ac01.sh: AC-01.", prompt)
        self.assertIn("never mock a type of the project, for example mock(SomeProvider.class)", prompt)
        self.assertIn("Temper · Review · repair 1 · the acceptance test again · agent: acceptance (sonnet) · started",
                      self.shows(t))
        self.assertEqual(git(self.path, "show", "--name-only", "--format=", "HEAD"), "tests/acceptance/ac01.sh")
        self.assertTrue(self.log()[0].startswith("fix(%s): repair of: the test reads git status" % SLUG), self.log())
        self.assertIn("This is the review after repair 1.", review.prompts[1])
        self.assertIn("The changed files: tests/acceptance/ac01.sh.", review.prompts[1])
        # the line that no task may change the acceptance tests misled the review of a real run (2026-12-22): the
        # prompt says that this repair was the acceptance agent, which may change them
        self.assertIn("Repair 1 was Write the test again: the acceptance agent wrote tests/acceptance/ac01.sh again. "
                      "This repair may change it. Judge whether the new test repairs each finding of it.",
                      " ".join(review.prompts[1].split()))
        box = " ".join(self.box(t, "━━ Temper · Review · done ━━").split())
        self.assertIn("so it fails after the commit: repaired in repair 1", box)
        self.assertIn("repair 1 (", box)
        self.assertEqual(t[-1], ("done",))

    def test_one_accept_covers_the_effects(self):
        """A failed acceptance test that comes from a finding on that file: no Repair for it, and the Accept of the
        finding accepts it too."""
        locked = high("tests/acceptance/ac02.sh", 1, "the test checks the wrong file")
        build = builder(repairs=[[("cart/error.txt", "no\n")]])
        keep = lambda prompt: clean_review(prompt, answers=[{"number": 1, "still_open": False},
                                                            {"number": 2, "still_open": True,
                                                             "reason": "the file is the same"}])
        t = self.play(reviewer([LIMIT, locked], keep), [("findings", 2), ("findings", 2), ("findings", 1),
                                                        ("findings", "the test is wrong, I fix it later")],
                      build=build)
        question = self.questions()[1]
        self.assertRegex(question, r"#3(, #\d+)? comes? from #2: a repair does not take")
        self.assertEqual(self.asks(t)[3], ("findings", [WRITE, "Accept a finding", "Stop"]))
        with open(os.path.join(self.path, ".temper", "specs", SLUG, "report.md"), encoding="utf-8") as f:
            report = f.read()
        self.assertIn("the effect of #2: the test is wrong, I fix it later", " ".join(report.split()))
        self.assertEqual(t[-1], ("done",))

    def test_a_rewritten_test_that_fails_goes_to_a_repair_of_the_code(self):
        """A real run (2026-12-16): the new test failed as it must, because the code was not repaired yet. Temper
        sent that failure back to the acceptance agent, which may change only the test, refused its "no change", and
        started it again. Now the failure goes to Review, then the question advises the repair of the code."""
        acceptance = rewriter(text="grep -q 'each user' cart/limit.txt\n")
        build = builder(repairs=[[], [("cart/limit.txt", "10, for each user\n")]])  # repair 2 repairs the code
        t = self.play(reviewer([LOCKED]), [("findings", 1), ("findings", 1)], acceptance=acceptance, build=build)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual(len(acceptance.prompts), 1)  # no start again by rule
        self.assertNotIn("again: the tests failed after it · agent: acceptance", " ".join(self.shows(t)))
        first, second = [" ".join(q.split()) for q in self.questions()[:2]]
        self.assertIn("What to do: 1. Write the test again. The new test can fail until the code is repaired: that "
                      "is right. 2. Then Repair these findings.", first)
        self.assertIn("The new test fails because the code is not repaired yet (#1 is open). What to do: Repair these "
                      "findings.",
                      second)
        self.assertEqual(self.asks(t)[3][1][0], "Repair these findings")

    def test_a_finding_that_stays_open_after_its_rewrite_goes_to_the_build_agent(self):
        """A real run (2026-12-16): Write the test again did the test half of a finding, and Review kept it open for
        its code half. Temper offered Write the test again for it once more, with nothing left in the test. Now the
        finding is not locked after its rewrite: Repair takes it, and the advice does not offer the rewrite again."""
        acceptance = rewriter()
        build = builder(repairs=[[], [("cart/limit.txt", "10, for each user\n")]])
        keep = lambda prompt: clean_review(prompt, answers=[  # noqa: E731
            {"number": 1, "still_open": True, "reason": "the code half is not done"}])
        review = reviewer([LOCKED], keep)
        t = self.play(review, [("findings", 1), ("findings", 1)], acceptance=acceptance, build=build)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual(len(acceptance.prompts), 1)
        # a real run (2026-12-22): a later review judged a kept finding against the diff of the last repair only, and
        # said that its rewritten test did not change
        self.assertIn("#1: an earlier repair of this run changed its file tests/acceptance/ac01.sh (repair 1). Judge "
                      "it against the file as it is now.", " ".join(review.prompts[2].split()))
        second = " ".join(self.questions()[1].split())
        self.assertNotIn("is on an acceptance test file", second)
        self.assertNotIn("Write the test again", second)
        self.assertIn("What to do: Repair these findings.", second)
        self.assertIn("#1: its acceptance test was written again. Repair the code that it names, not the test.",
                      build.prompts[-1])

    def test_write_again_must_change_the_test(self):
        acceptance = rewriter(change=False)
        t = self.play(reviewer([LOCKED]), [("findings", 1), ("agent-failed", "Stop")], acceptance=acceptance)
        self.assertEqual(len(acceptance.prompts), 2)
        self.assertIn("tests/acceptance/ac01.sh did not change", acceptance.prompts[1])
        self.assertIn("The acceptance agent failed two times", self._questions[-1])

    def test_back_to_the_findings_after_a_failed_rewrite(self):
        """A real run (2026-12-15): Write the test again failed two times, and agent-failed offered only Try again
        and Stop, with the refused files left in the work tree. Back to the findings puts the tree back as before
        the agent and asks the findings again, with the line Tried."""
        base, prompts = acceptance_fixture(), []

        def acceptance(path, prompt):
            if "Your work: write again " not in prompt:
                return base(path, prompt)
            prompts.append(prompt)
            write(path, "tests/acceptance/ac01.sh", "test -s cart/limit.txt\n")
            write(path, "cart/note.txt", "a file that the rewrite may not make\n")
        t = self.play(reviewer([LOCKED]), [("findings", 1), ("agent-failed", "Back to the findings"),
                                           ("findings", "Accept a finding"), ("findings", "the test is right")],
                      acceptance=acceptance)
        self.assertEqual(len(prompts), 2)
        self.assertIn(("ask", "agent-failed", ["Try again", "Back to the findings", "Check my changed files",
                                               "Stop"]), t)
        question = " ".join(self.questions()[-2].split())
        self.assertIn("Tried: repair 1 (no commit, 0 files, for #1): write again tests/acceptance/ac01.sh. The "
                      "acceptance agent failed two times. Temper put back the files that it changed.", question)
        self.assertFalse(os.path.exists(os.path.join(self.path, "cart", "note.txt")))
        self.assertEqual(git(self.path, "status", "--porcelain", "--", "cart", "tests"), "")
        self.assertEqual(t[-1], ("done",))

    def test_a_reason_that_names_an_option_is_refused(self):
        build = builder(repairs=[[("cart/limit.txt", "10, for each user\n")]])
        t = self.play(reviewer([LIMIT], keep_open(1)), [("findings", 2), ("findings", "Accept a finding"),
                                                       ("findings", "admins have no limit")], build=build)
        self.assertEqual(self.asks(t)[2], ("findings", AFTER_RULE))  # the question after repair 1 by rule
        self.assertIn(("refused", "Temper: type why you accept #1, not the name of an option. The question waits."),
                      t)
        self.assertEqual(t[-1], ("done",))

    def test_repair_takes_only_the_findings_it_can_change(self):
        locked = high("tests/acceptance/ac01.sh", 1, "the test repeats the test of T1")
        build = builder(repairs=[[("cart/limit.txt", "10, for each user\n")]])
        self.play(reviewer([LIMIT, locked]), [("findings", 2)], build=build)
        self.assertIn("  #1 [high, confirmed]  cart/limit.txt:1   the limit is not checked for admin users", build.prompts[-1])
        self.assertNotIn("#2 [high]", build.prompts[-1])
        self.assertNotIn("#2", git(self.path, "log", "-1", "--format=%B", "HEAD"))

    def test_a_repair_agent_that_stops_gives_its_reason(self):
        """The reason of a repair that changed no file is in the question."""
        base, prompts = builder(), []

        def build(path, prompt):
            if "Your repair: repair 1 " not in prompt:
                return base(path, prompt)
            prompts.append(prompt)
            out = cli(path, "task", "stop", "R1", stdin="#1 needs a change to an acceptance test.\nI changed nothing.")
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        t = self.play(reviewer([LIMIT]), [("findings", 3)], build=build)
        self.assertIn(AUTO, " ".join(self.shows(t)))
        self.assertIn("task stop R1", prompts[0])
        self.assertEqual(self.asks(t)[2], ("findings", ["Accept a finding", "Change the plan", "Stop"]))
        question = self.questions()[0]
        self.assertIn("Repair 1 changed no file: the build agent could not repair #1.\n"
                      "The agent: #1 needs a change to an acceptance test.\nThe agent: I changed nothing.", question)

    def test_a_repair_that_names_a_wrong_acceptance_test_offers_write_the_test_again(self):
        """A real run (2026-12-21): a build check failed because of lines in an acceptance test. Two repairs stopped
        with "this is in an acceptance test", and the menu had no Write the test again. Now the repair declares the
        test with `task wrong R<n> <path>`, and the menu routes the reason to the acceptance agent."""
        base, rewrites, why = builder(), [], "the guard of the repository forbids printf | grep -q in this test"

        def build(path, prompt):
            if "Your repair: repair 1 " not in prompt:
                return base(path, prompt)
            self.assertIn("task wrong R1", prompt)
            out = cli(path, "task", "wrong", "R1", "tests/acceptance/ac01.sh", stdin=why)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        accept = acceptance_fixture()

        def acceptance(path, prompt):
            if "Your work: write again " not in prompt:
                return accept(path, prompt)
            rewrites.append(prompt)
            with open(os.path.join(path, "tests", "acceptance", "ac01.sh"), encoding="utf-8") as f:
                text = f.read()
            write(path, "tests/acceptance/ac01.sh", text + "# written again without the forbidden form\n")
        t = self.play(reviewer([LIMIT]), [("findings", WRITE)], build=build,
                      acceptance=acceptance)
        self.assertIn(WRITE, self.asks(t)[2][1], self.asks(t))
        self.assertNotIn("Repair these findings", self.asks(t)[2][1])
        self.assertTrue(rewrites)
        self.assertIn("write again tests/acceptance/ac01.sh", rewrites[0])
        self.assertIn(why, rewrites[0])

    def test_a_wrong_test_with_a_finding_that_has_no_file(self):
        """A real run (2026-12-21): a finding with no file (checked by hand) and `task wrong R1` crashed the findings
        question: sorted() got None and a path."""
        base = builder()

        def build(path, prompt):
            if "Your repair: repair 1 " not in prompt:
                return base(path, prompt)
            out = cli(path, "task", "wrong", "R1", "tests/acceptance/ac01.sh", stdin="the test requires this event")
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        def by_hand(prompt):  # a criterion that is not implemented: Temper adds its finding with no file
            data = clean_review(prompt, findings=[LIMIT, LOCKED])
            data["criteria"][0].update(implemented=False, reason="the build uses the draft schema")
            return data
        t = self.play(reviewer(by_hand), [("findings", "Repair these findings"), ("findings", "Stop")],
                      build=build)
        self.assertIn(WRITE, self.asks(t)[3][1], self.asks(t))
        self.assertEqual(t[-1], ("done",))

    def test_a_wrong_test_names_its_findings(self):
        """0.2.0 FG repair: a real run had 7 findings, and one `task wrong` sent all 7 to Write the test again. Now
        `task wrong R1 <path> #1` ties only #1 to the test, so Repair stays possible for #2. An unknown number is
        refused."""
        base, prompts = builder(), []

        def build(path, prompt):
            if "Your repair: repair 1 " not in prompt:
                return base(path, prompt)
            prompts.append(prompt)
            out = cli(path, "task", "wrong", "R1", "tests/acceptance/ac01.sh", "#9", stdin="the test is wrong")
            self.assertEqual(out.returncode, 2, out.stdout + out.stderr)
            self.assertIn("#9 is not a finding of repair 1", out.stdout + out.stderr)
            out = cli(path, "task", "wrong", "R1", "tests/acceptance/ac01.sh", "#1", stdin="the test is wrong")
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        t = self.play(reviewer([LIMIT, ERROR]), [("findings", "Stop")], build=build)
        self.assertIn("task wrong R1 <path of the test> #<number>", prompts[0])
        options = self.asks(t)[2][1]
        self.assertIn(WRITE, options, self.asks(t))
        self.assertIn("Repair these findings", options, self.asks(t))

    def test_a_long_reason_ends_with_a_mark_and_a_file(self):
        """A real run (2026-12-15): the line "The agent:" stopped in the middle of a path, with no mark."""
        words = ("#1 needs a change to the acceptance test src/test/java/com/example/cart/discount/"
                 "CartDiscountRuleCheckIT.java because the class name breaks the rule of the record. ")
        reason = (words * 4)[:400]

        def build(path, prompt):
            if "Your repair: repair 1 " not in prompt:
                return builder()(path, prompt)
            self.assertEqual(cli(path, "task", "stop", "R1", stdin=reason).returncode, 0)
        self.play(reviewer([LIMIT]), [("findings", 3)], build=build)
        question = self.questions()[0]  # the question wraps its lines: compare the words
        begin = question.index("The agent: ") + len("The agent: ")
        line = " ".join(question[begin:question.index(")", begin) + 1].split())
        shown, mark, rest = line.partition("… (the full text: ")
        self.assertTrue(mark, question)
        self.assertTrue(reason.startswith(shown) and reason[len(shown)] == " ", line)
        rel = rest.rstrip(")")
        self.assertEqual(rel, ".temper/reasons/stop-R1-1.txt")
        with open(os.path.join(self.path, rel), encoding="utf-8") as f:
            self.assertEqual(f.read(), reason.strip() + "\n")

    def test_a_repair_that_changes_no_file(self):
        review = reviewer([LIMIT])
        t = self.play(review, [("findings", 1), ("findings", "it is not a fault")])
        self.assertEqual(len(review.prompts), 1)
        self.assertIn(AUTO, " ".join(self.shows(t)))
        self.assertEqual(self.asks(t)[2:], [("findings", ["Accept a finding", "Change the plan", "Stop"]), ("findings", None)])
        question = self.questions()[0]
        self.assertIn("Repair 1 changed no file: the build agent could not repair #1.", question)
        self.assertNotIn("Tried:", question)
        self.assertEqual(t[-1], ("done",))

    def test_a_repair_that_changes_the_design_asks_first(self):
        """A real run (2026-12-16): a repair of a medium finding added a flag, a config key and a test class, with no
        approval. A repair that declares `changed` is not committed: the person keeps it here."""
        build = builder(repairs=[[("cart/limit.txt", "10, for each user\n"), ("cart/flag.txt", "on\n")]])
        build.design, build.design_reason = "changed", "a new flag cart/flag.txt turns the check on"
        t = self.play(reviewer([LIMIT]), [("repair-design", 2)], build=build)
        self.assertEqual(t[-1], ("done",))
        self.assertIn("repair design same", build.prompts[-1])
        self.assertIn(("repair-design", ["Change the plan", "Keep this repair", "Undo the repair", "Stop"]),
                      self.asks(t))
        question = " ".join(self.questions()[0].split())
        self.assertIn("Repair 1 of #1 changes the design. Temper did not commit it. The build agent says: a new flag "
                      "cart/flag.txt turns the check on The changed files: cart/flag.txt, cart/limit.txt.", question)
        self.assertEqual(self.log()[0], "fix(%s): repair of: the limit is not checked…" % SLUG)
        box = " ".join(self.box(t, "━━ Temper · Review · done ━━").split())
        self.assertIn("#1; it changed the design: you kept it", box)
        shows = self.shows(t)
        self.assertEqual(len([s for s in shows if "checks after repair 1" in s]), 1)  # after the answer only

    def test_undo_a_repair_that_changes_the_design(self):
        """No declaration two times: agent-failed offers I decide the design (no agent). Undo the repair puts the
        files back, and the finding stays open."""
        build = builder(repairs=[[("cart/flag.txt", "on\n")], [("cart/flag.txt", "on\n")]])
        build.design = None
        t = self.play(reviewer([LIMIT]), [("agent-failed", 2), ("repair-design", 3), ("findings", 2),
                                          ("findings", "a flag is not the way")], build=build)
        self.assertEqual(t[-1], ("done",))
        failed = [o for a, o in self.asks(t) if a == "agent-failed"][0]
        self.assertEqual(failed, ["Try again", "I decide the design", "Check my changed files", "Stop"])
        self.assertIn("the repair has no declaration of its design", self.questions()[0])
        self.assertIn("The build agent did not declare if the repair changes the design.", self.questions()[1])
        self.assertFalse(os.path.exists(os.path.join(self.path, "cart", "flag.txt")))
        self.assertIn("Repair 1 changed the design, and you chose Undo the repair: its files are as they were before "
                      "it. #1 is open.", " ".join(self.questions()[2].split()))
        self.assertEqual(self.log(), TITLES)
        self.assertFalse([s for s in self.shows(t) if "checks after repair 1" in s])  # no command ran before the answer

    def test_tests_after_a_repair(self):
        """The repair breaks the tests of the project: one more start by rule repairs it, with no question; Check
        does not run the test command again on that commit."""
        write(self.path, ".claude/temper.config.yaml", "check.commands:\n  test: test ! -f cart/broken.txt\n")
        git(self.path, "add", ".claude/temper.config.yaml")
        git(self.path, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "config")
        prompts, base = [], builder()

        def build(path, prompt):
            if not prompt.startswith("Temper run") or "Your repair: repair 1 " not in prompt:
                return base(path, prompt)
            prompts.append(prompt)
            if len(prompts) == 1:
                write(path, "cart/limit.txt", "10, for each user\n")
                write(path, "cart/broken.txt", "x\n")
            else:
                os.remove(os.path.join(path, "cart/broken.txt"))
        t = self.play(reviewer([LIMIT]), [], build=build)
        self.assertEqual(len(prompts), 2)
        self.assertIn(AUTO, " ".join(self.shows(t)))
        self.assertIn("The CLI committed your work and ran the tests, and a step failed.", prompts[1])
        self.assertIn("Temper · Review · repair 1 · again: the tests failed after it · agent: build (sonnet) · "
                      "started", self.shows(t))
        self.assertIn("- the test command of the run failed (test ! -f cart/broken.txt)", prompts[1])
        self.assertIn("Change only what each finding names. Keep the style of the code that is there: its names, "
                      "its form and its comments.", prompts[0])
        self.assertEqual([a for a, _ in self.asks(t)], ["approval-1", "approval-2"])
        with open(os.path.join(self.path, ".temper", "ledger.jsonl"), encoding="utf-8") as f:
            runs = [json.loads(line) for line in f if line.strip()]
        self.assertEqual([r["exit"] for r in runs if r["kind"] == "repair-test"], [1, 0])
        self.assertEqual([r for r in runs if r["kind"] == "check" and r["id"] == "test"], [])
        check = [s for s in self.shows(t) if "━━ Temper · Check · done ━━" in s][-1]
        self.assertIn("(after repair 1, on this commit: not run again)", " ".join(check.split()))
        # the second attempt of one repair amends its commit: one commit, not two with the same title
        self.assertEqual(self.log()[0], "fix(%s): repair of: the limit is not checked…" % SLUG)
        self.assertNotEqual(self.log()[1], self.log()[0])

    def test_a_repair_that_goes_back_and_forth_stops(self):
        """A real run (2026-12-08): a finding fought an acceptance test, and the repairs added, removed and added
        again the same lines. The second attempt that puts a file back is seen, and Repair is not offered again."""
        write(self.path, ".claude/temper.config.yaml", "check.commands:\n  test: test ! -f cart/broken.txt\n")
        git(self.path, "add", ".claude/temper.config.yaml")
        git(self.path, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "config")
        prompts, base, before = [], builder(), {}

        def build(path, prompt):
            if not prompt.startswith("Temper run") or "Your repair: repair 1 " not in prompt:
                return base(path, prompt)
            prompts.append(prompt)
            if len(prompts) == 1:
                with open(os.path.join(path, "cart/limit.txt"), encoding="utf-8") as f:
                    before["limit"] = f.read()
                write(path, "cart/limit.txt", "10, for each user\n")
                write(path, "cart/broken.txt", "x\n")
            else:
                write(path, "cart/limit.txt", before["limit"])
                os.remove(os.path.join(path, "cart/broken.txt"))
        still = lambda prompt: clean_review(prompt, answers=[  # noqa: E731
            {"number": 1, "still_open": True, "reason": "the limit is still not checked"}])
        try:
            self.play(reviewer([LIMIT], still), [], build=build)
        except Exception:  # the question findings comes again: the scenario ends there
            pass
        self.assertEqual(len(prompts), 2)
        question = " ".join(self.questions()[-1].split())
        self.assertIn("Repair 1 went back and forth: its second attempt put back cart/broken.txt, cart/limit.txt as "
                      "it was before the repair.", question)
        self.assertNotIn("the commit of repair 1 failed", question)
        self.assertNotIn("fix(", self.log()[0])  # the repair undid itself: no commit of it is left
        self.assertNotIn("Repair these findings", self.questions()[-1].split("\n")[0])

    def test_build_check_after_repair(self):
        build = builder(repairs=[[("cart/limit.txt", "10, for each user\n"), ("tests/acceptance/ac01.sh", "false\n")]])
        t = self.play(reviewer([LIMIT]), [("findings", "Stop")], build=build)
        # The retry by rule failed too: the findings come with no second Review (a real run, 2026-12-15).
        self.assertEqual(self.asks(t)[2][0], "findings")
        self.assertEqual([e[1] for e in t if e[0] == "agent"].count("review"), 1)
        self.assertIn(AUTO, " ".join(self.shows(t)))
        question = self.questions()[-1]
        self.assertIn("The checks of Build failed after repair 1: "
                      "#2 [build check] tests/acceptance/ac01.sh the acceptance test changed after Build "
                      "#3 [build check] tests/acceptance/ac01.sh the acceptance test failed (sh "
                      "tests/acceptance/ac01.sh, exit 1) ", " ".join(question.split()))
        self.assertIn("The CLI committed your work and ran the tests, and a step failed.", build.prompts[-1])

    def test_park_on_touch_named_after_repair(self):
        write(self.path, ".claude/temper.config.yaml", 'autonomy.park-on-touch: ["cart/**"]\n')
        git(self.path, "add", ".claude/temper.config.yaml")
        git(self.path, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "config")
        build = builder(repairs=[[("cart/limit.txt", "10, for each user\n")]])
        still = lambda prompt: clean_review(prompt, answers=[{"number": 1, "still_open": True,  # noqa: E731
                                                              "reason": "no"}])
        self.play(reviewer([LIMIT], still), [("findings", 1), ("findings", 3)], build=build)
        self.assertIn("\nRepair 1 changed a path of autonomy.park-on-touch: cart/limit.txt.\nWhat to do: ",
                      self.questions()[-1])


for _kind in SAMPLES:
    _name = "Review" + _kind.capitalize()
    globals()[_name] = type(_name, (Review, unittest.TestCase), {"kind": _kind})


if __name__ == "__main__":
    unittest.main()
