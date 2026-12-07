"""The files at the root of the repository (SPEC section 13)."""
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ONE_SENTENCE = ("Temper makes AI-written code earn its merge: tests that fail first, an independent review, and "
                "checks that a script judges from recorded evidence, with your approval of the intent, the plan and "
                "the result.")
ROOT_FILES = ("LICENSE", "NOTICE", "README.md", "CONTRIBUTING.md",
              "SECURITY.md", "CHANGELOG.md")


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


class RootFiles(unittest.TestCase):
    def test_each_root_file_exists(self):
        for name in ROOT_FILES:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, name)), name)

    def test_license_is_apache_2(self):
        text = read("LICENSE")
        self.assertIn("Apache License", text)
        self.assertIn("Version 2.0, January 2004", text)

    def test_notice_names_booking(self):
        self.assertIn("Booking.com", read("NOTICE"))

    def test_marketplace_points_to_plugin_folder(self):
        data = json.loads(read(".claude-plugin/marketplace.json"))
        self.assertEqual(data["name"], "temper")
        self.assertEqual(len(data["plugins"]), 1)
        self.assertEqual(data["plugins"][0]["name"], "temper")
        self.assertEqual(data["plugins"][0]["source"], "./plugin")

    def test_temper_in_one_sentence_is_the_same_everywhere(self):
        """SPEC, at the top (the owner, 2026-12-04)."""
        for path in ("README.md", "plugin/README.md", "docs/index.md", "plugin/.claude-plugin/plugin.json",
                     ".claude-plugin/marketplace.json"):
            self.assertIn(ONE_SENTENCE, " ".join(read(path).split()), path)
        for path in ("README.md", "plugin/README.md", "docs/index.md", "plugin/commands/temper.md",
                     ".claude-plugin/marketplace.json", "plugin/.claude-plugin/plugin.json"):
            self.assertNotIn("an idea", read(path), path)

    def test_readme_shows_one_run_first(self):
        """The owner, 2026-12-04: the flow first, the details last."""
        text = read("README.md")
        self.assertLess(text.index("━━ Temper · Intent · done ━━"), text.index("## Install"))
        self.assertLess(text.index("━━ Temper · Finish · done ━━"), text.index("## Install"))
        self.assertLessEqual(len([l for l in text.splitlines() if l.strip()]), 70)


if __name__ == "__main__":
    unittest.main()
