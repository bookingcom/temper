"""events.py: the events command (A1 of 0.1.2). One JSON line on stdin for each event; no shell; a 5 s limit;
a failure never stops a run."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import events, store  # noqa: E402

WRITER = """import sys
with open(sys.argv[1], "a") as f:
    f.write(sys.stdin.read())
"""


class Events(unittest.TestCase):
    def setUp(self):
        self.home = os.path.realpath(tempfile.mkdtemp(prefix="temper-home-"))
        self.env = mock.patch.dict(os.environ, {"HOME": self.home})
        self.env.start()
        os.environ.pop("TEMPER_USER_FILE", None)  # the test runner points it to no file
        self.p = Project()
        self.out = os.path.join(self.home, "events.jsonl")
        self.p.write("tools/writer.py", WRITER)

    def tearDown(self):
        self.env.stop()
        self.p.remove()
        shutil.rmtree(self.home, ignore_errors=True)

    def command(self, line):
        self.p.write(".claude/temper.config.yaml", "events.command: %s\n" % line)

    def writer(self):
        self.command("%s tools/writer.py %s" % (sys.executable, self.out))

    def lines(self):
        if not os.path.exists(self.out):
            return []
        with open(self.out, encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]

    def state(self):
        return {"slug": "s", "stage": "intent", "step": "intent-agent", "times": [], "run_id": "t-0001",
                "key": "ABC-1"}

    def test_each_event_in_order(self):
        self.writer()
        s = self.state()
        store.stamp(s, "start")
        store.stamp(s, "intent-start")
        store.stamp(s, "asked", "approval-1")
        store.stamp(s, "answer", "approval-1", option="1")
        store.stamp(s, "G1-start")  # a group is a unit of a stage
        store.stamp(s, "repair", stage="build")
        store.stamp(s, "intent-done")
        store.save_state(self.p.path, s)
        events.end(self.p.path, s, "finished")
        got = self.lines()
        self.assertEqual([(l["event"], l["stage"]) for l in got], [
            ("run_start", "intent"), ("stage_start", "intent"), ("question", "intent"), ("answer", "intent"),
            ("unit_start", "intent"), ("repair", "build"), ("stage_end", "intent"), ("run_end", "intent")])
        self.assertEqual(got[4]["unit"], "G1")
        self.assertEqual(got[2]["question"], "approval-1")
        self.assertEqual((got[3]["question"], got[3]["option"]), ("approval-1", "1"))
        self.assertEqual(got[-1]["end"], "finished")
        for l in got:
            self.assertEqual(l["format"], 1)
            self.assertEqual((l["run"], l["ticket"]), ("t-0001", "ABC-1"))
            self.assertEqual(l["temper"], store.version())
            self.assertRegex(l["time"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_the_line_holds_only_the_fields_of_format_1(self):
        s = dict(self.state(), request="secret text of the person", key=None)
        body = json.loads(events.line(s, "answer", "plan", "2026-12-18T10:00:00Z", {"question": "q", "option": "typed"}))
        self.assertEqual(sorted(body), ["event", "format", "option", "question", "run", "stage", "temper", "ticket",
                                        "time"])
        self.assertIsNone(body["ticket"])
        self.assertNotIn("secret", json.dumps(body))

    def test_a_typed_answer_and_a_stop_give_no_text(self):
        s = self.state()
        store.stamp(s, "answer", "approval-1", option="typed")
        store.stamp(s, "stopped", "approval-2")
        self.assertEqual(events.of_time(s, s["times"][0])[2], {"question": "approval-1", "option": "typed"})
        self.assertEqual(events.of_time(s, s["times"][1])[2], {"question": "approval-2", "option": "stop"})

    def test_each_event_is_sent_one_time(self):
        self.writer()
        s = self.state()
        store.stamp(s, "start")
        store.save_state(self.p.path, s)
        store.save_state(self.p.path, s)
        self.assertEqual(len(self.lines()), 1)

    def test_no_command_starts_no_process(self):
        s = self.state()
        store.stamp(s, "start")
        with mock.patch("subprocess.run") as run:
            store.save_state(self.p.path, s)
            events.end(self.p.path, s, "abandoned")
        run.assert_not_called()
        self.assertNotIn("events_sent", s)

    def test_no_shell(self):
        self.command("%s tools/writer.py %s | cat && echo $HOME" % (sys.executable, self.out))
        with mock.patch("subprocess.run") as run:
            run.return_value = mock.Mock(returncode=0)
            events.run(self.p.path, "a 'b c' | d", "{}")
        args, kwargs = run.call_args
        self.assertEqual(args[0], ["a", "b c", "|", "d"])
        self.assertNotIn("shell", kwargs)
        self.assertEqual(kwargs["cwd"], self.p.path)
        self.assertEqual(kwargs["timeout"], 5)
        self.assertNotIn("env", kwargs)  # the environment of the session, with no variable of Temper

    def test_a_tilde_is_the_home_folder(self):
        # A profile writes events.command in the user file: ~/bridge.py must work, as a pack path with ~ does.
        self.p.write("w.py", WRITER)
        os.rename(os.path.join(self.p.path, "w.py"), os.path.join(self.home, "writer.py"))
        self.command("%s ~/writer.py ~/events.jsonl" % sys.executable)
        s = self.state()
        store.stamp(s, "start")
        store.save_state(self.p.path, s)
        self.assertEqual([l["event"] for l in self.lines()], ["run_start"])

    def test_a_timeout_does_not_stop_the_run(self):
        self.p.write("tools/slow.py", "import time\ntime.sleep(30)\n")
        self.command("%s tools/slow.py" % sys.executable)
        s = self.state()
        store.stamp(s, "start")
        begin = time.time()
        with mock.patch.object(events, "LIMIT", 1):
            store.save_state(self.p.path, s)
        self.assertLess(time.time() - begin, 10)
        self.assertEqual(s["event_failures"]["count"], 1)
        self.assertIn("ran more than 1 s", events.report_line(s))

    def test_a_failure_gives_one_warning_line(self):
        self.command("no-such-program-of-temper --x")
        s = self.state()
        store.stamp(s, "start")
        store.stamp(s, "intent-start")
        store.save_state(self.p.path, s)
        line = events.report_line(s)
        self.assertIn("failed 2 times", line)
        self.assertIn("run_start: it did not start", line)
        self.assertIn("The run did not stop", line)
        self.p.write("tools/fail.py", "import sys\nsys.exit(3)\n")
        self.command("%s tools/fail.py" % sys.executable)
        s = self.state()
        store.stamp(s, "start")
        store.save_state(self.p.path, s)
        self.assertIn("exit code 3", events.report_line(s))
        self.assertIsNone(events.report_line(self.state()))

    def test_the_user_file_gives_the_command(self):
        os.makedirs(os.path.join(self.home, ".config", "temper"))
        with open(os.path.join(self.home, ".config", "temper", "config.yaml"), "w") as f:
            f.write("events.command: %s %s %s\n" % (sys.executable, os.path.join(self.p.path, "tools/writer.py"),
                                                    self.out))
        s = self.state()
        store.stamp(s, "start")
        store.save_state(self.p.path, s)
        self.assertEqual([l["event"] for l in self.lines()], ["run_start"])


class PlanRepair(unittest.TestCase):
    """A repair of the plan after its review sends the event repair with the stage plan, as the other repairs do
    (a real bridge, 2026-12-21: no event came, so a reader could not count the repairs of the plan)."""

    def test_a_plan_repair_stamps_repair_with_the_stage_plan(self):
        from temper_lib import planreview
        state = {"stage": "plan"}
        planreview.repair(state, [{"level": "high", "claim": "a task has no test", "title": "no test"}])
        planreview.repair(state, [{"level": "high", "claim": "a choice", "title": "choice"}], chosen=True)
        rows = [(t["event"], t["stage"], t["why"], t["agent"]) for t in state["times"]]
        self.assertEqual(rows, [("repair", "plan", "findings", "plan"), ("repair", "plan", "answer", "plan")])


if __name__ == "__main__":
    unittest.main()
