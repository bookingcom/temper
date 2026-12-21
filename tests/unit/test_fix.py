"""fix.py: rca.md, its form and its checks."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "plugin", "scripts"))
from temper_lib import fix  # noqa: E402

RCA = """# Bug: The code SAVE10 counts two times

- Request: SAVE10 twice
- Date: 2026-12-02
- Status: draft

## Request
SAVE10 twice

## Symptom
Two calls give 20% off.

## Root cause
cart/cart.py:20 appends the code with no check.

## Proposed fix
Keep the codes in a set.

## Files
- `cart/cart.py`
- `tests/test_codes.py`

## Test command
```bash
python3 -m unittest tests.test_codes
```
"""


class Form(unittest.TestCase):
    def test_each_section(self):
        self.assertEqual(fix.form_problems(RCA), [])

    def test_a_missing_file(self):
        self.assertEqual(fix.form_problems(None), ["rca.md does not exist"])

    def test_a_missing_section(self):
        self.assertEqual(fix.form_problems(RCA.replace("## Symptom", "## Seen")),
                         ["rca.md has no section: Symptom"])


class Read(unittest.TestCase):
    def test_title_without_a_prefix(self):
        self.assertEqual(fix.title(RCA), "The code SAVE10 counts two times")

    def test_files(self):
        self.assertEqual(fix.files(RCA), ["cart/cart.py", "tests/test_codes.py"])

    def test_test_command_in_a_fence_or_backticks(self):
        self.assertEqual(fix.test_command(RCA), "python3 -m unittest tests.test_codes")
        self.assertEqual(fix.test_command(RCA.replace("```bash\npython3 -m unittest tests.test_codes\n```",
                                                      "- `make test`")), "make test")


class Rows(unittest.TestCase):
    def test_all_rows_pass(self):
        self.assertEqual(fix.rows(RCA), [("pass", fix.ROW_SECTIONS), ("pass", fix.ROW_TEST)])
        self.assertEqual(fix.problems(RCA), [])

    def test_no_title_fails_the_sections_row(self):
        text = RCA.replace("# Bug: The code SAVE10 counts two times\n", "")
        self.assertEqual(fix.problems(text), [(fix.ROW_SECTIONS, "rca.md needs a title (a level 1 heading)")])

    def test_an_empty_section_fails_the_sections_row(self):
        text = RCA.replace("Keep the codes in a set.\n", "")
        self.assertEqual(fix.problems(text), [(fix.ROW_SECTIONS, "these sections of rca.md are empty: Proposed fix")])

    def test_no_file_fails_the_test_row(self):
        text = RCA.replace("- `cart/cart.py`\n- `tests/test_codes.py`\n", "\n")
        self.assertIn((fix.ROW_TEST, "the section Files of rca.md must name each file of the fix, one list item each"),
                      fix.problems(text))
        self.assertEqual(fix.rows(text)[1], ("fail", fix.ROW_TEST))

    def test_two_commands_fail_the_test_row(self):
        text = RCA.replace("python3 -m unittest tests.test_codes\n", "make a\nmake b\n")
        self.assertEqual(fix.problems(text), [(fix.ROW_TEST, "the section Test command of rca.md must hold one "
                                                             "command line")])


if __name__ == "__main__":
    unittest.main()
