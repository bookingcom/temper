"""The words of start finds them; status and report."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import sys
import unittest

from clihelp import ROOT, Project, whole
from test_cli import INTENT

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))


def out(result):
    assert result.returncode == 0, result.stdout + result.stderr
    return whole(json.loads(result.stdout))


class StartOutput(unittest.TestCase):
    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.remove()

    def start(self, text):
        return self.p.run("start", "--stdin", stdin=text)

    def test_a_request_prints_the_first_action_as_next_does(self):
        first = out(self.start("add a cart limit"))
        self.assertEqual(first["action"], "agent")
        self.assertEqual(first, self.p.next())

    def test_a_word_with_text_after_it_is_a_request(self):
        first = out(self.start("status of the cart"))
        self.assertEqual(first["action"], "agent")
        self.assertIn(".temper/specs/status-of-the-cart/intent.md", first["agent"]["prompt"])

    def test_one_pair_of_quotes_around_the_whole_text_is_removed(self):
        for typed, kept in (('"hello there"', "hello there"), ("'hello'", "hello"),
                            ("\u201chello\u201d", "hello"), ('say "hi" now', 'say "hi" now'),
                            ('"a" and "b"', '"a" and "b"')):
            p = Project()
            try:
                out(p.run("start", "--stdin", stdin=typed))
                with open(p.file(".temper/state.json"), encoding="utf-8") as f:
                    self.assertEqual(json.load(f)["request"], kept, typed)
            finally:
                p.remove()

    def test_a_quoted_word_is_a_word(self):
        self.assertEqual(out(self.start('"status"'))["action"], "done")

    def test_status_with_no_run(self):
        got = out(self.start("status"))
        self.assertEqual(got, {"show": "No run is active.", "action": "done"})
        self.assertFalse(os.path.exists(self.p.file(".temper/state.json")))

    def test_a_word_is_found_with_spaces_and_a_newline(self):
        self.assertEqual(out(self.start("  status \n"))["action"], "done")

    def test_report_with_no_run_and_no_report(self):
        self.assertEqual(out(self.start("report")), {"show": "No run and no report.", "action": "done"})

    def test_report_with_no_run_prints_the_newest_report(self):
        self.p.write(".temper/specs/old/report.md", "old report")
        os.utime(self.p.file(".temper/specs/old/report.md"), (1, 1))
        self.p.write(".temper/specs/new/report.md", "new report")
        self.assertEqual(out(self.start("report"))["show"], "new report")

    def test_abandon_with_no_run(self):
        got = out(self.start("abandon"))
        self.assertEqual((got["action"], got["show"]), ("done", "No run is active."))

    def test_lite_with_text_starts_a_lite_run(self):
        got = out(self.start("lite add a button"))
        self.assertEqual((got["action"], got["agent"]["name"]), ("agent", "intent"))
        with open(self.p.file(".temper/state.json"), encoding="utf-8") as f:
            state = json.load(f)
        self.assertEqual((state["route"], state["request"], state["slug"]), ("lite", "add a button", "add-a-button"))

    def test_lite_alone_is_a_request(self):
        self.assertEqual(out(self.start("lite"))["action"], "agent")

    def test_a_word_while_a_run_is_active_does_not_need_the_lock(self):
        out(self.start("add a cart limit"))
        self.assertEqual(out(self.start("status"))["action"], "done")


class StatusAndReport(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        out(self.p.run("start", "--stdin", stdin="hello"))

    def tearDown(self):
        self.p.remove()

    def word(self, text):
        return out(self.p.run("start", "--stdin", stdin=text))["show"]

    def to_approval(self):
        self.p.write(".temper/specs/hello/intent.md", INTENT)
        self.assertEqual(self.p.run("agent-done", "intent").returncode, 0)
        return self.p.next()

    def test_status_while_the_agent_runs(self):
        show = self.word("status")
        self.assertIn("hello", show)
        self.assertIn("Stage     Intent", show)
        self.assertIn("the agent intent", show)
        self.assertIn("No summary yet.", show)

    def test_status_at_a_question_shows_its_id_and_the_last_summary(self):
        summary = self.to_approval()["show"]
        show = self.word("status")
        self.assertIn("the question approval-1", show)
        self.assertIn(summary, show)

    def test_status_after_stop_names_the_question_that_waits(self):
        self.to_approval()
        self.p.run("answer", "approval-1", "3")
        self.p.run("answer", "approval-1", "4")
        self.p.next()
        self.assertIn("the question approval-1", self.word("status"))

    def test_status_before_the_stop_is_shown_names_the_question(self):
        self.to_approval()
        self.p.run("answer", "approval-1", "3")
        self.p.run("answer", "approval-1", "4")
        self.assertIn("the question approval-1", self.word("status"))

    def test_the_question_that_waits_is_in_the_state(self):
        self.to_approval()
        with open(self.p.file(".temper/state.json")) as f:
            self.assertEqual(json.load(f)["waiting"], "approval-1")

    def test_report_so_far_has_the_request_route_stage_answers_and_times(self):
        self.to_approval()
        self.assertEqual(self.p.run("answer", "approval-1", "3").returncode, 0)
        show = self.word("report")
        for part in ("hello", "Route", "full", "Stage", "approval-1: More", "Time worked", "Time waited"):
            self.assertIn(part, show)

    def test_status_and_report_change_nothing(self):
        self.to_approval()
        with open(self.p.file(".temper/state.json")) as f:
            before = f.read()
        self.word("status")
        self.word("report")
        with open(self.p.file(".temper/state.json")) as f:
            self.assertEqual(f.read(), before)


class Gaps(unittest.TestCase):
    """A real run (2026-12-16): the laptop slept 3 hours during Build; the report names the gap."""

    def test_a_long_time_with_no_step_and_no_run_is_named(self):
        import time as t
        from temper_lib import words
        base = t.mktime(t.strptime("2026-12-16T16:00:00", "%Y-%m-%dT%H:%M:%S"))
        state = {"slug": "s", "times": [{"event": "start", "epoch": base}, {"event": "build-start",
                                                                              "epoch": base + 60}]}
        records = [{"run": "s", "at": "2026-12-16T16:25:00+0100", "seconds": 20},
                   {"run": "s", "at": "2026-12-16T19:37:00+0100", "seconds": 540},
                   {"run": "other", "at": "2026-12-16T18:00:00+0100", "seconds": 5}]
        end = base + 3 * 3600 + 40 * 60
        self.assertEqual(words.gap_line(state, records, end), "- Gaps: 3 h 3 min with no step and no test run "
                         "(16:25 to 19:28): the computer slept, or an agent waited. The time worked counts them.")

    def test_a_wait_for_an_answer_is_no_gap(self):
        from temper_lib import words
        state = {"slug": "s", "times": [{"event": "start", "epoch": 0.0},
                                        {"event": "asked", "id": "approval-1", "epoch": 100.0},
                                        {"event": "answer", "id": "approval-1", "epoch": 9000.0}]}
        self.assertIsNone(words.gap_line(state, [], 9100.0))


if __name__ == "__main__":
    unittest.main()
