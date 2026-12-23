"""The text of the request: the template of the project by exact path, its form, and the runs of the ledger."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "plugin", "scripts"))

from temper_lib import finish  # noqa: E402

TEMPLATE = "## What\n\n<!-- say what -->\n\n## Tests\n\n- [ ] Unit tests\n\n| Check | Result |\n|---|---|\n---\n"


class Template(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.root)

    def put(self, rel):
        os.makedirs(os.path.dirname(os.path.join(self.root, rel)), exist_ok=True)
        open(os.path.join(self.root, rel), "w").close()

    def test_no_template(self):
        self.put("docs/PR_TEMPLATE.md")  # not one of the exact paths
        self.assertIsNone(finish.template(self.root))

    def test_the_default_merge_request_template_first_then_the_one_file_of_its_folder(self):
        self.put(".github/pull_request_template.md")
        self.put(finish.MR_TEMPLATES + "/Feature.md")
        self.assertEqual(finish.template(self.root), finish.MR_TEMPLATES + "/Feature.md")
        self.put(finish.MR_TEMPLATES + "/Bug.md")  # two files and no Default.md: not a choice of Temper
        self.assertEqual(finish.template(self.root), ".github/pull_request_template.md")
        self.put(finish.MR_TEMPLATES + "/Default.md")
        self.assertEqual(finish.template(self.root), finish.MR_TEMPLATES + "/Default.md")

    def test_the_github_paths_in_order(self):
        self.put("docs/pull_request_template.md")
        self.assertEqual(finish.template(self.root), "docs/pull_request_template.md")
        self.put(".github/PULL_REQUEST_TEMPLATE.md")
        self.assertEqual(finish.template(self.root), ".github/PULL_REQUEST_TEMPLATE.md")


class Form(unittest.TestCase):
    def test_a_text_in_the_form_of_the_template(self):
        text = "## What\n\nA limit.\n\n## Tests\n\n- [x] Unit tests: 3 passed\n\n| Check | Result |\n|---|---|\n---\n"
        self.assertEqual(finish.template_problems(TEMPLATE, text), [])

    def test_a_heading_out_of_order_and_a_placeholder_that_stays(self):
        text = "## Tests\n\n<!-- say what -->\n\n## What\n\n- [ ] Unit tests\n"
        self.assertEqual(finish.template_problems(TEMPLATE, text), [
            'the heading line "## Tests" of the template is not in merge-request.md, in its order',
            'the line "<!-- say what -->" of the template stays as it is: write the fact of the run in its place',
            'the line "- [ ] Unit tests" of the template stays as it is: write the fact of the run in its place'])


class LedgerLines(unittest.TestCase):
    def test_the_line_of_a_run(self):
        self.assertEqual(finish._run_line({"command": "mvn -q verify", "exit": 0, "tests": 1912}),
                         "mvn -q verify: 1912 tests passed")
        self.assertEqual(finish._run_line({"command": "sh ac.sh", "exit": 0, "tests": 0}), "sh ac.sh: passed (exit 0)")
        self.assertEqual(finish._run_line({"command": "make test", "exit": 2, "tests": 9, "failed": [["a", "x"]]}),
                         "make test: 1 test failed of 9 (exit 2)")
        self.assertEqual(finish._run_line({"command": "make test", "exit": 1, "tests": 3, "no_test": True}),
                         "make test: ran no test")


if __name__ == "__main__":
    unittest.main()
