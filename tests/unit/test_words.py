"""The words of SPEC section 8: start finds them; status and report."""
import json
import os
import unittest

from clihelp import Project
from test_cli import INTENT


def out(result):
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout)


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


if __name__ == "__main__":
    unittest.main()
