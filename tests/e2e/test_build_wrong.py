"""Scenarios of Build when things go wrong, in each of the three samples."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import re
import subprocess
import unittest

from conversation import (SAMPLES, Unexpected, cli, git_log, make_sample, plan_fixture, play, remove, reported,
                          reported_body, write)
from test_build_run import AC01, AC02, PLAN, TITLES, WORK, acceptance_fixture
from test_start_run import FIXTURES, REQUEST, SLUG

TO_BUILD = [("approval-1", 1), ("approval-2", 2)]
G1, G2 = "feat(%s): the limit in the cart" % SLUG, "feat(%s): the error text" % SLUG
TYPED = 'T2 must say "the limit"; it\'s $(not run).'
CHANGED = PLAN.replace("""- Does: the limit is 10.
""", """- Does: the limit is 10.

#### T4: the limit has a name
- Files: `cart/limit.txt`
- Test: `grep -q max cart/limit.txt`
- Does: the limit is named max.
""").replace("- Test: `grep -q limit cart/error.txt`", '- Test: `grep -q "the limit" cart/error.txt`')
QUESTION_B = ["Allow: add this file to group G1", "Remove the change and go on", "Change the plan", "Stop"]


def builder(script=None, work=WORK):
    """A builder that follows a script: for each task or group, a list of attempts; an attempt is a list of
    "red", "green" and (path, text). With no attempt left, a task does its normal work and a repair does
    nothing. It keeps each prompt, and the unit of each start."""
    script, starts = script or {}, []

    def fixture(path, prompt):
        unit = re.search(r"^Your (?:task|repair): (T\d+|G\d+)", prompt, re.M).group(1)
        attempts = script.get(unit, [])
        n = sum(1 for u, _ in starts if u == unit)
        starts.append((unit, prompt))
        if n < len(attempts):
            actions = attempts[n]
        else:
            actions = ["red"] + list(work.get(unit, [])) + ["green"] if unit.startswith("T") else []
        for action in actions:
            if action in ("red", "green"):
                cli(path, "task", action, unit)
            elif action[0] == "wrong":  # ("wrong", the test, the reason): the agent declares a wrong test
                out = cli(path, "task", "wrong", unit, action[1], stdin=action[2])
                assert out.returncode == 0, out.stdout
            else:
                write(path, action[0], action[1])
    fixture.starts = starts
    return fixture


def fixtures(build, plan=PLAN, accept=None):
    return dict(FIXTURES, plan=lambda path, prompt: plan_fixture(path, prompt, plan),
                acceptance=accept or acceptance_fixture(), build=build)


def git(path, *args):
    out = subprocess.run(["git", "-C", path] + list(args), capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


class BuildWrong(object):
    kind = None

    def setUp(self):
        self.base, self.path = make_sample(self.kind)

    def tearDown(self):
        remove(self.base)

    def asks(self, t):
        return [(e[1], e[2]) for e in t if e[0] == "ask"]

    def committed(self, ref):
        return sorted(git(self.path, "show", "--name-only", "--format=", ref).splitlines())

    def read(self, rel):
        with open(os.path.join(self.path, rel), encoding="utf-8") as f:
            return f.read()

    def question(self, qid):
        with open(os.path.join(self.path, ".temper", "ask.json"), encoding="utf-8") as f:
            ask = json.load(f)
        self.assertEqual(ask["id"], qid)
        return ask["question"]

    def to_question(self, build, answers=TO_BUILD, plan=PLAN):
        """Play until a question that has no answer in the list waits."""
        with self.assertRaises(Unexpected):
            play(self.path, fixtures(build, plan), answers, request=REQUEST)

    def units(self, build):
        return [u for u, _ in build.starts]

    def box(self, t, title):
        text = "\n".join(e[1] for e in t if e[0] == "show")
        begin = text.index(title)
        return text[begin:text.index("\n━━━━━━", begin) + 7]

    # The file rule

    def test_file_of_other_group(self):
        wrong = ["red", ("cart/error.txt", "more than 10\n"), ("cart/limit.txt", "10 and the limit\n"), "green"]
        build = builder({"T2": [wrong]})
        t = play(self.path, fixtures(build), TO_BUILD, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual([q for q, _ in self.asks(t)], ["approval-1", "approval-2", "approval-3", "approval-3"])
        self.assertEqual(self.units(build), ["T1", "T2", "T2", "T3"])
        again = build.starts[2][1]
        self.assertIn("Your last attempt changed a file of another group: cart/limit.txt (G1). Temper put it "
                      "back as it was at the start of the task. Do not change it.", again)
        self.assertEqual(self.read("cart/limit.txt"), "10\n")
        self.assertEqual(git_log(self.path), TITLES)
        self.assertEqual(self.committed("HEAD"), ["cart/error.txt", AC02[0]])

    def test_allow_holds(self):
        wrong = ["red", ("cart/error.txt", "more than 10\n"), ("cart/limit.txt", "10 limit\n"), "green"]
        allowed = ["red", ("cart/error.txt", "more than the limit of 10\n"), ("cart/limit.txt", "10 limit\n"),
                   "green"]
        t3 = ["red", ("cart/error.txt", "more than the limit of 10; the cart stays as it was\n"),
              ("cart/limit.txt", "10 limit, it stays\n"), "green"]
        build = builder({"T2": [wrong, wrong, allowed], "T3": [t3]})
        t = play(self.path, fixtures(build), TO_BUILD + [("file-other-group", 1)], request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual(self.asks(t)[2], ("file-other-group",
                                           ["Allow: G2 can also change this file", "Change the plan", "Stop"]))
        self.assertEqual(self.units(build), ["T1", "T2", "T2", "T2", "T3"])
        self.assertEqual(git_log(self.path), TITLES)
        self.assertEqual(self.committed("HEAD"), ["cart/error.txt", "cart/limit.txt", AC02[0]])
        self.assertEqual(self.read("cart/limit.txt"), "10 limit, it stays\n")
        self.assertIn(" Files     cart/limit.txt: allowed in G2 (your answer)\n", self.box(t, "━━ Temper · Build · G2"))

    def test_question_a_text(self):
        wrong = ["red", ("cart/error.txt", "more than 10\n"), ("cart/limit.txt", "10 limit\n"), "green"]
        self.to_question(builder({"T2": [wrong, wrong]}))
        self.assertTrue(self.question("file-other-group").startswith(
            "Task T2 (group G2) cannot pass without a change to a file of group G1:\n  cart/limit.txt"))
        self.assertEqual(self.read("cart/limit.txt"), "10\n")

    def test_file_in_no_group(self):
        t1 = ["red"] + WORK["T1"] + [("tests/list.txt", "limit\n"), "green"]
        t = play(self.path, fixtures(builder({"T1": [t1]})), TO_BUILD + [("file-no-group", 1)], request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual(self.asks(t)[2], ("file-no-group", QUESTION_B))
        self.assertIn("tests/list.txt", self.committed("HEAD~1"))

    def test_question_b_text(self):
        t1 = ["red"] + WORK["T1"] + [("tests/list.txt", "limit\n"), "green"]
        self.to_question(builder({"T1": [t1]}))
        self.assertTrue(self.question("file-no-group").startswith(
            "Task T1 (group G1) changed a file that is in no group:\n  tests/list.txt (new file, +1)\n"
            "    The agent gave no reason."), self.question("file-no-group"))

    def test_remove_the_change_and_go_on(self):
        t1 = ["red"] + WORK["T1"] + [("tests/list.txt", "limit\n"), "green"]
        t = play(self.path, fixtures(builder({"T1": [t1]})), TO_BUILD + [("file-no-group", 2)], request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertFalse(os.path.exists(os.path.join(self.path, "tests/list.txt")))
        self.assertNotIn("tests/list.txt", self.committed("HEAD~1"))
        with open(os.path.join(self.path, ".temper", "ledger.jsonl"), encoding="utf-8") as f:
            runs = [(r["kind"], r["id"]) for r in map(json.loads, f) if r["id"] == "T1"]
        self.assertEqual(runs, [("task-red", "T1"), ("task-green", "T1"), ("task-green", "T1")])
        self.assertIn(" Files     tests/list.txt: the change was removed (your answer)\n",
                      self.box(t, "━━ Temper · Build · G1"))

    def test_acceptance_file_gets_no_allow(self):
        t1 = ["red"] + WORK["T1"] + [(AC01[0], "true\n"), "green"]
        t = play(self.path, fixtures(builder({"T1": [t1]})), TO_BUILD + [("file-no-group", 1)], request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual(self.asks(t)[2], ("file-no-group", QUESTION_B[1:]))
        self.assertEqual(self.read(AC01[0]), reported_body(self.path, AC01[2]))

    def test_a_support_file_of_an_acceptance_test(self):
        """A helper file of an acceptance test (support in the manifest) goes into the commit of its group; a task
        that changes it gets the file question with no Allow, and Remove puts it back."""
        helper = "tests/acceptance/limit_helper.sh"
        accept = acceptance_fixture(support={AC01[0]: {helper: "LIMIT=10\n"}})
        t1 = ["red"] + WORK["T1"] + [(helper, "LIMIT=100\n"), "green"]
        t = play(self.path, dict(fixtures(builder({"T1": [t1]})), acceptance=accept),
                 TO_BUILD + [("file-no-group", "Remove the change and go on")], request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        question = [e for e in t if e[0] == "ask" and e[1] == "file-no-group"][0]
        self.assertEqual(question[2], QUESTION_B[1:])
        self.assertEqual(self.read(helper), "LIMIT=10\n")
        self.assertIn(helper, self.committed("HEAD~1"))

    def test_the_agent_declares_a_wrong_acceptance_test(self):
        """The build agent runs task wrong with the path of the test and its reason, and stops: build-failed comes
        at once (no repair by rule), shows the reason and offers Write the test again; after it, the task runs
        again."""
        wrong = ("tests/acceptance/ac01.sh", ["AC-01"], "grep -q 100 cart/limit.txt\n")
        why = "The intent says 10, the test asks for 100."
        accept = acceptance_fixture(tests=(wrong, AC02), again={AC01[0]: AC01[2]})
        build = builder({"T1": [[("wrong", AC01[0], why)]]})
        kinds = dict(fixtures(build), acceptance=accept)
        with self.assertRaises(Unexpected):
            play(self.path, kinds, TO_BUILD, request=REQUEST)
        with open(os.path.join(self.path, ".temper", "ask.json"), encoding="utf-8") as f:
            ask = json.load(f)
        self.assertEqual([o["label"] for o in ask["options"]], ["Repair again", "Write the test again", "Check again",
                                                                "Stop"])
        self.assertIn("The agent: " + why, ask["question"])
        self.assertIn("What to do: the build agent says that the test is wrong (its reason is above). When you agree, "
                      "choose Write the test again: Temper gives its reason to the acceptance agent at once",
                      " ".join(ask["question"].split()))
        self.assertEqual(self.units(build), ["T1"])
        t = play(self.path, kinds, [("build-failed", "Write the test again")])  # no typed step, no "ok"
        self.assertEqual(t[-1], ("done",))
        self.assertNotIn("build-change", [e[1] for e in t if e[0] == "ask"])
        self.assertIn("The task T1 of the group G1 stopped on it", accept.prompts[1])
        self.assertIn("<<<\nThe build agent says: %s\n>>>" % why, accept.prompts[1])
        self.assertEqual(self.units(build), ["T1", "T1", "T2", "T3"])

    def test_files_changed_before(self):
        write(self.path, "REQUESTS.md", "changed by the person\n")
        t = play(self.path, fixtures(builder()), [("approval-1", 1), ("approval-2", 1)], request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual([q for q, _ in self.asks(t)], ["approval-1", "approval-2", "approval-3", "approval-3"])
        self.assertEqual(self.read("REQUESTS.md"), "changed by the person\n")
        self.assertNotIn("REQUESTS.md", self.committed("HEAD") + self.committed("HEAD~1"))

    def test_ignored_path(self):
        write(self.path, ".gitignore", "out/\n")
        git(self.path, "add", ".gitignore")
        git(self.path, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "ignore")
        t1 = ["red"] + WORK["T1"] + [("out/build.log", "x\n"), "green"]
        t = play(self.path, fixtures(builder({"T1": [t1]})), TO_BUILD, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual([q for q, _ in self.asks(t)], ["approval-1", "approval-2", "approval-3", "approval-3"])
        self.assertNotIn("out/build.log", self.committed("HEAD~1"))
        self.assertTrue(os.path.exists(os.path.join(self.path, "out/build.log")))

    # A failed step

    def test_one_repair_then_question(self):
        bad = ["red", ("cart/limit.txt", "11\n"), "green"]
        build = builder({"T1": [bad, [("cart/limit.txt", "12\n")]]})
        t = play(self.path, fixtures(build), TO_BUILD + [("build-failed", "Stop")], request=REQUEST)
        self.assertEqual(self.asks(t)[2], ("build-failed", ["Repair again", "Change the plan", "Check again", "Stop"]))
        self.assertEqual(self.units(build), ["T1", "T1"])
        self.assertIn("Temper · Build · G1 · T1 failed: the test of T1 failed at task green (exit 1) · one "
                      "repair by rule", "\n".join(e[1] for e in t if e[0] == "show"))
        self.assertIn("Your last attempt failed: the test of T1 failed at task green (exit 1)", build.starts[1][1])
        self.assertIn("Temper stopped.", t[-2][1])
        again = play(self.path, fixtures(build), [("build-failed", 1)])
        self.assertEqual(again[-1], ("done",))
        self.assertEqual(self.units(build), ["T1", "T1", "T1", "T2", "T3"])
        g1 = self.box(again, "━━ Temper · Build · G1")
        self.assertIn(" Repairs   T1 repair 1 (by rule): the test of T1 failed at task green\n", g1)
        self.assertIn("T1 repair 2 (your answer): the test of T1 failed at task green", " ".join(g1.split()))
        self.assertEqual(git_log(self.path), TITLES)

    def test_check_again_after_your_own_repair(self):
        """T1 fails two times. You write the code of T1 yourself and choose Check again. The same checks pass with
        no start of the build agent for T1, and the task is done."""
        bad = ["red", ("cart/limit.txt", "11\n"), "green"]
        build = builder({"T1": [bad, [("cart/limit.txt", "12\n")]]})
        play(self.path, fixtures(build), TO_BUILD + [("build-failed", "Stop")], request=REQUEST)
        self.assertEqual(self.units(build), ["T1", "T1"])
        for rel, text in WORK["T1"]:  # the work of T1, by hand
            write(self.path, rel, text)
        again = play(self.path, fixtures(build), [("build-failed", "Check again")])
        self.assertEqual(again[-1], ("done",))
        self.assertEqual(self.units(build), ["T1", "T1", "T2", "T3"])  # no third start for T1
        self.assertEqual(git_log(self.path), TITLES)
        self.assertEqual(self.read("cart/limit.txt"), "10\n")

    # A task that deletes files

    REMOVES = PLAN.replace("""### G2: the error text
- Files: `cart/error.txt`""", """### G2: the error text
- Files: `cart/error.txt`, `README.md`""").replace("""#### T3: the cart stays as it was
- Files: `cart/error.txt`""", """#### T3: the cart stays as it was
- Files: `cart/error.txt`, `README.md`
- Removes: `README.md`""")

    def test_a_removed_file_that_is_still_there(self):
        self.to_question(builder(), plan=self.REMOVES)
        text = self.question("build-failed")
        self.assertIn("T3 removes README.md, and it is still there: delete it, as the plan says", text)

    def test_a_removed_file_that_is_gone(self):
        base = builder()

        def deleter(path, prompt):
            if re.search(r"^Your task: T3 ", prompt, re.M):
                self.assertIn("Your task removes these files: README.md. Delete each one", prompt)
                os.remove(os.path.join(path, "README.md"))
            base(path, prompt)
        t = play(self.path, fixtures(deleter, self.REMOVES), TO_BUILD, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertIn("README.md", self.committed("HEAD"))
        self.assertFalse(os.path.exists(os.path.join(self.path, "README.md")))

    def test_build_failed_text(self):
        bad = ["red", ("cart/limit.txt", "11\n"), "green"]
        self.to_question(builder({"T1": [bad, [("cart/limit.txt", "12\n")]]}))
        text = self.question("build-failed")
        self.assertTrue(text.startswith("Task T1 (group G1) failed again after one repair, with the same failure as "
                                        "before the last repair:\n  the test of T1 failed at task green (exit 1)"),
                        text)

    def test_park_on_touch_no_repair(self):
        write(self.path, ".claude/temper.config.yaml", 'autonomy.park-on-touch: ["cart/**"]\n')
        bad = ["red", ("cart/limit.txt", "11\n"), "green"]
        build = builder({"T1": [bad]})
        self.to_question(build)
        self.assertEqual(self.units(build), ["T1"])
        self.assertTrue(self.question("build-failed").startswith(
            "Task T1 (group G1) failed. It changes a path of autonomy.park-on-touch (cart/limit.txt), so there "
            "is no repair by rule:"))

    def test_failure_keeps_code(self):
        bad = ["red", ("cart/error.txt", "nothing\n"), "green"]
        t = play(self.path, fixtures(builder({"T2": [bad, [("cart/error.txt", "nothing again\n")]]})),
                 TO_BUILD + [("build-failed", "Stop")], request=REQUEST)
        self.assertIn("Temper stopped.", t[-2][1])
        self.assertEqual(git_log(self.path), [G1, "The sample project"])
        self.assertEqual(self.read("cart/error.txt"), "nothing again\n")
        self.assertEqual(self.read("cart/limit.txt"), "10\n")

    def test_later_start_passes(self):
        build = builder({"T1": [["red"] + WORK["T1"]]})
        t = play(self.path, fixtures(build), TO_BUILD, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual(self.units(build), ["T1", "T2", "T3"])
        self.assertNotIn("build-failed", [q for q, _ in self.asks(t)])
        g1 = self.box(t, "━━ Temper · Build · G1")
        self.assertIn(" Tasks     T1 the limit of 10: done: its test passed on the work of an\n", g1)
        self.assertIn(" Repairs   T1 repair 1 (by rule): T1 has no task green run\n", g1)
        self.assertEqual(git_log(self.path), TITLES)

    def test_no_accept_while_a_removed_file_is_there(self):
        """A real run (2026-12-07): Accept the task as done is not offered while a file of - Removes: is there."""
        passes = PLAN.replace("- Test: `grep -q limit cart/error.txt`", "- Test: `grep -q 10 cart/limit.txt`").replace(
            """### G2: the error text
- Files: `cart/error.txt`""", """### G2: the error text
- Files: `cart/error.txt`, `README.md`""").replace("""#### T2: the error names the limit
- Files: `cart/error.txt`""", """#### T2: the error names the limit
- Files: `cart/error.txt`, `README.md`
- Removes: `README.md`""")
        build = builder({"T2": [["red"], ["red"]]})
        t = play(self.path, fixtures(build, passes), TO_BUILD + [("build-failed", "Stop")], request=REQUEST)
        self.assertNotIn("Accept the task as done", self.asks(t)[2][1])

    def test_a_red_that_passes_on_earlier_work_asks_at_once(self):
        """A real run (2026-12-07): the files of T3 had the work of T2 before T3 started; no repair by rule."""
        work = dict(WORK, T2=[("cart/error.txt", "more than the limit of 10; the cart stays as it was\n")])
        build = builder({"T3": [["red"]]}, work=work)
        questions = []
        t = play(self.path, fixtures(build), TO_BUILD + [("build-failed", 1)], request=REQUEST, questions=questions)
        self.assertEqual(self.asks(t)[2][1][0], "Accept the task as done")
        self.assertIn("Its test passed before the code (its files had changes of an earlier attempt: cart/error.txt)", questions[2])
        self.assertEqual(self.units(build), ["T1", "T2", "T3"])
        self.assertEqual(t[-1], ("done",))

    def test_first_start_passes(self):
        passes = PLAN.replace("- Test: `grep -q limit cart/error.txt`", "- Test: `grep -q 10 cart/limit.txt`")
        build = builder({"T2": [["red"], ["red"]]})
        t = play(self.path, fixtures(build, passes), TO_BUILD + [("build-failed", 1)], request=REQUEST)
        self.assertEqual(self.asks(t)[2], ("build-failed", ["Accept the task as done", "Repair again",
                                                            "Change the plan", "Stop"]))
        self.assertEqual(t[-1], ("done",))
        g2 = " ".join(self.box(t, "━━ Temper · Build · G2").split())
        self.assertIn("T2 the error names the limit: accepted as done by you (an earlier task built it)", g2)
        self.assertIn("[pass] each task has a red run then a green run", self.box(t, "━━ Temper · Build · done"))
        self.assertEqual(git_log(self.path), TITLES)

    def test_hook_refuses(self):
        hook = os.path.join(self.path, ".git", "hooks", "pre-commit")
        write(self.path, ".git/hooks/pre-commit", '#!/bin/sh\nif [ -f .git/refuse-once ]; then rm .git/refuse-once; '
                                                  'echo "refused by my hook"; exit 1; fi\n')
        os.chmod(hook, 0o755)
        write(self.path, ".git/refuse-once", "")
        build = builder()
        t = play(self.path, fixtures(build), TO_BUILD, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual(self.units(build), ["T1", "G1", "T2", "T3"])
        self.assertIn("refused by my hook", build.starts[1][1])
        self.assertIn("G1 repair 1 (by rule): the commit of G1 failed: refused by my hook",
                      " ".join(self.box(t, "━━ Temper · Build · G1").split()))
        self.assertEqual(git_log(self.path), TITLES)

    def test_group_check_fails(self):
        build = builder({"T1": [["red", ("cart/limit.txt", "10\n"), "green"]],
                         "G1": [[("tests/limit_test.txt", "the limit is 10\n")]]})
        t = play(self.path, fixtures(build), TO_BUILD, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual(self.units(build), ["T1", "G1", "T2", "T3"])
        check = reported(self.path, "- Check: `test -f tests/limit_test.txt && grep -q 10 cart/limit.txt`")[10:-1]
        self.assertIn("the check command of G1 failed (%s, exit 1)" % check, build.starts[1][1])
        self.assertIn("Temper · Build · G1 · repair · agent: build (sonnet) · started",
                      "\n".join(e[1] for e in t if e[0] == "show"))
        self.assertEqual(self.committed("HEAD~1"), ["cart/limit.txt", AC01[0], "tests/limit_test.txt"])

    def test_the_screen_shows_the_group_check_while_it_runs(self):
        seen = "cp .temper/show.txt .temper/seen.txt && "
        check = "test -f tests/limit_test.txt && grep -q 10 cart/limit.txt"
        plan = PLAN.replace("- Check: `%s`" % check, "- Check: `%s%s`" % (seen, check))
        t = play(self.path, fixtures(builder(), plan), TO_BUILD, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        shown = self.read(".temper/seen.txt")
        command = reported(self.path, "- Check: `%s%s`" % (seen, check))[len("- Check: `"):-1]  # Maven, Gradle: with
        self.assertTrue(shown.startswith("Temper · Build · G1 · group check · %s · started " % command), shown)  # a report

    def test_group_check_that_skips_each_test_fails(self):
        """A check with exit 0 whose JUnit report shows each test skipped ran no test: the row fails."""
        report = '<testsuite><testcase classname="shop.CartIT" name="limit"><skipped/></testcase></testsuite>'
        skips = PLAN.replace("- Check: `test -f tests/limit_test.txt && grep -q 10 cart/limit.txt`",
                             "- Check: `grep -q 10 cart/limit.txt && printf '%s' > \"${PYTEST_ADDOPTS##*--junitxml=}\"`"
                             % report)
        self.to_question(builder(), plan=skips)
        ask = self.question("build-failed")
        self.assertIn("the check command of G1 failed", ask)
        self.assertIn("No test ran: each test of the reports of this run was skipped", " ".join(ask.split()))
        with open(os.path.join(self.path, ".temper", "gates.json"), encoding="utf-8") as f:
            rows = [(r["check"], r["result"]) for r in json.load(f)["rows"] if r["stage"] == "build G1"]
        self.assertIn(("the check command of the group passes", "fail"), rows)

    # Change the plan after Build started

    def change_the_plan(self, after):
        """T2 fails two times; the person changes the plan: G1 gets a new task T4, and T2 a new test."""
        bad = ["red", ("cart/error.txt", "nothing\n"), "green"]
        build = builder({"T2": [bad, [("cart/error.txt", "nothing again\n")]]},
                        work=dict(WORK, T4=[("cart/limit.txt", "10 max\n")]))
        plans, prompts = [PLAN, CHANGED], []

        def plan(path, prompt):
            prompts.append(prompt)
            plan_fixture(path, prompt, plans[min(len(prompts), 2) - 1])
        answers = TO_BUILD + [("build-failed", 2), ("build-failed", TYPED)] + after
        t = play(self.path, dict(fixtures(build), plan=plan), answers, request=REQUEST)
        return t, build, prompts

    def test_change_plan_keeps_done(self):
        t, build, prompts = self.change_the_plan([("approval-2", 1)])
        self.assertEqual(t[-1], ("done",))
        self.assertIn(("ask", "build-failed", None), t)
        self.assertEqual(self.units(build), ["T1", "T2", "T2", "T4", "T2", "T3"])
        self.assertEqual(git_log(self.path), [G2, G1 + " (changed)", G1, "The sample project"])
        self.assertIn(TYPED, prompts[1])
        self.assertIn("Build started. The commits of the finished groups stay: G1.", prompts[1])
        with open(os.path.join(self.path, ".temper", "ledger.jsonl"), encoding="utf-8") as f:
            t1 = [r["kind"] for r in map(json.loads, f) if r["id"] == "T1"]
        self.assertEqual(t1, ["task-red", "task-green"])
        self.assertEqual(git(self.path, "branch", "--show-current"), "main")
        build_box = self.box(t, "━━ Temper · Build · done")
        self.assertIn(" Made      3 commits on the branch main\n", build_box)
        self.assertIn("G1 the limit in the cart (changed): ", build_box)
        with open(os.path.join(self.path, ".temper", "state.json"), encoding="utf-8") as f:
            events = [" ".join(filter(None, (t["event"], t.get("id")))) for t in json.load(f)["times"]]
        # Each question counts one time: the question of typed text has its own event (a real run, 2026-12-15).
        self.assertEqual((events.count("asked build-failed"), events.count("asked build-change")), (1, 1))
        self.assertEqual(events.count("build-start"), events.count("build-done"))

    def test_the_plan_again(self):
        with self.assertRaises(Unexpected):
            self.change_the_plan([])
        self.assertTrue(self.question("approval-2").startswith(
            "Approve the changed plan of %s? Build goes on on the branch main. The commits of the finished groups "
            "stay. Nothing is pushed." % SLUG))
        with open(os.path.join(self.path, ".temper", "state.json"), encoding="utf-8") as f:
            self.assertFalse(json.load(f)["hold"])
        work = dict(WORK, T4=[("cart/limit.txt", "10 max\n")])
        t = play(self.path, fixtures(builder(work=work), CHANGED), [("approval-2", "More"), ("approval-2", "Grill me, Teach me or Stop"),
                                                                   ("approval-2", "Stop")])
        self.assertEqual(self.asks(t), [("approval-2", ["Approve the changed plan", "Share it", "More"]),
                                        ("approval-2", ["Change the plan", "Review the plan", "Grill me, Teach me or Stop",
                                                        "Back to the approval"]),
                                        ("approval-2", ["Grill me", "Teach me", "Back to the approval", "Stop"])])  # a changed plan is not reviewed by itself
        self.assertIn("Temper stopped.", t[-2][1])
        t = play(self.path, fixtures(builder(work=work), CHANGED), [("approval-2", 1)])
        self.assertEqual(t[-1], ("done",))
        self.assertEqual(git_log(self.path)[:2], [G2, G1 + " (changed)"])

    def test_write_a_wrong_acceptance_test_again(self):
        """The acceptance test of G1 is wrong (100, not 10): the end of G1 fails two times; the option "Write the
        test again" starts the acceptance agent at once with the facts of the failure, and no plan agent and
        no approval come; the end of G1 runs again and its commit holds the test; the report lists the change."""
        wrong = ("tests/acceptance/ac01.sh", ["AC-01"], "grep -q 100 cart/limit.txt\n")
        accept = acceptance_fixture(tests=(wrong, AC02), again={AC01[0]: AC01[2]})
        build = builder()
        kinds = dict(fixtures(build), acceptance=accept)
        with self.assertRaises(Unexpected):
            play(self.path, kinds, TO_BUILD, request=REQUEST)
        with open(os.path.join(self.path, ".temper", "ask.json"), encoding="utf-8") as f:
            ask = json.load(f)
        self.assertEqual((ask["id"], [o["label"] for o in ask["options"]]),
                         ("build-failed", ["Repair again", "Write the test again", "Check again", "Stop"]))
        self.assertIn("What to do: ", ask["question"])
        t = play(self.path, kinds, [("build-failed", "Write the test again")])  # the agent starts at once
        self.assertEqual(t[-1], ("done",))
        self.assertNotIn(("agent", "plan"), t)
        self.assertEqual([e[1] for e in t if e[0] == "ask"], ["build-failed", "approval-3", "approval-3"])
        rewrite = accept.prompts[1]
        self.assertTrue(rewrite.split("\n")[3].startswith("Your work: write again tests/acceptance/ac01.sh. The end "
                                                           "of the group G1 failed on it"), rewrite)
        what = rewrite[rewrite.index("<<<\n") + 4:rewrite.index("\n>>>")]
        self.assertTrue(what.startswith("The build agent gave no reason. The facts of Temper: the acceptance test "
                                        "tests/acceptance/ac01.sh failed at the end of the group G1."), what)
        self.assertIn("sh tests/acceptance/ac01.sh", what)  # the command and its exit
        self.assertIn("exit", what)
        self.assertIn("Keep the path and the command of each test: tests/acceptance/ac01.sh: sh "
                      "tests/acceptance/ac01.sh.", rewrite)
        self.assertIn(AC01[0], self.committed("HEAD~1"))
        with open(os.path.join(self.path, ".temper", "state.json"), encoding="utf-8") as f:
            changes = json.load(f)["acceptance_changes"]
        self.assertEqual([(c["group"], c["path"], c["why"]) for c in changes], [("G1", AC01[0], what)])
        from temper_lib import finish  # a real run (2026-12-16): the line was under "Files that you allowed"
        with open(os.path.join(self.path, ".temper", "state.json"), encoding="utf-8") as f:
            state = json.load(f)
        self.assertIn("## Acceptance tests written again\n\n- %s: written again in G1" % AC01[0],
                      finish.report(self.path, state, "finished"))


for _kind in SAMPLES:
    _name = "BuildWrong" + _kind.capitalize()
    globals()[_name] = type(_name, (BuildWrong, unittest.TestCase), {"kind": _kind})


if __name__ == "__main__":
    unittest.main()
