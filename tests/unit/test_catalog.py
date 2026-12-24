"""catalog.py and terminal.py: the CLI reads the model of each agent from its agent file."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "plugin", "scripts"))
from temper_lib import catalog, terminal  # noqa: E402


class Catalog(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)

    def write(self, name, text):
        with open(os.path.join(self.folder, name + ".md"), "w", encoding="utf-8") as f:
            f.write(text)

    def test_the_catalog_keeps_only_the_names_of_the_agents(self):
        self.assertEqual(sorted(catalog.AGENTS), ["acceptance", "build", "fix", "intent", "picture", "plan", "rca", "request", "review", "verify"])

    def test_the_model_comes_from_the_agent_file(self):
        self.write("plan", "---\nname: plan\ndescription: x\nmodel: haiku\n---\n\nThe brief. model: opus\n")
        self.assertEqual(terminal.model("plan", self.folder), "haiku")
        self.assertEqual(terminal.model("plan"), "opus")
        self.assertEqual(terminal.model("build"), "sonnet")

    def test_an_agent_file_with_no_model_gives_no_model(self):
        self.write("build", "---\nname: build\ndescription: x\n---\n\nmodel: sonnet\n")
        self.assertIsNone(terminal.model("build", self.folder))
        self.assertIsNone(terminal.model("review", self.folder))

    def test_no_model_prints_the_name_with_no_brackets(self):
        self.assertEqual(terminal.start_line("Plan", "plan", None), "Temper · Plan · agent: plan · started")
        box = terminal.summary("Plan", 2, 6, "plan", None, 60, "x", [("pass", "y")], [], "z")
        self.assertIn(" Stage 2 of 6      agent: plan      1 min", box)
        self.assertEqual(terminal.paren("plan"), " (opus)")


if __name__ == "__main__":
    unittest.main()
