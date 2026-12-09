"""finish.py: the flow of Finish gives each stage the same time as its summary."""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "plugin", "scripts"))
from temper_lib import finish, store, words  # noqa: E402


def t(event, epoch):
    return {"event": event, "epoch": epoch, "at": "2026-12-04T10:00:00+0100"}


class Flow(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)

    def test_a_stage_has_the_time_of_its_summary_not_only_of_its_agents(self):
        state = {"slug": "x", "route": "bug", "findings": [], "answers": [],
                 "agents": [{"stage": "rca", "seconds": 25}, {"stage": "fix", "seconds": 16},
                            {"stage": "review", "seconds": 8}],
                 "times": [t("rca-start", 0), t("rca-done", 40), t("fix-start", 100), t("fix-done", 130),
                           t("review-start", 200), t("review-done", 210), t("review-start", 300),
                           t("review-done", 311), t("check-start", 400), t("check-done", 401)]}
        times = {stage: seconds for stage, _, seconds in finish.flow(self.root, state)}
        self.assertEqual(times["Root cause"], 40)
        self.assertEqual(times["Fix"], 30)
        self.assertEqual(times["Review"], 21)
        self.assertEqual(times["Check"], 1)

    def test_a_stage_leaves_out_the_waits_for_an_answer(self):
        """A Stop does not end the wait; the run waits until the next answer."""
        state = {"times": [t("start", 0), t("build-start", 0), t("asked build-failed", 100),
                           t("answer build-failed", 160), t("asked build-failed", 200), t("stopped build-failed", 210),
                           t("asked build-failed", 3800), t("answer build-failed", 3830), t("build-done", 3900)]}
        self.assertEqual(store.waits(state, 4000), [(100, 160), (200, 3830)])
        self.assertEqual(store.stage_seconds(state, "build"), 3900 - 60 - 3630)
        self.assertEqual(words.seconds(state, 4000), (4000 - 3690, 3690))

    def test_the_total_line(self):
        """The last line of Flow is the total time of the run."""
        state = {"slug": "x", "route": "bug", "findings": [], "answers": [], "agents": [],
                 "times": [t("start", 0), t("rca-start", 0), t("rca-done", 60), t("asked approval-1", 60),
                           t("answer approval-1", 300), t("check-start", 400), t("check-done", 540)]}
        rows = finish.flow(self.root, state, end=540)
        self.assertEqual(rows[-1], ("Total", "9 min: Temper worked 5 min, you answered in 4 min", None))



class Push(unittest.TestCase):
    """The row Push has where it went and the links; Next gives the merge link."""

    def test_the_lines_of_a_push(self):
        output = ("remote: \nremote: To create a merge request for b, visit:        \n"
                  "remote:   https://host.example/g/p/-/merge_requests/new?merge_request%5Bsource_branch%5D=b   \n"
                  "remote: \nTo https://host.example/g/p.git\n * [new branch]      b -> b\n"
                  "branch 'b' set up to track 'origin/b'.")
        lines = finish.pushed_lines("b", output)
        self.assertEqual(lines.splitlines(), [
            "pushed to origin/b", "https://host.example/g/p/-/merge_requests/new?merge_request%5Bsource_branch%5D=b"])
        self.assertEqual(finish.merge_link({"push_result": lines}), lines.splitlines()[1])
        self.assertEqual(finish.pushed_lines("b", "Everything up-to-date"), "pushed to origin/b")
        self.assertIsNone(finish.merge_link({"push_result": "pushed to origin/b"}))

    def test_the_push_options_ask_for_a_draft(self):
        """A request is a draft by default, with git only (principle 4)."""
        self.assertEqual(finish.draft_options("feat: the limit", None),
                         ["merge_request.create", "merge_request.draft", "merge_request.title=feat: the limit"])
        self.assertEqual(finish.draft_options("a\nb", "main-part-1")[-2:],
                         ["merge_request.title=a b", "merge_request.target=main-part-1"])
        self.assertTrue(finish.options_refused("fatal: the receiving end does not support push options\n"))
        self.assertFalse(finish.options_refused("fatal: repository 'x' does not exist"))

    def test_the_link_of_a_draft(self):
        output = ("remote: \nremote: View merge request for b:\n"
                  "remote:   https://host.example/g/p/-/merge_requests/12\nremote: \n"
                  "To https://host.example/g/p.git\n * [new branch]      b -> b")
        lines = finish.pushed_lines("b", output, drafted=True)
        self.assertEqual(lines.splitlines(), ["pushed to origin/b", "draft: https://host.example/g/p/-/merge_requests/12"])
        self.assertEqual(finish.merge_link({"push_result": lines}), "https://host.example/g/p/-/merge_requests/12")
        new = "remote:   https://host.example/g/p/-/merge_requests/new?x=b"
        self.assertEqual(finish.pushed_lines("b", new, drafted=True).splitlines()[1],
                         "https://host.example/g/p/-/merge_requests/new?x=b")

    def test_a_server_that_takes_the_options_but_opens_no_request(self):
        """A server can take push options and ignore them: with only a link to open a new request, or another
        link, there is no draft."""
        output = ("remote: \nremote: Create a pull request for 'b' on the host by visiting:\n"
                  "remote:      https://host.example/o/r/pull/new/b\nremote: \n"
                  "remote: A notice: https://host.example/o/r/security\nTo host.example:o/r.git\n")
        lines = finish.pushed_lines("b", output, drafted=True)
        self.assertEqual(lines.splitlines(), ["pushed to origin/b", "https://host.example/o/r/pull/new/b",
                                              "https://host.example/o/r/security"])
        self.assertFalse(finish.has_draft({"push_result": lines}))
        self.assertTrue(finish.has_draft({"push_result": "pushed to origin/b\ndraft: https://h/g/p/-/merge_requests/3"}))

    def test_the_loops_of_a_run(self):
        """Each loop is counted from the state: the person sees how often a stage ran again, and why."""
        state = {"loops": {"plan": 1, "acceptance": 2}, "repairs": [{}], "review_repairs": [{}, {}], "replans": 1}
        self.assertEqual(finish.loop_lines(state), [
            "acceptance: 2 starts again after a failed check", "plan: 1 start again after a failed check",
            "Build: 1 repair", "Review: 2 repairs", "back to Plan: 1 time (your answer)"])
        self.assertEqual(finish.loop_lines({}), [])

    def test_the_questions_to_confirm(self):
        state = {"confirm": [{"question": "Is it the same base?", "took": "Yes"}]}
        self.assertEqual(finish.confirm_lines(state), ["Is it the same base? (the run took: Yes)"])


if __name__ == "__main__":
    unittest.main()
