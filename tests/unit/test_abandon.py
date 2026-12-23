"""Abandon and second-start."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import time
import unittest

from clihelp import Project, whole
from test_cli import INTENT

ABANDON = ["Yes", "No"]
SECOND = ["Continue the run hello", "Abandon it and start the new one", "Stop"]


def out(result):
    assert result.returncode == 0, result.stdout + result.stderr
    return whole(json.loads(result.stdout))


class Base(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.p.write("Makefile", "test:\n\t@sleep 30\n")
        out(self.p.run("start", "--stdin", stdin="hello"))
        self.p.next()
        self.p.write(".temper/specs/hello/intent.md", INTENT)
        self.assertEqual(self.p.run("agent-done", "intent").returncode, 0)
        self.approval = self.p.next()

    def tearDown(self):
        self.p.remove()

    def start(self, text):
        return out(self.p.run("start", "--stdin", stdin=text))

    def answer(self, qid, n):
        result = self.p.run("answer", qid, str(n))
        self.assertEqual(result.returncode, 0, result.stdout)


class Abandon(Base):
    def test_abandon_asks(self):
        got = self.start("abandon")
        self.assertEqual(got["action"], "ask")
        self.assertEqual(got["ask"]["id"], "abandon")
        self.assertEqual(got["ask"]["question"], "Abandon the run hello? Its commits, its branch and its files stay.")
        self.assertEqual([o["label"] for o in got["ask"]["options"]], ABANDON)

    def test_abandon(self):
        self.start("abandon")
        self.answer("abandon", 1)
        got = self.p.next()
        self.assertEqual(got["action"], "done")
        self.assertIn("abandoned", got["show"])
        for rel in ("state.json", "lock", "gates.json", "ledger.jsonl", "baseline.json"):
            self.assertFalse(os.path.exists(self.p.file(".temper/" + rel)), rel)
        self.assertTrue(os.path.exists(self.p.file(".temper/specs/hello/intent.md")))
        self.assertEqual(self.p.next()["action"], "done")
        self.assertEqual(self.start("other")["action"], "agent")

    def test_abandon_stops_a_baseline_that_runs(self):
        with open(self.p.file(".temper/baseline.json")) as f:
            pid = None
            for _ in range(50):
                f.seek(0)
                pid = json.load(f).get("pid")
                if pid:
                    break
                time.sleep(0.1)
        self.assertTrue(pid)
        self.start("abandon")
        self.answer("abandon", 1)
        self.p.next()
        time.sleep(0.3)
        self.assertRaises(ProcessLookupError, os.kill, pid, 0)

    def test_no_continues_the_run_at_its_question(self):
        self.start("abandon")
        self.answer("abandon", 2)
        self.assertEqual(self.p.next()["ask"], self.approval["ask"])
        self.assertTrue(os.path.exists(self.p.file(".temper/state.json")))

    def test_the_question_that_waits_is_abandon(self):
        self.start("abandon")
        self.assertNotEqual(self.p.run("answer", "approval-1", "1").returncode, 0)
        self.assertEqual(self.p.next()["ask"]["id"], "abandon")
        self.assertIn("the question abandon", self.start("status")["show"])


class SecondStart(Base):
    def test_second_start(self):
        got = self.start("Add a goodbye")
        self.assertEqual(got["ask"]["id"], "second-start")
        self.assertEqual([o["label"] for o in got["ask"]["options"]], SECOND)
        self.assertEqual(self.p.next(), got)

    def test_continue(self):
        self.start("Add a goodbye")
        self.answer("second-start", 1)
        self.assertEqual(self.p.next()["ask"], self.approval["ask"])

    def test_abandon_it_and_start_the_new_one(self):
        self.start("Add a goodbye")
        self.answer("second-start", 2)
        got = self.p.next()
        self.assertEqual(got, {"show": "The run hello is abandoned. Its commits, its branch and its files stay.",
                               "action": "show"})
        got = self.p.next()
        self.assertEqual(got["action"], "agent")
        self.assertIn(".temper/specs/add-a-goodbye/intent.md", got["agent"]["prompt"])
        with open(self.p.file(".temper/state.json")) as f:
            self.assertEqual(json.load(f)["slug"], "add-a-goodbye")
        self.assertTrue(os.path.exists(self.p.file(".temper/specs/hello/intent.md")))

    def test_stop(self):
        self.start("Add a goodbye")
        self.answer("second-start", 3)
        self.assertEqual(self.p.next()["action"], "done")
        self.assertEqual(self.p.next()["ask"], self.approval["ask"])

    def test_a_waiting_question_is_not_replaced(self):
        self.start("Add a goodbye")
        self.assertEqual(self.start("abandon")["ask"]["id"], "second-start")


if __name__ == "__main__":
    unittest.main()


class HowItEnded(unittest.TestCase):
    """runs.jsonl after an abandon of a real run: the step before abandon decides how it ended."""

    def setUp(self):
        self.p = Project()
        out(self.p.run("start", "--stdin", stdin="hello"))

    def tearDown(self):
        self.p.remove()

    def runs(self):
        with open(self.p.file(".temper/runs.jsonl")) as f:
            return [json.loads(line) for line in f]

    def test_an_abandon_at_agent_failed_is_an_agent_failure(self):
        self.p.next()
        self.p.run("agent-done", "intent")
        self.p.next()
        self.p.run("agent-done", "intent")
        self.assertEqual(self.p.next()["ask"]["id"], "agent-failed")
        out(self.p.run("start", "--stdin", stdin="abandon"))
        self.assertEqual(self.p.run("answer", "abandon", "1").returncode, 0)
        self.assertEqual(self.p.next()["action"], "done")
        self.assertEqual([(r["stage"], r["end"]) for r in self.runs()], [("intent", "agent-failure")])

    def test_an_abandon_at_an_agent_is_left(self):
        self.p.next()
        out(self.p.run("start", "--stdin", stdin="abandon"))
        self.assertEqual(self.p.run("answer", "abandon", "1").returncode, 0)
        self.p.next()
        self.assertEqual([(r["stage"], r["end"]) for r in self.runs()], [("intent", "left")])


class HandOff(Base):
    """handoff: the run ends, the lock and the commit gate open, and the record stays with the open findings
    (a real run, 2026-12-21: after Stop the commit gate stayed shut, and only abandon was left)."""

    def runs(self):
        with open(self.p.file(".temper/runs.jsonl")) as f:
            return [json.loads(line) for line in f]

    def test_handoff_asks(self):
        got = self.start("handoff")
        self.assertEqual(got["ask"]["id"], "handoff")
        self.assertEqual([o["label"] for o in got["ask"]["options"]], ["Yes", "No"])

    def test_handoff_ends_the_run_and_keeps_the_record(self):
        state_file = self.p.file(".temper/state.json")
        with open(state_file) as f:
            state = json.load(f)
        state.setdefault("findings", []).append({"number": 1, "level": "high", "file": "a.sh", "line": 3,
                                                 "claim": "a guard of the repository fails", "status": "open",
                                                 "reason": None, "source": "review"})
        with open(state_file, "w") as f:
            json.dump(state, f)
        with open(self.p.file(".temper/gates.json"), "w") as f:
            json.dump({"rows": [{"stage": "review", "check": "no open finding that blocks", "result": "fail"}]}, f)
        self.start("handoff")
        self.answer("handoff", 1)
        got = self.p.next()
        self.assertEqual(got["action"], "done")
        self.assertIn("handed off", got["show"])
        for rel in ("state.json", "lock", "gates.json"):
            self.assertFalse(os.path.exists(self.p.file(".temper/" + rel)), rel)
        with open(self.p.file(".temper/specs/hello/report.md")) as f:
            report = f.read()
        self.assertIn("## Handed to a person", report)
        self.assertIn("#1 [high]", report)
        self.assertIn("[fail] no open finding that blocks", report)
        self.assertTrue(os.path.exists(self.p.file(".temper/specs/hello/intent.md")))
        self.assertEqual([r["end"] for r in self.runs()], ["handoff"])
        self.assertEqual(self.start("other")["action"], "agent")

    def test_no_handoff_without_a_run(self):
        self.p.run("start", "--stdin", stdin="abandon")
        self.answer("abandon", 1)
        self.p.next()
        self.assertEqual(self.start("handoff")["show"], "No run is active.")

    def test_the_commit_gate_names_handoff(self):
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "..", "..", "plugin", "scripts", "temper_lib", "install.py")) as f:
            self.assertIn("/temper:temper handoff", f.read())
