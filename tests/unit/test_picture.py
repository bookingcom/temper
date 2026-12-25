"""The picture of a change: when it is new enough, the form of the files of the picture agent, and the section of the
merge request. The CLI reads the form only, never a meaning."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "plugin", "scripts"))

from temper_lib import picture  # noqa: E402

AFTER = "%% after the change\nflowchart LR\n  cart[Cart] --> limit[the limit]:::new\n"


class Picture(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp())
        self.state = {"slug": "s"}
        self.spec = os.path.join(self.root, ".temper", "specs", "s")

    def tearDown(self):
        shutil.rmtree(self.root)

    def put(self, rel, text="flowchart LR\n", at=None):
        path = os.path.join(self.spec, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        if at is not None:
            os.utime(path, (at, at))

    def test_the_form_needs_the_views_the_page_and_a_first_line_flowchart(self):
        self.put("intent.md", "# Intent")
        self.put("pictures/today.mmd", "\n\nflowchart TD\n")
        self.put("pictures/after.mmd", "graph TD\n")
        self.assertEqual(picture.problems(self.root, self.state),
                         ["the first line of pictures/after.mmd does not start with flowchart",
                          "pictures/index.html does not exist"])
        self.put("plan.md", "# Plan")  # with a plan, the view of the steps too
        self.put("pictures/after.mmd", AFTER.split("\n", 1)[1])
        self.put("pictures/index.html", "<html></html>")
        self.assertEqual(picture.problems(self.root, self.state), ["pictures/steps.mmd does not exist"])

    def test_a_picture_is_fresh_only_when_newer_than_each_document(self):
        self.put("intent.md", "# Intent", at=1000)
        self.put("pictures/after.mmd", at=2000)
        self.assertFalse(picture.fresh(self.root, self.state))  # no page
        self.put("pictures/index.html", at=2000)
        self.assertTrue(picture.fresh(self.root, self.state))
        self.put("plan.md", "# Plan", at=3000)
        self.assertFalse(picture.fresh(self.root, self.state))
        self.assertFalse(picture.fresh(self.root, self.state, ("after.mmd",)))

    def test_the_section_holds_after_mmd_as_it_is(self):
        self.assertEqual(picture.section(self.root, self.state), [])
        self.put("intent.md", "# Intent", at=1000)
        self.put("pictures/after.mmd", AFTER, at=2000)
        self.assertEqual("\n".join(picture.section(self.root, self.state)),
                         "\n## How it works\n\n```mermaid\n" + AFTER + "```")
        self.put("intent.md", "# Intent", at=3000)  # an old picture is not the change of now
        self.assertEqual(picture.section(self.root, self.state), [])

    def test_a_fence_in_a_view_is_refused_and_never_reaches_the_request(self):
        """The merge request holds after.mmd in a fence: a fence in the file would end the block, and the rest of the
        file would be text of the request."""
        self.put("intent.md", "# Intent", at=1000)
        self.put("pictures/today.mmd", "flowchart TD\n")
        self.put("pictures/after.mmd", "flowchart TD\n```\n@team see this\n", at=2000)
        self.put("pictures/index.html", "<html></html>")
        self.assertEqual(picture.problems(self.root, self.state), ["pictures/after.mmd holds ```: write no fence in a view"])
        self.assertEqual(picture.section(self.root, self.state), [])


if __name__ == "__main__":
    unittest.main()
