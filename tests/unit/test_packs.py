"""The packs: one Markdown file of rules each, at most 4 KB, read by the agents of its stages (SPEC 11)."""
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


if __name__ == "__main__":
    unittest.main()
