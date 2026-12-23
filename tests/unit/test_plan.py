"""plan.md: its groups, tasks and scenarios, and the four checks of Plan."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import subprocess
import sys
import unittest

from clihelp import Project

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "plugin", "scripts"))
from temper_lib import plan, repo  # noqa: E402

PLAN = """# Plan: the quantity limit

- Request: Limit the quantity
- Date: 2026-11-29
- Status: draft

## Request
Limit the quantity of one item in a cart to 10.

## Groups

### G1: the limit rule
- Files: `cart/limit.py`, `tests/test_limit.py`
- Check: `python3 -m unittest tests.test_limit`

#### T1: the limit of 10
- Files: `cart/limit.py`, `tests/test_limit.py`
- Test: `python3 -m unittest tests.test_limit`
- Does: a function that refuses an 11th unit.

### G2: the cart uses the rule
- Files: `cart/cart.py`, `tests/test_cart.py`, `tests/__init__.py`
- Check: `python3 -m unittest tests.test_cart`

#### T2: the cart refuses an 11th unit
- Files: `cart/cart.py`, `tests/test_cart.py`
- Test: `python3 -m unittest tests.test_cart`

#### T3: the cart stays as it was
- Files: `cart/cart.py`, `tests/test_cart.py`, `tests/__init__.py`
- Test: `python3 -m unittest tests.test_cart.Stays`

## Scenarios

### AC-01: completed by G2
- S1: an 11th unit fails
  - Then: add raises an error that names the limit of 10
  - Test: `python3 -m unittest tests.test_cart`

### AC-02: completed by G2
- S2: the cart stays as it was
  - Then: the quantity is 10 after the error
  - Test: `python3 -m unittest tests.test_cart.Stays`

## Sources
- cart/ [confirmed]: read each file
- the README [confirmed]: no rule about limits found
"""
IDS = [("AC-01", "unit test"), ("AC-02", "unit test")]


def rows(text, criteria=IDS):
    return dict((row, result) for result, row in plan.rows(plan.parse(text), criteria))


class Parse(unittest.TestCase):
    def test_groups_tasks_and_scenarios(self):
        found = plan.parse(PLAN)
        self.assertEqual([g["id"] for g in found["groups"]], ["G1", "G2"])
        self.assertEqual(found["groups"][1]["title"], "the cart uses the rule")
        self.assertEqual(found["groups"][0]["check"], "python3 -m unittest tests.test_limit")
        self.assertEqual([t["id"] for t in found["groups"][1]["tasks"]], ["T2", "T3"])
        self.assertEqual(found["groups"][1]["tasks"][0]["files"], ["cart/cart.py", "tests/test_cart.py"])
        self.assertEqual(found["criteria"]["AC-02"]["group"], "G2")
        self.assertEqual(found["criteria"]["AC-01"]["scenarios"][0]["then"],
                         "add raises an error that names the limit of 10")
        self.assertEqual(plan.files(found), ["cart/limit.py", "tests/test_limit.py", "cart/cart.py",
                                             "tests/test_cart.py", "tests/__init__.py"])

    def test_the_form_that_agent_done_needs(self):
        self.assertEqual(plan.form_problems(PLAN), [])
        self.assertEqual(plan.form_problems(None), ["plan.md does not exist"])
        no_groups = PLAN.replace("### G1", "### X1").replace("### G2", "### X2")
        self.assertIn("plan.md has no group (### G1: <title>)", plan.form_problems(no_groups))
        no_scenarios = PLAN.split("## Scenarios")[0]
        self.assertIn("plan.md has no section: Scenarios", plan.form_problems(no_scenarios))

    def test_a_source_that_is_not_confirmed_is_refused(self):
        """A real run (2026-12-08): the plan listed a field of an outside API as missing, and the code used a guess."""
        found = plan.parse(PLAN)
        self.assertEqual(plan.text_problems(PLAN, found, [], ["docs/decisions"]), [])
        text = PLAN + "- the shape of the rates field [unconfirmed]: needed for the cap\n"
        self.assertEqual([r for r, _ in plan.text_problems(text, found, [], ["docs/decisions"])], [plan.ROW_SOURCES])
        self.assertEqual(plan.text_rows(plan.text_problems(text, found, [], ["docs/decisions"])),
                         [("fail", plan.ROW_SOURCES), ("pass", plan.ROW_RECORDS)])

    def test_a_test_replaced_on_purpose_is_a_declared_line(self):
        """A real run (2026-12-16): the plan named three replaced tests in free words, the guard could not read
        them, and a repair renamed new tests back to the old names."""
        text = PLAN.replace("#### T2: the cart refuses an 11th unit\n- Files: `cart/cart.py`, `tests/test_cart.py`",
                            "#### T2: the cart refuses an 11th unit\n- Files: `cart/cart.py`, `tests/test_cart.py`\n"
                            "- Replaces: `CartTest.anyQuantityIsTaken`: the limit makes it wrong\n"
                            "- Replaces: CartTest.other because it goes")
        found = plan.parse(text)
        self.assertEqual(plan.replaced(found), [("T2", "CartTest.anyQuantityIsTaken", "the limit makes it wrong")])
        problems = [p for _, p in plan.problems(found, [])]
        self.assertIn("T2 has the line - Replaces: CartTest.other because it goes; the form is ``- Replaces: "
                      "`<Class>.<method>`: <why>``, one line for each test that the task replaces on purpose", problems)

    def test_each_line_of_sources_and_choices_has_a_closed_tag(self):
        """Temper reads the tag of a line, never its words: "missing" in the words is not a tag, and a line with no
        tag fails the form that agent-done needs."""
        self.assertEqual(plan.tag_problems(PLAN), [])
        for line in ("- cart/: read each file", "- cart/ [Confirmed]: x", "- cart/ [missing]: x",
                     "- cart/ [confirmed] x"):
            text = PLAN.replace("- cart/ [confirmed]: read each file", line)
            self.assertEqual(len(plan.tag_problems(text)), 1, line)
            self.assertEqual(plan.text_problems(text, plan.parse(text), [], ["docs/decisions"]), [], line)
        choices = "## Choices\n- [design]: one guard\n- [record]: a new record\n- [cost]: one more call\n" \
                  "- [note]: build G2 first\n"
        self.assertEqual(plan.tag_problems(choices), [])
        self.assertEqual(plan.choices(choices), ["one guard", "a new record", "one more call"])
        self.assertEqual(plan.choices(choices, plan.CHOICE_KINDS)[-1], "build G2 first")
        for line in ("- one guard: the intent leaves it", "- [choice]: x", "- [Design]: x", "- design: x"):
            self.assertEqual(len(plan.tag_problems("## Choices\n%s\n" % line)), 1, line)
            self.assertEqual(plan.choices("## Choices\n%s\n" % line), [], line)

    def test_a_new_decision_record_needs_a_file_in_a_decision_folder(self):
        found = plan.parse(PLAN)
        problems = plan.text_problems(PLAN, found, ["Base the credit on the the payment service amount"], ["docs/decisions"])
        self.assertEqual([r for r, _ in problems], [plan.ROW_RECORDS])
        found["groups"][0]["files"].append("docs/decisions/0020-base-the-credit.md")
        self.assertEqual(plan.text_problems(PLAN, found, ["Base the credit on the the payment service amount"],
                                            ["docs/decisions"]), [])


class PlanChecks(unittest.TestCase):
    def test_a_new_entry_point_is_in_a_group(self):
        """The plan uses the entry points of the intent."""
        found = plan.parse(PLAN)
        crit = IDS
        self.assertEqual(plan.problems(found, crit, [("save_cart", "cart/store.py", True)]),
                         [("each file is in one group", "the new entry point save_cart of the intent is in "
                           "cart/store.py, a file that is in no group")])
        self.assertEqual(plan.problems(found, crit, [("Cart.add", "cart/store.py", False)]), [])

    def test_each_row(self):
        self.assertEqual(set(rows(PLAN).values()), {"pass"})
        self.assertEqual(len(plan.ROWS), 4)

    def test_a_task_with_no_test_command_fails(self):
        text = PLAN.replace("- Test: `python3 -m unittest tests.test_limit`\n", "")
        self.assertEqual(rows(text)[plan.ROW_TASKS], "fail")

    def test_a_task_file_outside_its_group_fails(self):
        text = PLAN.replace("- Files: `cart/cart.py`, `tests/test_cart.py`\n",
                            "- Files: `cart/cart.py`, `cart/limit.py`\n", 1)
        reasons = [r for row, r in plan.problems(plan.parse(text), IDS) if row == plan.ROW_TASKS]
        self.assertEqual(reasons, ["T2 names cart/limit.py, a file that is not a file of its group G2"])

    def test_a_criterion_with_no_scenario_fails(self):
        text = PLAN.split("### AC-02")[0]
        found = plan.problems(plan.parse(text), IDS)
        self.assertIn((plan.ROW_CRITERIA, "AC-02 has no scenario (### AC-02: completed by G<n>)"), found)

    def test_a_criterion_with_an_unknown_group_fails(self):
        text = PLAN.replace("### AC-02: completed by G2", "### AC-02: completed by G7")
        self.assertEqual(rows(text)[plan.ROW_CRITERIA], "fail")

    def test_a_by_hand_criterion_has_the_test_line_by_hand(self):
        by_hand = [("AC-01", "unit test"), ("AC-02", "by hand")]
        text = PLAN.replace("`python3 -m unittest tests.test_cart.Stays`\n\n## Sources", "by hand\n\n## Sources")
        self.assertEqual(rows(text, by_hand)[plan.ROW_CRITERIA], "pass")
        self.assertEqual(rows(text)[plan.ROW_CRITERIA], "fail")
        self.assertEqual(rows(PLAN, by_hand)[plan.ROW_CRITERIA], "fail")

    def test_a_file_in_two_groups_fails(self):
        text = PLAN.replace("`cart/cart.py`, `tests/test_cart.py`, `tests/__init__.py`",
                            "`cart/cart.py`, `tests/test_cart.py`, `tests/__init__.py`, `cart/limit.py`", 1)
        reasons = [r for row, r in plan.problems(plan.parse(text), IDS) if row == plan.ROW_FILES]
        self.assertEqual(reasons, ["cart/limit.py is in more than one group: G1, G2"])

    def test_a_group_with_no_check_command_fails(self):
        text = PLAN.replace("- Check: `python3 -m unittest tests.test_cart`\n", "")
        self.assertEqual(rows(text)[plan.ROW_CHECK], "fail")

    def test_a_task_file_with_the_name_of_an_acceptance_test_fails(self):
        """A real run: a task named a test file, and the acceptance agent wrote its protected test at that path."""
        text = PLAN.replace("tests/test_cart.py", "tests/test_cart_acceptance.py")
        reasons = [r for row, r in plan.problems(plan.parse(text), IDS) if row == plan.ROW_TASKS]
        self.assertIn("T2 names tests/test_cart_acceptance.py, a file with the name of an acceptance test: only the "
                      "acceptance agent writes such a file; give the task file another name", reasons)
        self.assertEqual(rows(PLAN)[plan.ROW_TASKS], "pass")

    def test_a_task_file_that_is_an_acceptance_test_of_the_run_fails(self):
        reasons = [r for row, r in plan.problems(plan.parse(PLAN), IDS, acceptance_paths=["tests/test_cart.py"])
                   if row == plan.ROW_TASKS]
        self.assertIn("T2 names tests/test_cart.py, an acceptance test of this run: no task changes it", reasons)


GUARDED = PLAN.replace("- Test: `python3 -m unittest tests.test_cart.Stays`",
                       "- Test: `python3 -m unittest tests.test_cart.Stays`\n- Guard: the cart keeps its rule as it is")


class Guard(unittest.TestCase):
    def test_a_guard_task(self):
        tasks = plan.tasks(plan.parse(GUARDED))
        self.assertEqual([t["guard"] for t in tasks], [None, None, "the cart keeps its rule as it is"])

    def test_the_flow_shows_guard(self):
        self.assertIn("   T3 the cart stays as it was (3 files, guard)", plan.flow(plan.parse(GUARDED)))


class Flow(unittest.TestCase):
    def test_ascii(self):
        self.assertEqual(plan.flow(plan.parse(PLAN)), [
            "G1 the limit rule",
            "\u2502  T1 the limit of 10 (2 files)",
            "\u2502  check: python3 -m unittest tests.test_limit",
            "\u25bc",
            "G2 the cart uses the rule",
            "   T2 the cart refuses an 11th unit (2 files)",
            "   T3 the cart stays as it was (3 files)",
            "   check: python3 -m unittest tests.test_cart",
            "   completes AC-01, AC-02"])

    def test_long_lines_wrap_to_the_width(self):
        long = PLAN.replace("the cart uses the rule", "the cart uses the rule of the limit in each place of the shop")
        lines = plan.flow(plan.parse(long), 40)
        self.assertTrue(all(len(l) <= 40 for l in lines), lines)
        at = lines.index("G2 the cart uses the rule of the limit")
        self.assertEqual(lines[at + 1], "   in each place of the shop")

    def test_at_most_four_tasks_for_each_group(self):
        many = PLAN.replace("#### T3: the cart stays as it was", "#### T4: a\n- Files: `cart/cart.py`\n\n"
                            "#### T5: b\n- Files: `cart/cart.py`\n\n#### T6: c\n- Files: `cart/cart.py`\n\n"
                            "#### T3: the cart stays as it was")
        self.assertIn("   and 1 more task", plan.flow(plan.parse(many)))

    def test_a_large_task_shows_also_after_the_first_four(self):
        big = ", ".join("`cart/f%d.py`" % i for i in range(13))
        many = PLAN.replace("#### T3: the cart stays as it was", "#### T4: a\n- Files: `cart/cart.py`\n\n"
                            "#### T5: b\n- Files: `cart/cart.py`\n\n#### T6: c\n- Files: %s\n\n"
                            "#### T3: the cart stays as it was" % big)
        lines = plan.flow(plan.parse(many))
        self.assertIn("   T6 c (13 files, large)", lines)
        self.assertIn("   and 1 more task", lines)
        self.assertEqual(plan.LARGE_TASK_FILES, 12)

    def test_proves(self):
        self.assertEqual(plan.proves(plan.parse(PLAN)), "2 scenarios for 2 criteria, 0 by hand")

    def test_nested_design_items_that_end_with_a_period_get_no_semicolon(self):
        text = PLAN + "\n## Design\n- G1 changes:\n  - `find` takes the type.\n  - `Row` gets the type.\n"
        self.assertEqual(plan.design(text), ["G1 changes: `find` takes the type. `Row` gets the type."])

    def test_design_lines(self):
        self.assertEqual(plan.design(PLAN), [])
        text = PLAN + "\n## Design\n- One constant `MAX = 10`.\n- The checks come first.\n- A third.\n"
        self.assertEqual(plan.design(text, 2), ["One constant `MAX = 10`.", "The checks come first.",
                                                "and 1 more in plan.md"])
        text = PLAN + "\n## Design\n- The functions are:\n  - `save_cart(cart)`\n  - `load_cart(id)`\n- Two.\n"
        self.assertEqual(plan.design(text, 2), ["The functions are: `save_cart(cart)`; `load_cart(id)`", "Two."])

    def test_mermaid(self):
        self.assertEqual(plan.mermaid(plan.parse(PLAN.replace("the limit rule", 'the "limit" rule'))), [
            "flowchart TD",
            '  subgraph G1["G1 the \'limit\' rule"]',
            '    T1["T1 the limit of 10"]',
            "  end",
            '  subgraph G2["G2 the cart uses the rule"]',
            '    T2["T2 the cart refuses an 11th unit"]',
            '    T3["T3 the cart stays as it was"]',
            "  end",
            "  G1 --> G2",
            "  G2 -.-> AC01([AC-01])",
            "  G2 -.-> AC02([AC-02])"])

    def test_the_section_is_written_and_replaced(self):
        found = plan.parse(PLAN)
        once = plan.with_overview(PLAN, found)
        self.assertIn("## Overview\n", once)
        self.assertLess(once.index("## Overview"), once.index("## Groups"))
        self.assertIn("```text\nG1 the limit rule\n", once)
        self.assertIn("```mermaid\nflowchart TD\n", once)
        self.assertEqual(plan.with_overview(once, found), once)
        self.assertEqual(plan.parse(once), found)


def parked(found, patterns):
    return [f for f in plan.files(found) if plan.matches(f, patterns)]


class ParkOnTouch(unittest.TestCase):
    def test_paths_of_the_plan_that_match(self):
        text = PLAN.replace("cart/cart.py", "src/auth/cart.py")
        self.assertEqual(parked(plan.parse(text), ["**/auth/**"]), ["src/auth/cart.py"])
        self.assertEqual(parked(plan.parse(PLAN), ["**/auth/**"]), [])
        self.assertEqual(parked(plan.parse(PLAN.replace("cart/cart.py", "auth/cart.py")), ["**/auth/**"]),
                         ["auth/cart.py"])
        self.assertEqual(parked(plan.parse(PLAN), ["cart/*.py"]), ["cart/limit.py", "cart/cart.py"])



class Removes(unittest.TestCase):
    """A task that deletes files names them; a guard task deletes nothing."""

    def plan_with(self, line, guard=False):
        text = PLAN.replace("- Files: `cart/cart.py`, `tests/test_cart.py`\n- Test: `python3 -m unittest tests.test_cart`\n",
                            "- Files: `cart/cart.py`, `tests/test_cart.py`\n%s- Test: `python3 -m unittest tests.test_cart`\n"
                            % (line + ("- Guard: the cart keeps its rule\n" if guard else "")), 1)
        return plan.parse(text)

    def test_the_line_is_read(self):
        found = self.plan_with("- Removes: `cart/cart.py`\n")
        self.assertEqual(plan.removed(found), ["cart/cart.py"])
        self.assertEqual(plan.problems(found, IDS), [])

    def test_a_removed_file_is_a_file_of_the_task(self):
        found = self.plan_with("- Removes: `cart/old.py`\n")
        self.assertIn((plan.ROW_TASKS, "T2 removes cart/old.py, a file that is not a file of the task (- Files: ...)"),
                      plan.problems(found, IDS))

    def test_a_guard_task_removes_nothing(self):
        found = self.plan_with("- Removes: `cart/cart.py`\n", guard=True)
        self.assertIn((plan.ROW_TASKS, "T2 is a guard task, so it writes no code and cannot remove cart/cart.py: make "
                                       "it a task with a red run and a green run, with no line - Guard:"),
                      plan.problems(found, IDS))


class ChangedRecords(unittest.TestCase):
    INTENT = ("## Decision records\n- `docs/decisions/0009-guard.md` [obeys]: the claim and the unit still bind in "
              "one transaction, with no schema change\n- `docs/decisions/0018-gate.md` [changes]: its decision 3\n"
              "- New decision record: the claim gate\n")

    def plan(self, lines):
        return "## Decision records\n%s\n" % lines

    def test_the_plan_tags_are_compared_with_the_intent_tags(self):
        """A real run, 2026-12-14: the plan amended ADR 0009, which the intent obeyed, and each row passed. A real
        run, 2026-12-15: the words "no schema change" counted as a change, and a plan that superseded 0009 with no
        edit of its file passed."""
        guard, gate = "docs/decisions/0009-guard.md", "docs/decisions/0018-gate.md"
        for tag in ("changes", "supersedes"):
            self.assertEqual(plan.changed_records(self.plan("- `%s` [%s]: the new record replaces it" % (guard, tag)),
                                                  self.INTENT), [guard], tag)
            self.assertEqual(plan.changed_records(self.plan("- `%s` [%s]: x" % (gate, tag)), self.INTENT), [], tag)
        self.assertEqual(plan.changed_records(self.plan("- `%s` [obeys]: x" % guard), self.INTENT), [])
        self.assertEqual(plan.changed_records("", self.INTENT), [])
        unknown = "- `docs/decisions/0001-old.md` [supersedes]: x"  # the intent does not name it
        self.assertEqual(plan.changed_records(self.plan(unknown), self.INTENT), ["docs/decisions/0001-old.md"])

    def test_a_record_that_a_group_edits_needs_its_tag_in_the_plan(self):
        records = ["docs/decisions/0009-guard.md"]
        found = {"groups": [{"files": ["docs/decisions/0009-guard.md", "docs/decisions/0020-new.md", "src/a.py"]}]}
        problems = plan.text_problems("", found, ["the claim gate"], ["docs/decisions"], records)
        self.assertEqual(problems, [(plan.ROW_RECORDS, "a group edits the decision record docs/decisions/0009-guard.md: "
                                     "tag it `[changes]` or `[supersedes]` in the section Decision records of plan.md")])
        tagged = self.plan("- `docs/decisions/0009-guard.md` [changes]: x\n- New decision record: the claim gate")
        self.assertEqual(plan.text_problems(tagged, found, ["the claim gate"], ["docs/decisions"], records), [])
        self.assertEqual(plan.tag_problems(tagged), [])
        self.assertEqual(len(plan.tag_problems(self.plan("- `docs/decisions/0009-guard.md`: x"))), 1)

    def test_a_new_record_of_the_run_is_not_a_record_of_the_project(self):
        """A real run, 2026-12-15: after G1 wrote docs/decisions/0020-new.md, Change the plan counted it as a record
        that the intent only obeys. The records come from git at the base of the run."""
        p = Project()
        try:
            p.write("docs/decisions/0009-guard.md", "# 9\n")
            subprocess.run(["git", "-C", p.path, "add", "-A"], check=True)
            subprocess.run(["git", "-C", p.path, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "a"],
                           check=True)
            base = repo.head_commit(p.path)
            p.write("docs/decisions/0020-new.md", "# 20\n")
            self.assertEqual(repo.decision_records(p.path), ["docs/decisions/0009-guard.md",
                                                             "docs/decisions/0020-new.md"])
            self.assertEqual(repo.decision_records(p.path, base), ["docs/decisions/0009-guard.md"])
            found = {"groups": [{"files": ["docs/decisions/0020-new.md"]}]}
            self.assertEqual(plan.text_problems("", found, ["the claim gate"], ["docs/decisions"],
                                                repo.decision_records(p.path, base)), [])
        finally:
            p.remove()

    def test_the_summary_of_plan_shows_a_changed_record_first_in_decide(self):
        from temper_lib import flow, planreview
        state = {"changed_records": ["docs/decisions/0009-guard.md"],
                 "plan_reviews": [{"decided": planreview.CHOOSE, "findings": [
                     {"level": "high", "section": "G1", "title": "two designs", "decide": "person"},
                     {"level": "low", "section": "G2", "title": "a note"}]}, {"findings": []}]}
        rows = flow._decide_rows(None, state, "## Choices\n- [design]: a guard key: the intent leaves it\n"
                                              "- [note]: build G1 first\n")
        self.assertEqual(rows, ["a guard key: the intent leaves it",
                                "the plan changes the decision record",
                                "  docs/decisions/0009-guard.md, which the intent only obeys",
                                "you let the plan agent choose for: [high] G1: two designs"])
        self.assertEqual(plan.ROW_CHANGED, "each decision record that the plan changes, the intent changes too")

    def test_the_section_choices_is_optional_and_none_is_no_choice(self):
        self.assertEqual(plan.choices("## Choices\n- [design]: a guard key for each product: the intent leaves it\n"),
                         ["a guard key for each product: the intent leaves it"])
        self.assertEqual(plan.choices("## Choices\n- None.\n"), [])
        self.assertEqual(plan.choices("## Design\n- x\n"), [])



if __name__ == "__main__":
    unittest.main()


class Mergeable(unittest.TestCase):
    """A real run (2026-12-16): one enum value was a task of its own, one start of about 1M tokens."""

    def test_a_task_whose_files_another_task_of_its_group_holds(self):
        found = {"groups": [
            {"id": "G1", "tasks": [{"id": "T1", "files": ["a.py", "test_a.py", "b.py"]},
                                   {"id": "T2", "files": ["a.py", "test_a.py"]},
                                   {"id": "T3", "files": ["c.py"]},
                                   {"id": "T4", "files": ["b.py"], "guard": "it passes now"}]},
            {"id": "G2", "tasks": [{"id": "T5", "files": ["c.py", "d.py"]}, {"id": "T6", "files": ["d.py", "c.py"]}]}]}
        self.assertEqual(plan.mergeable(found), [("T2", "T1"), ("T6", "T5")])  # c.py of G1 is in no other task of G1


CHECKED = PLAN.replace("- Test: `python3 -m unittest tests.test_cart.Stays`",
                       "- Test: `python3 -m unittest tests.test_cart.Stays`\n"
                       "- Checks: test_body_sha_unchanged, Stays.test_cart")


class Checks(unittest.TestCase):
    def test_a_task_names_the_cases_that_its_test_checks(self):
        tasks = plan.tasks(plan.parse(CHECKED))
        self.assertEqual([t["checks"] for t in tasks], [[], [], ["test_body_sha_unchanged", "Stays.test_cart"]])

    def test_a_plan_with_no_checks_line_stays_valid(self):
        self.assertEqual([t["checks"] for t in plan.tasks(plan.parse(PLAN))], [[], [], []])
        self.assertEqual(rows(CHECKED), rows(PLAN))
