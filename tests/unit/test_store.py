"""state.json, the lock and .temper/.gitignore."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import subprocess
import sys
import unittest

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import store  # noqa: E402

STATE_KEYS = {"slug", "request", "route", "stage", "step", "waiting", "branch", "base", "default_branch",
              "groups", "tasks", "allowed", "findings", "answers", "test_command", "hold", "times"}


class State(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        subprocess.run(["git", "-C", self.p.path, "checkout", "-q", "-b", "work"], check=True)

    def tearDown(self):
        self.p.remove()

    def state(self):
        with open(self.p.file(".temper/state.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_start_writes_each_field_of_the_state(self):
        self.assertEqual(self.p.run("start", "--stdin", stdin="Add a cart limit").returncode, 0)
        state = self.state()
        self.assertLessEqual(STATE_KEYS, set(state))
        self.assertEqual(state["slug"], "add-a-cart-limit")
        self.assertEqual(state["route"], "full")
        self.assertEqual(state["stage"], "intent")
        self.assertEqual(state["branch"], "work")
        self.assertIsNone(state["base"])
        self.assertEqual(state["default_branch"], "main")
        self.assertTrue(state["hold"])
        self.assertEqual(state["times"][0]["event"], "start")

    def test_the_lock_holds_a_pid_and_a_time(self):
        self.p.run("start", "--stdin", stdin="x")
        with open(self.p.file(".temper/lock")) as f:
            pid, when = f.read().split()
        self.assertTrue(pid.isdigit())
        self.assertIn("T", when)

    def test_gitignore_keeps_the_run_files_out_of_git(self):
        """git ignores all of .temper/, the .gitignore file too: no file of Temper goes into a commit."""
        self.p.run("start", "--stdin", stdin="x")
        with open(self.p.file(".temper/.gitignore")) as f:
            self.assertEqual(f.read(), "*\n")

    def test_a_broken_state_stops_with_one_line(self):
        self.p.run("start", "--stdin", stdin="x")
        self.p.write(".temper/state.json", "{ broken")
        result = self.p.run("next")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.strip(), "The file .temper/state.json is broken. Temper cannot read the run.")

    def test_a_lock_with_no_state_stops_with_one_line(self):
        self.p.write(".temper/lock", "1 now")
        result = self.p.run("start", "--stdin", stdin="x")
        self.assertEqual(result.returncode, 1)
        self.assertIn("lock", result.stdout)

    def test_write_file_replaces_the_file_in_one_move(self):
        path = self.p.file(".temper/x/y.txt")
        store.write_file(path, "one")
        store.write_file(path, "two")
        with open(path) as f:
            self.assertEqual(f.read(), "two")
        self.assertEqual(os.listdir(os.path.dirname(path)), ["y.txt"])


class ReasonText(unittest.TestCase):
    """A real run (2026-12-15): the reason of an agent stopped in the middle of a path, with no mark."""

    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.remove()

    def test_a_short_reason_is_whole(self):
        self.assertEqual(store.reason_text(self.p.path, "a b c", "stop-T1"), "a b c")
        self.assertFalse(os.path.exists(os.path.join(self.p.path, ".temper", "reasons")))

    def test_a_reason_of_400_characters_ends_at_a_word_with_a_mark_and_a_file(self):
        text = ("word src/main/java/com/example/cart/Discount.java " * 10)[:400]
        out = store.reason_text(self.p.path, text, "stop-R1")
        shown, mark, rest = out.partition("… (the full text: ")
        self.assertTrue(mark)
        self.assertLessEqual(len(shown), store.REASON_LIMIT)
        self.assertEqual(text[len(shown)], " ")
        self.assertTrue(text.startswith(shown))
        self.assertEqual(rest, ".temper/reasons/stop-R1-1.txt)")
        with open(os.path.join(self.p.path, ".temper", "reasons", "stop-R1-1.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), text + "\n")


class NewRun(unittest.TestCase):
    """A new run starts with no check and no acceptance test of the last run."""

    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.remove()

    def test_a_new_run_has_no_check_of_the_last_run(self):
        from temper_lib import gates
        gates.record(self.p.path, "plan", [("fail", "each group has a check command")])
        store.write_file(os.path.join(self.p.path, ".temper", "acceptance", "manifest.json"), '{"tests": []}')
        store.begin_run(self.p.path, "a request", "a-request", {"branch": "main"})
        self.assertEqual(gates.rows(self.p.path), [])
        self.assertEqual(gates.blocking(self.p.path), [])
        self.assertFalse(os.path.exists(os.path.join(self.p.path, ".temper", "acceptance")))


class StoppedRuns(unittest.TestCase):
    """The runs that end before Finish: the next finished run counts each one, one time (measurement, Part D)."""

    def setUp(self):
        self.p = Project()
        os.makedirs(os.path.join(self.p.path, ".temper"), exist_ok=True)

    def tearDown(self):
        self.p.remove()

    def test_how_a_run_ended(self):
        stop = {"stage": "plan", "step": "approval-2", "times": [{"event": "asked", "id": "approval-2"},
                                                                 {"event": "stopped", "id": "approval-2"},
                                                                 {"event": "asked", "id": "second-start"},
                                                                 {"event": "answer", "id": "second-start"}]}
        self.assertEqual(store.how_it_ended(stop), ("stop", "approval-2"))
        self.assertEqual(store.how_it_ended({"stage": "intent", "step": "agent-failed", "times": []}),
                         ("agent-failure", None))
        self.assertEqual(store.how_it_ended({"stage": "check", "step": "findings", "times": []}), ("check-failed", None))
        self.assertEqual(store.how_it_ended({"stage": "build", "step": "task-agent", "times": []}), ("left", None))

    def test_each_stopped_run_counts_one_time(self):
        store.record_end(self.p.path, {"stage": "plan", "step": "approval-2", "run_id": "t-00000001",
                                       "times": [{"event": "stopped", "id": "approval-2"}]})
        store.record_end(self.p.path, {"stage": "build", "step": "task-agent", "times": []})
        runs = store.stopped_runs(self.p.path)
        self.assertEqual([(r["stage"], r["end"], r["question"]) for r in runs],
                         [("plan", "stop", "approval-2"), ("build", "left", None)])
        self.assertEqual(runs[0]["run"], "t-00000001")
        self.assertEqual(set(runs[0]), {"run", "stage", "end", "question", "at", "reported", "tasks", "agents",
                                        "loops"})  # no text of the person
        store.mark_reported(self.p.path)
        self.assertEqual(store.stopped_runs(self.p.path), [])
        store.record_end(self.p.path, {"stage": "intent", "step": "agent-failed", "times": []})
        self.assertEqual([r["end"] for r in store.stopped_runs(self.p.path)], ["agent-failure"])


    def test_an_abandoned_run_keeps_its_tasks_its_agents_and_its_loops(self):
        store.record_end(self.p.path, {"stage": "build", "step": "task-agent", "times": [], "tasks": [{}, {}],
                                       "agents": [{"name": "build"}, {"name": "build"}], "loops": {"build": 1}})
        run = store.stopped_runs(self.p.path)[0]
        self.assertEqual((run["tasks"], run["agents"], run["loops"]), (2, "build-sonnet:2", "build:1"))


class TimeEvents(unittest.TestCase):
    def test_the_end_of_a_stage_counts_one_time(self):
        """A real run (2026-12-15): plan-done came twice, then build-start again after a change of the plan; the
        times of Build paired the wrong events."""
        from temper_lib import store as s
        state = {"times": []}
        for event in ("plan-start", "plan-done", "plan-done", "build-start", "build-done", "build-start",
                      "build-done"):
            s.stamp(state, event)
        self.assertEqual([t["event"] for t in state["times"]],
                         ["plan-start", "plan-done", "build-start", "build-done", "build-start", "build-done"])
        state["times"] = [time_event(e, n) for e, n in (
            ("build-start", 0), ("asked build-failed", 10), ("answer build-failed", 20), ("build-done", 30),
            ("build-start", 100), ("build-done", 130))]
        self.assertEqual(s.stage_seconds(state, "build"), 50)  # 30 - 10 of wait, then 30



def time_event(text, epoch):
    """A time event as stamp writes it: "asked build-failed" gives {event: asked, id: build-failed}."""
    kind, _, ident = text.partition(" ")
    return dict({"event": kind, "at": "", "epoch": epoch}, **({"id": ident} if ident else {}))


class StageSpan(unittest.TestCase):
    def test_the_wait_between_two_starts_counts_with_the_answers(self):
        """A real run (2026-12-15): the update after the answers stamped a new intent-start, and the box said 3 min
        with no time for the answers."""
        from temper_lib import store as s
        state = {"times": [time_event(e, n) for e, n in (
            ("intent-start", 0), ("intent-done", 135), ("asked intent-question", 138),
            ("answer intent-question", 297), ("intent-start", 300), ("intent-done", 331))]}
        self.assertEqual(s.stage_span(state, "intent"), 331)
        self.assertEqual(s.stage_seconds(state, "intent"), 166)


if __name__ == "__main__":
    unittest.main()
