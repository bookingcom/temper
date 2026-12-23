"""Scenarios of Build from a real run with 10 repairs and no fault of the code: an agent
that needs a file of another group, an agent that stops, a guard task, a red that fails as the baseline, the
same failure after a repair, and the note of a group repair."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import re
import unittest

from conversation import SAMPLES, Unexpected, cli, git_log, make_sample, play, remove, write
from test_build_run import AC01, PLAN, TITLES, WORK
from test_build_wrong import TO_BUILD, fixtures
from test_start_run import REQUEST

WHY = "the error must name the limit, and the name is in cart/limit.txt"
STOPPED = "the build tool cannot start here: no JDK 25"
GUARDED = PLAN.replace("""- Test: `grep -q stays cart/error.txt`
- Does: the error says that the cart stays as it was.""", """- Test: `grep -q 10 cart/limit.txt`
- Guard: the limit of G1 does not change
- Does: a test that keeps the limit of 10.""")
BROKEN = ("{ echo '<testsuite><testcase classname=\"build\" name=\"parent\"><error message=\"the parent of the build "
          "cannot resolve\"/></testcase></testsuite>' > \"${PYTEST_ADDOPTS##*--junitxml=}\"; exit 1; }")  # the report
NO_BUILD = PLAN.replace("- Test: `grep -q 10 cart/limit.txt`\n- Does: the limit is 10.",
                        "- Test: `test -f build.ok && grep -q 10 cart/limit.txt || %s`\n- Does: the limit is 10."
                        % BROKEN)


def builder(script=None, work=WORK):
    """As the builder of test_build_wrong, with three more actions: "guard", ("need", path, why) and
    ("stop", why). It keeps each prompt and the output of each command of Temper."""
    script, starts, outputs = script or {}, [], []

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
            if action in ("red", "green", "guard"):
                outputs.append(cli(path, "task", action, unit).stdout)
            elif action[0] == "need":
                outputs.append(cli(path, "task", "need", unit, action[1], stdin=action[2]).stdout)
            elif action[0] == "stop":
                outputs.append(cli(path, "task", "stop", unit, stdin=action[1]).stdout)
            else:
                write(path, action[0], action[1])
    fixture.starts, fixture.outputs = starts, outputs
    return fixture


class BuildSmooth(object):
    kind = None

    def setUp(self):
        self.base, self.path = make_sample(self.kind)

    def tearDown(self):
        remove(self.base)

    def asks(self, t):
        return [(e[1], e[2]) for e in t if e[0] == "ask"]

    def units(self, build):
        return [u for u, _ in build.starts]

    def question(self, qid):
        with open(os.path.join(self.path, ".temper", "ask.json"), encoding="utf-8") as f:
            ask = json.load(f)
        self.assertEqual(ask["id"], qid)
        return ask

    def read(self, rel):
        with open(os.path.join(self.path, rel), encoding="utf-8") as f:
            return f.read()

    # task need: question A at once

    def test_need_asks_question_a_at_once(self):
        build = builder({"T2": [["red", ("need", "cart/limit.txt", WHY)]]})
        with self.assertRaises(Unexpected):
            play(self.path, fixtures(build), TO_BUILD, request=REQUEST)
        self.assertEqual(self.units(build), ["T1", "T2"])
        ask = self.question("file-other-group")
        self.assertEqual(ask["question"], "Task T2 (group G2) cannot pass without a change to a file of group "
                                          "G1:\n  cart/limit.txt\n  The agent: %s" % WHY)
        self.assertEqual([o["label"] for o in ask["options"]],
                         ["Allow: G2 can also change this file", "Change the plan", "Stop"])
        self.assertIn("is recorded with your reason. Stop now", build.outputs[-1])
        t = play(self.path, fixtures(build), [("file-other-group", 1)])
        self.assertEqual(t[-1], ("done",))
        self.assertEqual(self.units(build), ["T1", "T2", "T2", "T3"])
        self.assertEqual(git_log(self.path), TITLES)

    def test_need_refuses_a_file_of_its_own_group(self):
        build = builder({"T2": [["red", ("need", "cart/error.txt", WHY)] + WORK["T2"] + ["green"]]})
        t = play(self.path, fixtures(build), TO_BUILD, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertIn("cart/error.txt is a file of your group G2. You can change it.\n", build.outputs)

    def test_need_for_a_file_in_no_group_says_change_it_now(self):
        """The agent read the old line as 'wait for the person', and changed nothing. A real run (2026-12-15): the
        person allowed a change with no reason and no size; question B shows both now."""
        work = ["red", ("need", "cart/new.txt", WHY), ("cart/new.txt", "a\nb\n")] + WORK["T2"] + ["green"]
        build = builder({"T2": [work]})
        with self.assertRaises(Unexpected):
            play(self.path, fixtures(build), TO_BUILD, request=REQUEST)
        self.assertTrue(any(o.startswith("Temper: cart/new.txt is in no group; your reason is recorded. Change it "
                                         "now and go on: after you, Temper asks the person to keep or remove the "
                                         "change (question B), with your reason. Do not wait for an answer.")
                            for o in build.outputs), build.outputs)
        with open(os.path.join(self.path, ".temper", "ask.json"), encoding="utf-8") as f:
            question = json.load(f)["question"]
        self.assertIn("  cart/new.txt (new file, +2)\n    The agent: %s" % WHY, question)

    def test_need_refuses_an_acceptance_test(self):
        build = builder({"T1": [["red", ("need", AC01[0], WHY)] + WORK["T1"] + ["green"]]})
        t = play(self.path, fixtures(build), TO_BUILD, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertTrue(any(o.startswith("%s is an acceptance test: no task changes it." % AC01[0])
                            for o in build.outputs), build.outputs)

    def test_the_prompt_names_need_and_stop(self):
        build = builder()
        play(self.path, fixtures(build), TO_BUILD, request=REQUEST)
        prompt = build.starts[0][1]
        self.assertRegex(prompt, r'task need T1 <path>   \(the reason on standard input\)\. Then stop\.')
        self.assertRegex(prompt, r'task stop T1   \(the reason on standard input\)\.')

    def test_task_green_with_no_red_run_refuses_at_once(self):
        """A real run lost a repair round on a task with no red run: task green now says so in the same start."""
        build = builder({"T1": [["green", "red"] + WORK["T1"] + ["green"]]})
        t = play(self.path, fixtures(build), TO_BUILD, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertTrue(build.outputs[0].startswith("Temper: task green T1: the task has no red run"), build.outputs)
        self.assertIn("git stash push", build.outputs[0])
        self.assertEqual(self.units(build), ["T1", "T2", "T3"])

    # task stop: the reason in the question, and no repair by rule when no file changed

    def test_stop_with_no_change_asks_at_once(self):
        build = builder({"T1": [[("stop", STOPPED)]]})
        with self.assertRaises(Unexpected):
            play(self.path, fixtures(build), TO_BUILD, request=REQUEST)
        self.assertEqual(self.units(build), ["T1"])
        self.assertEqual(self.question("build-failed")["question"],
                         "Task T1 (group G1) failed. The agent stopped and changed no file, so there is no repair "
                         "by rule:\n  T1 has no task red run\n  The agent: %s" % STOPPED)

    def test_stop_after_a_change_gets_the_repair_by_rule(self):
        build = builder({"T1": [["red", ("cart/limit.txt", "11\n"), ("stop", STOPPED)]]})
        t = play(self.path, fixtures(build), TO_BUILD, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual(self.units(build), ["T1", "T1", "T2", "T3"])

    # The same failure after a repair

    def test_the_same_failure_says_so(self):
        bad = ["red", ("cart/limit.txt", "11\n"), "green"]
        build = builder({"T1": [bad, [("cart/limit.txt", "12\n")]]})
        with self.assertRaises(Unexpected):
            play(self.path, fixtures(build), TO_BUILD, request=REQUEST)
        ask = self.question("build-failed")
        self.assertTrue(ask["question"].startswith("Task T1 (group G1) failed again after one repair, with the "
                                                   "same failure as before the last repair:\n"), ask["question"])
        self.assertEqual([o["label"] for o in ask["options"]], ["Repair again", "Change the plan", "Check again", "Stop"])

    def test_the_same_failure_with_other_times(self):
        timed = PLAN.replace("- Test: `grep -q 10 cart/limit.txt`\n- Does: the limit is 10.",
                             "- Test: `grep -q 10 cart/limit.txt || { echo \"FAIL the limit, in $(python3 -c "
                             "'import time; print(time.time())') s\"; exit 1; }`\n- Does: the limit is 10.")
        bad = ["red", ("cart/limit.txt", "11\n"), "green"]
        build = builder({"T1": [bad, [("cart/limit.txt", "12\n")]]})
        with self.assertRaises(Unexpected):
            play(self.path, fixtures(build, timed), TO_BUILD, request=REQUEST)
        ask = self.question("build-failed")
        self.assertIn("with the same failure as before the last repair", ask["question"])
        self.assertRegex(ask["question"], r"The full output: \.temper/logs/[0-9]+-task-green-T1\.log")
        self.assertEqual([o["label"] for o in ask["options"]], ["Repair again", "Change the plan", "Check again", "Stop"])

    # A guard task

    def test_a_guard_task(self):
        build = builder({"T3": [[("cart/error.txt", "more than the limit of 10; the cart stays as it was\n"),
                                 "guard"]]})
        t = play(self.path, fixtures(build, GUARDED), TO_BUILD, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertNotIn("build-failed", [q for q, _ in self.asks(t)])
        self.assertIn("Your task is a guard: its test passes on the code as it is, because the limit of G1 does "
                      "not change.", build.starts[2][1])
        self.assertIn("T3 the cart stays as it was (1 file, guard)", "\n".join(e[1] for e in t if e[0] == "show"))
        g2 = " ".join("\n".join(e[1] for e in t if e[0] == "show").split())
        self.assertIn("T3 the cart stays as it was: guard: its test passed on the code as it is", g2)
        report = self.read(os.path.join(".temper", "specs", os.listdir(os.path.join(self.path, ".temper",
                                                                                      "specs"))[0], "report.md"))
        self.assertIn("- T3: guard: the limit of G1 does not change", report)

    def test_a_guard_task_refuses_red(self):
        build = builder({"T3": [["red", ("cart/error.txt", "more than the limit of 10; the cart stays as it was\n"),
                                 "guard"]]})
        t = play(self.path, fixtures(build, GUARDED), TO_BUILD, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertIn("T3 is a guard task: run", "\n".join(build.outputs))

    def test_a_guard_task_runs_again_after_remove(self):
        helper = GUARDED.replace("- Test: `grep -q 10 cart/limit.txt`\n- Guard",
                                 "- Test: `grep -q 10 cart/limit.txt && test -f helper.txt`\n- Guard")
        build = builder({"T3": [[("cart/error.txt", "more than the limit of 10; the cart stays as it was\n"),
                                 ("helper.txt", "help\n"), "guard"]]})
        with self.assertRaises(Unexpected):
            play(self.path, fixtures(build, helper), TO_BUILD + [("file-no-group", 2)], request=REQUEST)
        with open(os.path.join(self.path, ".temper", "ledger.jsonl"), encoding="utf-8") as f:
            t3 = [(r["kind"], r["exit"]) for r in map(json.loads, f) if r["id"] == "T3"]
        self.assertEqual(t3[:2], [("task-guard", 0), ("task-guard", 1)])
        self.assertNotIn("task-green", [k for k, _ in t3])

    def test_a_guard_test_that_fails(self):
        failing = GUARDED.replace("- Test: `grep -q 10 cart/limit.txt`\n- Guard",
                                  "- Test: `grep -q 99 cart/limit.txt`\n- Guard")
        build = builder({"T3": [["guard"], ["guard"]]})
        with self.assertRaises(Unexpected):
            play(self.path, fixtures(build, failing), TO_BUILD, request=REQUEST)
        self.assertIn("the test of T3 failed at task guard (exit 1): a guard test passes on the code as it is",
                      self.question("build-failed")["question"])

    # A red that fails as the baseline

    def test_a_red_that_fails_as_the_baseline(self):
        write(self.path, ".claude/temper.config.yaml", "check.commands:\n  test: %s\n" % BROKEN)
        build = builder()
        answers = [("approval-1", 1), ("baseline", 1), ("approval-2", 2)]
        with self.assertRaises(Unexpected):
            play(self.path, fixtures(build, NO_BUILD), answers, request=REQUEST)
        self.assertIn("It is not a red: the same tests failed in the baseline, so the project may not build here",
                      build.outputs[0])
        text = self.question("build-failed")["question"]
        self.assertIn("the test of T1 is not a red at task red: the same tests failed in the baseline, so the "
                      "project may not build here", text)
        with open(os.path.join(self.path, ".temper", "ledger.jsonl"), encoding="utf-8") as f:
            reds = [r for r in map(json.loads, f) if r["kind"] == "task-red"]
        self.assertTrue(reds and all(r.get("same_as_baseline") for r in reds))

    # The note of a group repair stays with the group (fault, 2026-12-01)

    def test_the_note_of_a_group_repair_does_not_go_to_the_next_group(self):
        build = builder({"T1": [["red", ("cart/limit.txt", "10\n"), "green"]],
                         "G1": [[("tests/limit_test.txt", "the limit is 10\n")]]})
        t = play(self.path, fixtures(build), TO_BUILD, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual(self.units(build), ["T1", "G1", "T2", "T3"])
        self.assertNotIn("Your last attempt failed", build.starts[2][1])


class Env(unittest.TestCase):
    """check.env reaches each test run of the CLI."""

    def setUp(self):
        self.base, self.path = make_sample("python")

    def tearDown(self):
        remove(self.base)

    def test_check_env_reaches_the_task_runs(self):
        write(self.path, ".claude/temper.config.yaml", "check.env:\n  TEMPER_LIMIT_FILE: cart/limit.txt\n")
        env_plan = PLAN.replace("- Test: `grep -q 10 cart/limit.txt`\n- Does: the limit is 10.",
                                '- Test: `grep -q 10 "$TEMPER_LIMIT_FILE"`\n- Does: the limit is 10.')
        t = play(self.path, fixtures(builder(), env_plan), TO_BUILD, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        with open(os.path.join(self.path, ".temper", "ledger.jsonl"), encoding="utf-8") as f:
            t1 = [(r["kind"], r["exit"]) for r in map(json.loads, f) if r["id"] == "T1"]
        self.assertEqual([k for k, _ in t1], ["task-red", "task-green"])
        self.assertEqual(t1[-1][1], 0)


for _kind in SAMPLES:
    _name = "BuildSmooth" + _kind.capitalize()
    globals()[_name] = type(_name, (BuildSmooth, unittest.TestCase), {"kind": _kind})


if __name__ == "__main__":
    unittest.main()
