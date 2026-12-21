"""The documents for a user: the two READMEs and docs/."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import catalog, config, terminal  # noqa: E402

INSTALL = "`/plugin marketplace add bookingcom/temper`, then `/plugin install temper`"


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return " ".join(f.read().split())



def read_raw(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


class Docs(unittest.TestCase):
    def test_the_documents_are_there(self):
        for name in ("flow.md", "getting-started.md", "index.md"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "docs", name)), name)
        self.assertFalse([n for n in os.listdir(os.path.join(ROOT, "docs")) if not n.endswith(".md") and n not in ("assets", "_config.yml")])
        assets = os.path.join(ROOT, "docs", "assets")
        self.assertFalse([n for n in os.listdir(assets) if not n.endswith((".svg", ".png", ".jpg", ".mp4"))])

    def test_the_tagline_of_the_banner_is_in_the_text(self):
        for path in ("README.md", "docs/index.md"):
            self.assertIn("# Temper **Exactly what you meant.** You approve. AI writes. Temper enforces.", read(path), path)

    def test_the_two_videos(self):
        for name in ("temper-explainer", "temper-one-run"):
            video = os.path.join(ROOT, "docs", "assets", name + ".mp4")
            self.assertLess(os.path.getsize(video), 10 * 1024 * 1024, name)  # small enough for the repository
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "docs", "assets", name + ".jpg")), name)
            self.assertIn('poster="assets/%s.jpg"> <source src="assets/%s.mp4" type="video/mp4">' % (name, name),
                          read("docs/index.md"))

    def test_the_page_has_one_title(self):
        # The theme of the page prints the site title on each page whose title is different: with the same title,
        # the home page shows only the banner and its own heading.
        self.assertIn("title: Temper\n", read_raw("docs/_config.yml"))

    def test_github_plays_the_videos_of_the_readme(self):
        # github.com plays a video in a README only from a link of its own uploads, alone on its line.
        lines = [l for l in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read().splitlines()
                 if l.startswith("https://github.com/user-attachments/assets/")]
        self.assertEqual(len(lines), 2, lines)

    def test_the_banner_is_at_the_top(self):
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "docs", "assets", "temper-banner.jpg")))
        self.assertLess(os.path.getsize(os.path.join(ROOT, "docs", "assets", "temper-banner.jpg")), 300 * 1024)
        for path, prefix in (("README.md", "docs/assets/"), ("docs/index.md", "assets/")):
            text = read(path)
            if path == "docs/index.md":  # the title of the page first, so that the theme shows no second title
                self.assertTrue(text.startswith("--- title: Temper --- "), text[:40])
                text = text[len("--- title: Temper --- "):]
            self.assertTrue(text.startswith('<p align="center"><img src="%stemper-banner.jpg"' % prefix), path)

    def test_the_flow_diagram_has_a_light_and_a_dark_version(self):
        for name in ("flow-light.svg", "flow-dark.svg"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "docs", "assets", name)), name)
        for path, prefix in (("README.md", "docs/assets/"), ("docs/index.md", "assets/")):
            text = read(path)
            self.assertIn('<source media="(prefers-color-scheme: dark)" srcset="%sflow-dark.svg">' % prefix, text)
            self.assertIn('src="%sflow-light.svg"' % prefix, text)

    def test_each_document_gives_the_same_install(self):
        for path in ("README.md", "plugin/README.md", "docs/getting-started.md", "docs/index.md"):
            self.assertIn(INSTALL, read(path), path)

    def test_the_readme_of_the_plugin_names_each_agent_with_its_model(self):
        text = read("plugin/README.md")
        for name in catalog.AGENTS:
            self.assertIn("`agents/%s.md` (`%s`)" % (name, terminal.model(name)), text, name)

    def test_the_readme_of_the_plugin_is_a_short_table(self):
        """The owner, 2026-12-04: what Temper runs and changes, easy to read."""
        with open(os.path.join(ROOT, "plugin", "README.md"), encoding="utf-8") as f:
            text = f.read()
        # 75: 0.1.2 adds the list of extension points (B4); its details are in docs/extension-points.md.
        self.assertLessEqual(len([l for l in text.splitlines() if l.strip()]), 75)
        section = text[text.index("## What Temper runs and changes"):]
        for part in ("`scripts/temper.py`", "`scripts/guard_hold.py`", "`scripts/show_text.py`", "`pre-commit`",
                     "`git fetch origin`", "`git push -u origin <branch>`", "The test command of your project"):
            self.assertIn(part, section, part)
        self.assertIn("| Part | It reads | It does |", section)

    def test_the_readme_of_the_plugin_names_each_pack(self):
        text = read("plugin/README.md")
        for name in config.PACKS:
            self.assertIn("`%s`" % name, text, name)

    def test_the_flow_names_each_question_and_each_stage(self):
        text = read("docs/flow.md")
        for qid in catalog.QUESTION_IDS:
            self.assertIn("`%s`" % qid, text, qid)
        for stage in ("Baseline", "Intent", "Plan", "Build", "Review", "Check", "Finish", "Root cause", "Fix"):
            self.assertIn(stage, text, stage)

    def test_getting_started_names_each_config_key_and_each_word(self):
        text = read("docs/getting-started.md")
        for key in ("packs", "review.block-on", "autonomy.park-on-touch", "check.commands", "check.env"):
            self.assertIn("`%s`" % key, text, key)
        for word in ("status", "report", "init", "init --remove", "abandon", "lite"):
            self.assertIn("`/temper:temper %s" % word, text, word)

    def test_the_documents_link_each_other(self):
        index = read("docs/index.md")
        self.assertIn("(flow.md)", index)
        self.assertIn("(getting-started.md)", index)
        self.assertTrue(re.search(r"docs/getting-started\.md", read("README.md")))


if __name__ == "__main__":
    unittest.main()
