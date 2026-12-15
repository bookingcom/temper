"""terminal.py: the stage count of a route."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "plugin", "scripts"))
from temper_lib import terminal  # noqa: E402


class Terminal(unittest.TestCase):
    def test_stage_count(self):
        self.assertEqual(terminal.stage_number({"route": "full"}, "review"), (4, 6))
        self.assertEqual(terminal.stage_number({"route": "bug"}, "rca"), (1, 5))
        self.assertEqual(terminal.stage_number({"route": "bug"}, "fix"), (2, 5))
        self.assertEqual(terminal.stage_number({"route": "bug"}, "finish"), (5, 5))
        self.assertEqual(terminal.stage_number({}, "intent"), (1, 6))

    def test_a_word_longer_than_a_line_breaks_after_a_dot_or_a_slash(self):
        lines = terminal.wrap("test: %s" % "python3 -m unittest tests.test_cart.CartTest.test_the_same_code_two_times_counts_one_time", 2)
        self.assertEqual(lines, ["test: python3 -m unittest", "  tests.test_cart.CartTest.",
                                 "  test_the_same_code_two_times_counts_one_time"])
        self.assertTrue(all(len(line) <= terminal.WIDTH for line in lines))

    def test_a_box_names_its_stage_and_count(self):
        box = terminal.summary("Fix", 2, 5, "fix", "sonnet", 70, "commit abc: 1 file", [("pass", "x")], [], "Review")
        self.assertTrue(box.startswith("━━ Temper · Fix · done ━━\n Stage 2 of 5      agent: fix (sonnet)      1 min"))


class Where(unittest.TestCase):
    """Where the run is, under each start line of an agent: the stages of the route, then the steps of the stage
    of now. A real run, 2026-12-14: the person saw the same start line for the plan and for its repair."""
    def rows(self, **state):
        return terminal.where(dict({"route": "full"}, **state))

    def test_intent(self):
        self.assertEqual(self.rows(stage="intent", step="intent-agent"), [
            " Path      Intent \u25b6 \u203a Plan \u203a Build \u203a Review \u203a Check \u203a Finish",
            " Intent    write \u25b6 \u203a checks \u203a your approval"])

    def test_plan_repair_and_second_review(self):
        reviews = [{"round": 1, "findings": []}]
        repair = self.rows(stage="plan", step="plan-agent", plan_repair=1, plan_round=1, plan_reviews=reviews)
        self.assertEqual(repair, [" Path      Intent \u2713 \u203a Plan \u25b6 \u203a Build \u203a Review \u203a "
                                  "Check \u203a Finish",
                                  " Plan      write \u2713 \u203a checks \u2713 \u203a review \u2713 \u203a repair "
                                  "\u25b6 \u203a review again \u203a",
                                  "           your approval"])
        longest = self.rows(stage="check", step="check-run")[0]  # Check: each stage before it has a mark
        self.assertLessEqual(len(longest), terminal.QUESTION_WIDTH)
        again = self.rows(stage="plan", step="plan-review-agent", plan_round=2, plan_reviews=reviews)
        self.assertIn("review again \u25b6", " ".join(again))
        skipped = self.rows(stage="plan", step="plan-agent", plan_review_skipped="not run: a small plan")
        self.assertEqual(skipped[-1], " Plan      write \u25b6 \u203a checks \u203a your approval")

    def test_build_marks_each_group(self):
        groups = [{"id": "G1", "status": "done"}, {"id": "G2", "status": "open"}, {"id": "G3", "status": "open"}]
        rows = self.rows(stage="build", step="task-agent", build_started=True, group="G2", groups=groups)
        self.assertEqual(rows[-1], " Build     acceptance tests \u2713 \u203a G1 \u2713 \u203a G2 \u25b6 \u203a G3")

    def test_review_repair_and_the_bug_route(self):
        rows = self.rows(stage="review", step="review-repair-agent", review_repairs=[{"n": 1}])
        self.assertEqual(rows[-1], " Review    review \u2713 \u203a repair \u25b6 \u203a review again")
        bug = terminal.where({"route": "bug", "stage": "fix", "step": "fix-agent"})
        self.assertEqual(bug, [" Path      Root cause \u2713 \u203a Fix \u25b6 \u203a Review \u203a Check \u203a "
                               "Finish"])  # the bug run: one step for Fix, so no row of steps

    def test_the_last_start_shows_from_one_minute(self):
        state = {"stage": "plan", "agents": [{"name": "plan", "stage": "plan", "seconds": 641.4}]}
        self.assertEqual(terminal.start_line("Plan", "plan", "opus", state=state),
                         "Temper · Plan · agent: plan (opus) · the last start took 11 min · started")
        state["agents"][0]["seconds"] = 20
        self.assertEqual(terminal.start_line("Plan", "plan", "opus", state=state),
                         "Temper · Plan · agent: plan (opus) · started")



if __name__ == "__main__":
    unittest.main()
