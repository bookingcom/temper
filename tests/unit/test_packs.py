"""The packs: one Markdown file of rules each, at most 4 KB, read by the agents of its stages."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import sys
import unittest

from clihelp import ROOT

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import packs  # noqa: E402

PACKS = os.path.join(ROOT, "plugin", "packs")


class Packs(unittest.TestCase):
    def test_the_seven_packs_are_there(self):
        from temper_lib import config
        self.assertEqual(sorted(os.listdir(PACKS)), sorted(n + ".md" for n in config.PACKS))
        self.assertEqual(len(config.PACKS), 7)

    def test_each_pack_says_the_level_of_a_finding_for_review(self):
        for name in os.listdir(PACKS):
            text = open(os.path.join(PACKS, name), encoding="utf-8").read()
            self.assertIn("## Rules that block", text, name)
            self.assertIn("- **Review:** a break of a rule that blocks is a finding at the level `high`", text, name)

    def test_each_pack_is_at_most_4_kb_and_names_its_stages(self):
        for name in os.listdir(PACKS):
            self.assertLessEqual(os.path.getsize(os.path.join(PACKS, name)), 4096, name)
            self.assertTrue(packs.stages(name[:-3]), name)

    def test_the_agent_of_a_stage_gets_the_packs_of_that_stage(self):
        self.assertEqual([os.path.basename(p) for p in packs.for_stage("intent", ["tdd", "security"])],
                         ["security.md"])
        self.assertEqual([os.path.basename(p) for p in packs.for_stage("build", ["tdd", "security"])],
                         ["tdd.md", "security.md"])

    def test_a_pack_that_is_not_in_the_config_is_not_given(self):
        self.assertEqual(packs.for_stage("intent", ["tdd"]), [])

    def test_a_pack_with_no_file_is_not_given(self):
        self.assertEqual(packs.for_stage("intent", ["no-such-pack"]), [])

    def test_the_other_five_packs_go_to_their_stages(self):
        five = ["quality", "git", "api-design", "performance", "architecture"]
        self.assertEqual([os.path.basename(p) for p in packs.for_stage("plan", five)],
                         ["git.md", "api-design.md", "performance.md", "architecture.md"])
        self.assertEqual([os.path.basename(p) for p in packs.for_stage("review", five)],
                         [n + ".md" for n in five])


class PackFiles(unittest.TestCase):
    """B1: packs: [tdd, ./team-rules.md]. A pack file is read by the agents of the stages of its front matter;
    with no line stages:, by the agents of each stage."""

    def setUp(self):
        from clihelp import Project
        self.p = Project()

    def tearDown(self):
        self.p.remove()

    def test_a_pack_file_with_stages(self):
        self.p.write("rules/team.md", "---\nstages: [build, review]\n---\n\n# Team rules\n")
        path = os.path.join(self.p.path, "rules/team.md")
        self.assertEqual(packs.for_stage("build", ["tdd"], [path]), [os.path.join(PACKS, "tdd.md"), path])
        self.assertEqual(packs.for_stage("intent", ["tdd"], [path]), [])

    def test_a_pack_file_with_no_stages_goes_to_each_stage(self):
        self.p.write("team-rules.md", "# Team rules\nstages: [build] is not in a front matter here\n")
        path = os.path.join(self.p.path, "team-rules.md")
        for stage in ("intent", "plan", "build", "review", "rca", "fix"):
            self.assertEqual(packs.for_stage(stage, [], [path]), [path], stage)

    def test_the_config_gives_the_absolute_paths(self):
        from temper_lib import config, store
        self.p.write("team-rules.md", "# Team rules\n")
        self.p.write(".claude/temper.config.yaml", "packs: [tdd, ./team-rules.md]\n")
        self.assertEqual(config.pack_files(self.p.path), [os.path.join(self.p.path, "team-rules.md")])
        self.p.write(".claude/temper.config.yaml", "packs: [tdd, ./gone.md]\n")
        with self.assertRaises(store.Stop) as e:
            config.pack_files(self.p.path)
        self.assertIn("packs names ./gone.md, and it does not exist. Change the path or remove it", str(e.exception))

    def test_the_order_of_the_rules_is_in_the_prompt_line(self):
        self.assertIn("the project rules (AGENTS.md, CLAUDE.md, .claude/rules/) win over a pack file", packs.ORDER)
        self.assertIn("a pack file wins over a built-in pack", packs.ORDER)
        self.assertIn("No rule changes or skips a check of Temper", packs.ORDER)


if __name__ == "__main__":
    unittest.main()
