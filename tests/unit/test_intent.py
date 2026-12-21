"""intent.md: its sections, its checks and its open questions."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import re
import sys
import unittest

from clihelp import ROOT

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import intent  # noqa: E402

GOOD = """# Intent: the quantity limit

- Request: Limit the quantity
- Date: 2026-11-29
- Status: draft

## Summary
- What: a limit of 10 for one item in a cart.
- Who: customers, and the support team that sees the errors.
- Why: a script added 500 pens to one cart.
- How: the cart refuses an add above 10 with a clear error.
- Done when: an 11th unit fails, and the cart stays as it was.

## Request
Limit the quantity of one item to 10.

## Problem
A customer can add 500 of one item. Example: a script added 500 pens to one cart.

## Users
- A customer: adds items -> gets an error above 10

## What exists today
A Cart class.

## Entry points
- `Cart.add` in `cart/cart.py` (existing)

## Acceptance criteria
- AC-01 [required] [unit test]: to add an 11th unit fails with a clear error (source: the request)
  - Why: the limit
- AC-02 [optional] [by hand]: the error text is easy to read (source: ticket 12). Why: people read it. No test because: a person reads it

## Scope
- In scope: the cart.
- Not in scope: a limit for each customer.
- Must keep working: add, remove, total.

## Constraints
None.

## Assumptions
None.

## Open questions
- Q1: Is the limit for each item or for the whole cart?
  - For each item
  - For the whole cart
- Q2: What does the error say?
  - "At most 10 of one item"
  - "Too many items"
  - Each of the two texts

## Decisions
None.

## Other repositories
No code search tool is connected.

## Complexity
simple
Why: one file and two criteria.
"""

D = "2026-11-29"
ROWS = ["each section exists", "each criterion has an id and a validation", "each criterion has a Why",
        "each user has a chain", "no blocking question is left", "each project rule has its form and its source"]


def results(text):
    return [(r, row) for r, row in intent.rows(text)]


class IntentChecks(unittest.TestCase):
    def test_each_row(self):
        self.assertEqual([row for _, row in intent.rows(GOOD)], ROWS)
        answered = intent.decide(intent.decide(GOOD, 0, "For each item", D), 0, "Too many items", D)
        self.assertEqual([r for r, _ in intent.rows(answered)], ["pass"] * 6)

    def test_a_missing_section_fails(self):
        text = GOOD.replace("## Users\n- A customer: adds items -> gets an error above 10\n\n", "")
        self.assertEqual(intent.missing_sections(text), ["Users"])
        self.assertEqual(intent.rows(text)[0][0], "fail")

    def test_other_repositories_is_a_section(self):
        self.assertIn("Other repositories", intent.SECTIONS)
        self.assertEqual(intent.missing_sections(GOOD), [])

    def test_no_search_tool_is_not_a_fail(self):
        text = GOOD.replace("## Other repositories\nNo code search tool is connected.\n\n", "")
        self.assertNotIn("## Other repositories", text)
        self.assertEqual(intent.missing_sections(text), [])
        self.assertEqual(intent.problems(text), [])

    def test_a_criterion_with_no_id_fails(self):
        text = GOOD.replace("- AC-02 [optional] [by hand]: the error", "- the error")
        self.assertEqual(intent.rows(text)[1][0], "fail")
        self.assertIn("each criterion has an id and a validation", [p[0] for p in intent.problems(text)])

    def test_a_criterion_with_no_validation_fails(self):
        text = GOOD.replace("AC-01 [required] [unit test]", "AC-01 [required]")
        self.assertEqual(intent.rows(text)[1][0], "fail")
        self.assertIn("AC-01", " ".join(p[1] for p in intent.problems(text)))

    def test_no_criterion_fails(self):
        lines = GOOD.split("## Acceptance criteria\n")
        text = lines[0] + "## Acceptance criteria\nNone.\n\n## Scope" + lines[1].split("## Scope", 1)[1]
        self.assertEqual(intent.criteria(text), [])
        self.assertEqual(intent.rows(text)[1][0], "fail")

    def test_criteria(self):
        self.assertEqual(intent.criteria(GOOD), [("AC-01", "unit test", ""),
                                                 ("AC-02", "by hand", "a person reads it")])

    def test_each_test_level_is_a_validation(self):
        for level in ("unit test", "integration test", "end-to-end test"):
            text = GOOD.replace("[unit test]", "[%s]" % level)
            self.assertEqual(intent.criteria(text)[0][1], level)
            self.assertEqual(intent.problems(text), [])

    def test_test_alone_is_not_a_validation(self):
        text = GOOD.replace("[unit test]", "[test]")
        self.assertIn("AC-01 has no validation", " ".join(p[1] for p in intent.problems(text)))

    def test_by_hand_needs_a_reason(self):
        text = GOOD.replace(" No test because: a person reads it", "")
        self.assertEqual([p[1] for p in intent.problems(text)],
                         ['AC-02 is [by hand], with no line "No test because: <the reason>"'])

    def test_the_reason_on_a_line_of_its_own(self):
        text = GOOD.replace(" No test because: a person reads it", "\n  - No test because: a person reads it")
        self.assertEqual(intent.criteria(text)[1], ("AC-02", "by hand", "a person reads it"))

    def test_an_open_question_fails_the_last_row_but_is_not_a_problem(self):
        self.assertEqual(dict((row, r) for r, row in intent.rows(GOOD))[intent.ROW_QUESTIONS], "fail")
        self.assertEqual(intent.problems(GOOD), [])

    def test_a_question_with_one_ready_answer_is_a_problem(self):
        text = GOOD.replace("  - For the whole cart\n", "")
        self.assertEqual([p[0] for p in intent.problems(text)], ["no blocking question is left"])

    def test_a_question_with_four_ready_answers_is_a_problem(self):
        text = GOOD.replace("  - Each of the two texts\n", "  - Each of the two texts\n  - No text\n")
        self.assertEqual([p[0] for p in intent.problems(text)], ["no blocking question is left"])

    def test_more_than_four_open_questions_is_a_problem(self):
        extra = "".join("- Q%d: question %d?\n  - yes\n  - no\n" % (n, n) for n in (3, 4, 5))
        text = GOOD.replace("\n## Decisions", extra + "\n## Decisions")
        self.assertEqual(len(intent.open_questions(text)), 5)
        self.assertEqual([p[0] for p in intent.problems(text)], ["no blocking question is left"])
        four = GOOD.replace("\n## Decisions", extra.rsplit("- Q5", 1)[0] + "\n## Decisions")
        self.assertEqual(intent.problems(four), [])

    def test_the_words_of_each_criterion(self):
        self.assertEqual(intent.criterion_words(GOOD),
                         [("AC-01", "unit test", "to add an 11th unit fails with a clear error", True, ""),
                          ("AC-02", "by hand", "the error text is easy to read", False, "a person reads it")])

    def test_none_has_no_question(self):
        text = GOOD.split("## Open questions")[0] + "## Open questions\nNone.\n\n## Decisions\nNone.\n"
        self.assertEqual(intent.open_questions(text), [])

    def test_size(self):
        self.assertEqual(intent.complexity(GOOD), ("simple", "one file and two criteria."))
        self.assertEqual(intent.complexity(GOOD.replace("\nsimple\n", "\nnot simple\n"))[0], "not simple")

    def test_lite_is_not_offered_for_a_new_record_or_many_criteria(self):
        self.assertEqual(intent.lite_blockers(GOOD), [])
        crit = "".join("- AC-%02d [required] [unit test]: rule %d (source: the request). Why: x\n" % (n, n)
                       for n in range(1, 10))
        many = re.sub(r"(## Acceptance criteria\n)(.*?)(\n## )", lambda m: m.group(1) + crit + m.group(3), GOOD,
                      flags=re.S)
        self.assertEqual(intent.lite_blockers(many), ["it has 9 criteria, more than 8"])
        record = GOOD.replace("## Decisions\nNone.\n", "## Decisions\nNone.\n\n## Decision records\n"
                              "- New decision record: mixed orders wait\n")
        self.assertEqual(intent.lite_blockers(record), ["the intent adds a decision record"])

    def test_complexity_as_two_list_items(self):
        text = GOOD.replace("## Complexity\nsimple\nWhy: one file and two criteria.\n",
                            "## Complexity\n- Level: not simple\n- Why: two files and a new rule.\n")
        self.assertEqual(intent.complexity(text), ("not simple", "two files and a new rule."))
        self.assertEqual(intent.problems(text), [])

    def test_complexity_needs_its_word_and_why(self):
        rows = lambda text: [r for r, _ in intent.problems(text)]  # noqa: E731
        self.assertEqual(rows(GOOD), [])
        self.assertIn((intent.ROW_SECTIONS, "the section Complexity needs `- Level: simple` or `- Level: not simple`, "
                                            "then `- Why: <the facts>`"),
                      intent.problems(GOOD.replace("Why: one file", "One file")))
        self.assertIn(intent.ROW_SECTIONS, rows(GOOD.replace("\nsimple\n", "\nsmall\n")))


class OpenQuestions(unittest.TestCase):
    def test_the_questions_and_their_ready_answers(self):
        qs = intent.open_questions(GOOD)
        self.assertEqual([q["question"] for q in qs],
                         ["Is the limit for each item or for the whole cart?", "What does the error say?"])
        self.assertEqual(qs[1]["answers"], ['"At most 10 of one item"', '"Too many items"', "Each of the two texts"])

    def test_the_cli_moves_the_question_and_its_answer_to_decisions(self):
        text = intent.decide(GOOD, 0, "For the whole cart", D)
        self.assertNotIn("Is the limit for each item", "\n".join(intent.section(text, "Open questions")))
        self.assertEqual(intent.section(text, "Decisions")[0],
                         "- Is the limit for each item or for the whole cart? -> For the whole cart "
                         "(the person, 2026-11-29)")
        self.assertEqual([q["question"] for q in intent.open_questions(text)], ["What does the error say?"])
        text = intent.decide(text, 0, "Too many items", D)
        self.assertEqual(intent.section(text, "Open questions")[0], "None.")
        self.assertEqual(len([l for l in intent.section(text, "Decisions") if l.startswith("- ")]), 2)
        self.assertNotIn("None.", intent.section(text, "Decisions"))

    def test_without_a_section(self):
        text = intent.without_section(GOOD, "Complexity")
        self.assertNotIn("## Complexity", text)
        self.assertIn("## Other repositories\nNo code search tool is connected.\n", text)

    def test_status(self):
        self.assertIn("- Status: accepted\n", intent.set_status(GOOD, "accepted"))

    def test_the_summary_needs_its_five_items(self):
        text = GOOD.replace("- How: the cart refuses an add above 10 with a clear error.\n", "")
        self.assertIn(("each section exists", "the section Summary has no item - How:"), intent.problems(text))
        text = GOOD.replace("## Summary\n", "## Summary of it\n")
        self.assertIn("Summary", intent.missing_sections(text))

    def test_a_proposed_criterion_is_optional(self):
        """`(proposed)` with `[required]` fails."""
        line = "- AC-01 [required] [unit test]: to add an 11th unit fails with a clear error (source: the request)"
        reason = ("each criterion has an id and a validation", "AC-01 is (proposed), so it is [optional], not "
                  "[required]")
        for mark in ("(proposed)", "(source: proposed)"):
            self.assertIn(reason, intent.problems(GOOD.replace(line, line.replace("(source: the request)", mark))))
        ok = line.replace("[required]", "[optional]").replace("(source: the request)", "(proposed)")
        self.assertEqual(intent.problems(GOOD.replace(line, ok)), [])

    def test_the_entry_points(self):
        """Each function, class, command or endpoint that a caller uses."""
        self.assertEqual(intent.entry_points(GOOD), [("Cart.add", "cart/cart.py", False)])
        text = GOOD.replace("- `Cart.add` in `cart/cart.py` (existing)",
                            "- `save_cart(cart, customer_id, folder)` in `cart/store.py` (new)\n"
                            "- `Cart.add` in `cart/cart.py` (existing)")
        self.assertEqual(intent.entry_points(text), [("save_cart(cart, customer_id, folder)", "cart/store.py", True),
                                                     ("Cart.add", "cart/cart.py", False)])
        empty = GOOD.replace("- `Cart.add` in `cart/cart.py` (existing)\n", "None.\n")
        self.assertIn(("each section exists", "the section Entry points has no item: `- <name> in <file> (new | "
                       "existing)`"), intent.problems(empty))
        no_file = GOOD.replace("- `Cart.add` in `cart/cart.py` (existing)", "- `Cart.add` (existing)")
        self.assertIn(("each section exists", "the entry point \"`Cart.add` (existing)\" has no file: `- <name> in "
                       "<file> (new | existing)`"), intent.problems(no_file))

    def test_a_criterion_with_no_why_fails(self):
        text = GOOD.replace("  - Why: the limit\n", "")
        self.assertIn(("each criterion has a Why", "AC-01 has no line `  - Why: <the outcome or the risk>`"),
                      intent.problems(text))

    def test_a_user_with_no_chain_fails(self):
        text = GOOD.replace("- A customer: adds items -> gets an error above 10", "- A customer: benefits")
        self.assertIn(("each user has a chain", "the user \"A customer: benefits\" has no chain: "
                       "<who> -> <what they do> -> <what happens next>"), intent.problems(text))

    def test_only_a_blocking_question_is_asked(self):
        text = GOOD.replace("- Q1: Is the limit", "- Blocking: Is the limit").replace(
            """- Q2: What does the error say?
  - "At most 10 of one item"
  - "Too many items"
  - Each of the two texts""", """- Deferred: Does the limit change for business customers?
  - Why the work can go on: the cart has no business customers today.
  - Needed by: [after merge]""")
        self.assertEqual([q["question"] for q in intent.open_questions(text)],
                         ["Is the limit for each item or for the whole cart?"])
        self.assertEqual([q["question"] for q in intent.deferred(text)],
                         ["Does the limit change for business customers?"])
        answered = intent.decide(text, 0, "For each item", D)
        self.assertEqual([r for r, _ in intent.rows(answered)], ["pass"] * 6)
        self.assertIn("- Deferred: Does the limit change for business customers?", answered)
        self.assertIn("- Is the limit for each item or for the whole cart? -> For each item (the person, %s)" % D,
                      answered)

    def test_a_deferred_question_needs_why_and_needed_by(self):
        text = intent.decide(intent.decide(GOOD, 0, "a", D), 0, "b", D).replace(
            "## Open questions\nNone.", "## Open questions\n- Deferred: Who owns the limit?\n  - Needed by: May.")
        self.assertIn(("no blocking question is left", "the deferred question \"Who owns the limit?\" has no line "
                       "`Why the work can go on:`"), intent.problems(text))

    def test_needed_by_is_a_closed_tag(self):
        """A real run, 2026-12-14: "Needed by: before the intent is accepted" passed the row of the questions.
        Needed by is one of four tags; nothing before Build is a value, so such a question is a blocking one."""
        answered = intent.decide(intent.decide(GOOD, 0, "a", D), 0, "b", D)

        def deferred(line):
            return answered.replace("## Open questions\nNone.", "## Open questions\n- Deferred: Who reviews?\n"
                                    "  - Why the work can go on: it does not change the scope.\n  - %s" % line)
        for tag in intent.NEEDED:  # valid tags, with and without words after them
            for line in ("Needed by: [%s]" % tag, "Needed by: [%s] the first release" % tag):
                self.assertEqual(intent.problems(deferred(line)), [], line)
                self.assertEqual(intent.needed_by(intent.deferred(deferred(line))[0]), tag)
        for line in ("Needed by: before the intent is accepted", "Needed by: May.", "Needed by: [intent]",
                     "Needed by: [approval 1]", "Needed by: build", "Needed by: [Build]"):  # missing or wrong tags
            self.assertEqual([r for r, _ in intent.problems(deferred(line))], [intent.ROW_QUESTIONS], line)

    def test_source_traceability_when_the_request_names_a_ticket_or_a_url(self):
        answered = intent.decide(intent.decide(GOOD, 0, "a", D), 0, "b", D)
        for request in ("Limit the quantity, as in ABC-123.", "See https://example.com/doc for the limit."):
            text = answered.replace("Limit the quantity of one item to 10.", request)
            self.assertIn(("each section exists", "the request names a ticket or a document, so intent.md needs "
                           "the section Source Traceability"), intent.problems(text))
            text += "\n## Source Traceability\n- Problem: the ticket, its description.\n"
            self.assertEqual(intent.problems(text), [])

    def test_the_cli_writes_the_header(self):
        text = intent.set_header(GOOD, "Ana Lee <ana@example.com>", "2026-12-04", "Limit, as in ABC-123 and #7")
        self.assertTrue(text.startswith("# Intent: the quantity limit\n\n- Request: Limit the quantity\n"
                                        "- Created: 2026-12-04\n- Author: Ana Lee <ana@example.com>\n"
                                        "- Ticket: ABC-123\n- Status: draft\n\n## Summary\n"), text)
        again = intent.set_header(text, "Ana Lee <ana@example.com>", "2026-12-05", "no key here")
        self.assertIn("- Created: 2026-12-04\n- Author: Ana Lee <ana@example.com>\n- Status: draft\n", again)
        self.assertNotIn("- Date:", again)
        placeholder = text.replace("- Created: 2026-12-04", "- Created: <the CLI writes it>")
        self.assertIn("- Created: 2026-12-06\n", intent.set_header(placeholder, None, "2026-12-06", "x"))



class EntryNote(unittest.TestCase):
    def test_a_note_after_new_or_existing(self):
        """A real run (2026-12-07): the agent wrote a note after new; it is still an entry point with a file."""
        text = "## Entry points\n- `Cart.load(path)` in cart/cart.py (new; a class method that returns a `Cart`)\n"
        self.assertEqual(intent.entry_points(text), [("Cart.load(path)", "cart/cart.py", True)])


class InScope(unittest.TestCase):
    def test_the_text_of_in_scope(self):
        text = "## Scope\n- In scope: the reader; the probe\n  and its demo page\n- Not in scope: the claim\n"
        self.assertEqual(intent.in_scope(text), "the reader; the probe and its demo page")
        self.assertIsNone(intent.in_scope("## Scope\n- In scope: <what the change touches>\n"))
        self.assertIsNone(intent.in_scope("## Problem\nx\n"))


class DecisionRecords(unittest.TestCase):
    """A real run (2026-12-08): no agent read docs/decisions, and the change broke two decisions of a record."""

    def test_the_section_is_needed_when_the_project_has_records(self):
        records = ["docs/decisions/0003-a-failed-read-fails-the-request.md"]
        self.assertEqual(intent.record_problems("# Intent\n", []), [])
        self.assertEqual([r for r, _ in intent.record_problems("# Intent\n", records)], [intent.ROW_SECTIONS])
        good = ("# Intent\n\n## Decision records\n- `docs/decisions/0003-a-failed-read-fails-the-request.md` [obeys]: an "
                "outage of the payment service fails the request\n- New decision record: base the credit on the payment service\n")
        self.assertEqual(intent.record_problems(good, records), [])
        self.assertEqual(intent.named_records(good), records)
        self.assertEqual(intent.new_records(good), ["base the credit on the payment service"])

    def test_a_record_that_the_project_does_not_have(self):
        text = "# Intent\n\n## Decision records\n- `docs/decisions/0013.md` [obeys]: obeyed\n"
        self.assertIn("names docs/decisions/0013.md, which is not a decision record of the project",
                      intent.record_problems(text, ["docs/decisions/0013-a.md", "docs/decisions/0013-b.md"])[0][1])
        none = "# Intent\n\n## Decision records\nNone apply: the change is a text fix.\n"
        self.assertEqual(intent.record_problems(none, ["docs/decisions/0013-a.md"]), [])

    def test_a_code_name_in_backticks_is_not_a_record(self):
        """A real run (2026-12-10): the intent named `isOpen()` on the line of a record, and the check failed it."""
        records = ["docs/decisions/0018-one-gate-for-each-order.md"]
        text = ("# Intent\n\n## Decision records\n- `docs/decisions/0018-one-gate-for-each-order.md` [changes]: the change "
                "replaces the gate `isOpen()` and keeps `NOT_FOUND`\n")
        self.assertEqual(intent.record_problems(text, records), [])
        self.assertEqual(intent.named_records(text), records)
        bad = "# Intent\n\n## Decision records\n- `docs/decisions/0099-gone.md` [obeys]: the gate `isOpen()`\n"
        self.assertEqual([m for _, m in intent.record_problems(bad, records)],
                         ["the section Decision records names docs/decisions/0099-gone.md, which is not a decision "
                          "record of the project"])

    def test_the_tag_of_a_record_is_closed(self):
        """A real run (2026-12-15): "the rule ... is kept ... with no schema change" counted as a change because of
        the word "change". Temper reads only the tag: valid tags, missing tags and wrong tags."""
        path = "docs/decisions/0009-bind.md"

        def doc(line):
            return "# Intent\n\n## Decision records\n%s\n" % line
        for tag in intent.RECORD_TAGS:
            text = doc("- `%s` [%s]: the rule is kept, with no schema change" % (path, tag))
            self.assertEqual(intent.record_problems(text, [path]), [], tag)
            self.assertEqual(intent.record_tags(text), {path: tag})
            self.assertEqual(intent.records_changed(text), [] if tag == "obeys" else [path])
        for line in ("- `%s`: the change obeys it" % path, "- `%s`: the change supersedes it" % path,
                     "- `%s` [amends]: x" % path, "- `%s` [obeys] x" % path, "- `%s` [Changes]: x" % path,
                     "- %s [obeys]: x" % path, "the change obeys `%s`" % path, "- New record: x"):
            found = intent.record_problems(doc(line), [path])
            self.assertEqual([r for r, _ in found], [intent.ROW_SECTIONS], line)
            self.assertIn("is not in the form - `<path>` [obeys|changes|supersedes]: <how>", found[0][1])
            self.assertEqual(intent.records_changed(doc(line)), [], line)
        self.assertEqual(intent.record_problems(doc("- New decision record: the claim gate"), [path]), [])

    def test_none_apply(self):
        none = "# Intent\n\n## Decision records\nNone apply: the change is a text fix.\n"
        self.assertEqual(intent.record_problems(none, ["docs/decisions/0013-a.md"]), [])


class QuestionLine(unittest.TestCase):
    def test_a_blocking_question_is_one_question_and_notes_go_to_context(self):
        """A real run (2026-12-15): Decisions copied the question with the notes of the agent ("I did not search
        the code ..."). The line holds only the question; Context holds the notes, and decide copies only the
        question."""
        text = GOOD.replace("- Q1: Is the limit for each item or for the whole cart?",
                            "- Blocking: Is the limit for each item or for the whole cart?\n"
                            "  Context: I did not search the code of the other service.")
        q = intent.open_questions(text)[0]
        self.assertEqual(q["question"], "Is the limit for each item or for the whole cart?")
        self.assertNotIn("Context", " ".join(q["answers"]))
        answered = intent.decide(text, 0, "For each item", D)
        self.assertNotIn("I did not search", answered)
        self.assertEqual(intent.decisions(answered)[0][0],
                         "Is the limit for each item or for the whole cart? -> For each item (the person, %s)" % D)
        bad = GOOD.replace("- Q1: Is the limit for each item or for the whole cart?",
                           "- Blocking: The limit: I did not search the code, so tell me.")
        self.assertIn("does not end with \"?\"", " ".join(m for _, m in intent.problems(bad)))


class SummaryRows(unittest.TestCase):
    def test_the_rows_answers_and_records_of_approval_1(self):
        """The box of approval 1 shows the answers of the person and the records that the intent changes or adds."""
        from temper_lib import flow
        text = ("## Decisions\n- Who? -> the team (the person, %s)\n\n## Decision records\n"
                "- `docs/decisions/0009-bind.md` [obeys]: x\n- `docs/decisions/0007-pact.md` [supersedes]: y\n"
                "- New decision record: the claim gate\n" % D)
        self.assertEqual(flow._answer_rows(text), [("Answers", ["Who? -> the team (the person, %s)" % D])])
        self.assertEqual(flow._record_rows(text), [("Records", ["supersedes docs/decisions/0007-pact.md",
                                                                "new: the claim gate"])])
        self.assertEqual(flow._answer_rows("## Decisions\nNone.\n"), [])


class WhoDecided(unittest.TestCase):
    def test_the_answer_names_the_person_who_gave_it(self):
        """The owner (2026-12-15): "(the person, ...)" does not say who decided. The name comes from git."""
        text = GOOD.replace("- Q1: Is the limit", "- Blocking: Is the limit")
        self.assertIn("-> For each item (Ada Lovelace, %s)" % D, intent.decide(text, 0, "For each item", D,
                                                                              "Ada Lovelace"))
        self.assertIn("-> For each item (the person, %s)" % D, intent.decide(text, 0, "For each item", D))


class Examples(unittest.TestCase):
    def test_an_example_of_a_criterion_has_an_arrow_and_a_source(self):
        """A real run (2026-12-15): the acceptance test guessed 100.00 where the rule of the code gives 80.00. The
        intent gives the value with its source; Temper checks the form of the line only."""
        good = "  - Example: a fee of 100.00 EUR -> a credit of 80.00 EUR (source: FlexCreditPolicy, 0.80 x fee)"
        text = GOOD.replace("  - Why: ", good + "\n  - Why: ", 1)
        self.assertEqual([m for r, m in intent.problems(text) if "example" in m], [])
        for bad in ("  - Example: a fee of 100.00 EUR gives 80.00 EUR (source: the policy)",
                    "  - Example: a fee of 100.00 EUR -> 80.00 EUR",
                    "  - Example: a fee -> 80 (source: )"):
            text = GOOD.replace("  - Why: ", bad + "\n  - Why: ", 1)
            self.assertEqual(len([m for r, m in intent.problems(text) if "example that is not in the form" in m]), 1,
                             bad)


if __name__ == "__main__":
    unittest.main()


class ProvedBy(unittest.TestCase):
    """0.2.0 FB: each criterion says how it is proved, with a closed value."""
    NEW = GOOD.replace("  - Why: the limit\n", "  - Why: the limit\n  - Proved by: running it\n", 1).replace(
        "No test because: a person reads it", "No test because: a person reads it\n  - Proved by: by hand", 1)

    def reasons(self, text, required=True):
        return [r for row, r in intent.problems(text, proof_required=required) if row == intent.ROW_CRITERIA]

    def test_each_value(self):
        self.assertEqual(self.reasons(self.NEW), [])
        self.assertEqual(intent.proofs(self.NEW), {"AC-01": "running it", "AC-02": "by hand"})
        for value in ("running it with fakes", "reading the file"):
            text = self.NEW.replace("Proved by: running it", "Proved by: " + value)
            self.assertEqual(self.reasons(text), [])

    def test_a_missing_value_fails_in_a_new_run(self):
        text = self.NEW.replace("  - Proved by: running it\n", "")
        self.assertIn("AC-01 has no line `  - Proved by: <running it | running it with fakes | reading the file | "
                      "by hand>`", self.reasons(text))
        self.assertEqual(self.reasons(GOOD, required=False), [])  # an intent of a run before 0.2.0 FB stays valid

    def test_an_unknown_value_fails_also_in_an_old_run(self):
        text = self.NEW.replace("Proved by: running it", "Proved by: a regex on the file")
        wanted = ("AC-01 has the value \"a regex on the file\" after Proved by; the values are running it, running it "
                  "with fakes, reading the file, by hand")
        self.assertIn(wanted, self.reasons(text))
        self.assertIn(wanted, self.reasons(text, required=False))

    def test_by_hand_goes_with_by_hand(self):
        text = self.NEW.replace("Proved by: by hand", "Proved by: running it")
        self.assertIn("AC-02 is [by hand], so its line is `  - Proved by: by hand`", self.reasons(text))

