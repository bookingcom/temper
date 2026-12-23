"""terminal.py: the stage count of a route."""
import isolate  # noqa: F401  (first: no test reads the user file)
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

    def test_the_questions_of_the_intent_are_not_the_approval(self):
        """A real run (2026-12-15): while the questions waited, the row said "your approval \u25b6"."""
        self.assertEqual(self.rows(stage="intent", step="intent-question")[1],
                         " Intent    write \u2713 \u203a checks \u2713 \u203a your answers \u25b6 \u203a your approval")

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
        self.assertEqual(rows[-1], " Build     G1 \u2713 \u203a G2 \u25b6 \u203a G3")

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



class StartFor(unittest.TestCase):
    """A real run (2026-12-15): the update of the intent after the answers and the change of the plan after Build
    showed the same start line as the first start."""

    def test_the_start_line_says_why_the_agent_starts_again(self):
        from temper_lib import flow
        cases = [({"stage": "intent"}, "Intent"),
                 ({"stage": "intent", "start_for": {"kind": "answers", "n": 3}}, "Intent · update for your 3 answers"),
                 ({"stage": "intent", "start_for": {"kind": "answers", "n": 1}}, "Intent · update for your 1 answer"),
                 ({"stage": "plan", "start_for": {"kind": "replan"}}, "Plan · change for your text (after Build)"),
                 ({"stage": "plan", "start_for": {"kind": "change"}}, "Plan · change for your text"),
                 ({"stage": "plan", "plan_repair": 2}, "Plan · repair for 2 blocking findings of the review")]
        for state, title in cases:
            self.assertEqual(flow._start_where(state)[0], title, state)

    def test_a_start_after_failed_checks_says_how_many(self):
        """A real run (2026-12-15): the plan agent started again for a failed check with only "the last start
        took 10 min" on its start line."""
        from temper_lib import flow
        state = {"stage": "plan", "attempts": 0}
        flow._failed(state, ["T6 names a file that is not a file of its group G2"])
        self.assertEqual(flow._start_where(state)[0], "Plan · again for 1 failed check")
        flow._passed(state, "approval-2")
        self.assertEqual(flow._start_where(state)[0], "Plan")
        review = {"stage": "review", "attempts": 0}
        flow._failed(review, ["a"], "plan-review", "plan-review.json")  # another agent than the agent of the stage: no change
        self.assertNotIn("start_for", review)

    def test_a_step_that_runs_only_with_a_blocking_finding_says_so(self):
        """A real run (2026-12-15): the row showed "repair › review again" before the review ran."""
        names = [n for n, _ in terminal.stage_steps({"stage": "plan", "step": "plan-review-agent", "plan_round": 1})]
        self.assertEqual(names, ["write", "checks", "review", "repair (if needed)", "review again (if needed)",
                                 "your approval"])
        names = [n for n, _ in terminal.stage_steps({"stage": "plan", "step": "plan-agent", "plan_repair": 1})]
        self.assertIn("repair", names)
        names = [n for n, _ in terminal.stage_steps({"stage": "review", "step": "review-agent"})]
        self.assertEqual(names, ["review", "repair (if needed)", "review again (if needed)"])


class StageTime(unittest.TestCase):
    def test_the_time_of_temper_and_the_time_with_your_answers(self):
        """A real run (2026-12-15): "Stage 1 of 6 ... 3 min" counted only the work; the stage took 23 min with the
        answers of the person."""
        box = terminal.summary("Intent", 1, 6, "intent", "sonnet", (180, 1380), "x", [], [], "next")
        self.assertIn(" Stage 1 of 6      agent: intent (sonnet)      3 min, 23 min with your answers\n", box)
        box = terminal.summary("Intent", 1, 6, "intent", "sonnet", (180, 200), "x", [], [], "next")
        self.assertIn("agent: intent (sonnet)      3 min\n", box)


class LongPath(unittest.TestCase):
    def test_a_long_path_in_the_row_decide_breaks_at_a_slash(self):
        """A real run (2026-12-15): long paths of the row Decide went past the width of the box."""
        line = "[record] the new record supersedes api/src/test/java/com/example/shop/api/cart/checkout/Contract.md"
        lines = terminal.wrap(line, 2)
        self.assertTrue(all(len(p) <= terminal.WIDTH for p in lines), lines)
        self.assertTrue(lines[0].endswith("/") or lines[1].lstrip().startswith("api/"), lines)

    def test_a_long_file_name_breaks_at_a_hyphen_inside_the_box(self):
        """A real run (2026-12-15): a file name of 68 characters in the row Records went past the box."""
        name = "changes docs/decisions/0018-map-each-cart-line-to-one-price-rule-and-keep-the-old-one.md"
        lines = terminal.wrap(name, 2)
        self.assertTrue(all(len(p) <= terminal.WIDTH for p in lines), lines)
        self.assertEqual("".join(p.strip() for p in lines).replace("changes", "changes "), name)
        self.assertTrue(any(p.endswith("-") for p in lines), lines)


if __name__ == "__main__":
    unittest.main()
