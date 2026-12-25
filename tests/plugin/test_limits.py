"""The limits of size."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import re
import unittest

from helpers import ROOT, plugin_files, read

MAX_FILES = 100
MAX_CLI_LINES = 15800  # 0.2.1: the Pipeline reads the host with no false green and drops a question left with no answer. 0.2.1: Write the test again at a new path, Back of the Build rewrite. 0.2.1: the questions of the Pipeline before a repair (the checkout, a check that fails only here, a quality job). 0.2.1: See it (the picture agent and its checks). 0.2.0: plan-decide choices, compile reds, a moved base, the Pipeline loop and quality gate
# the review guidelines, the way back to the plan from Review, and the question plan-decide with the rows of where
MAX_AGENTS = 10  # 0.1.1: verify proves a blocking finding; request writes the text in the form of the template
# 0.2.1: picture draws the change in the architecture of the repository (See it)
MAX_PROMPT_BYTES = 86000  # 0.2.0: the agents learn the faults of real runs (task wrong in Review, the proof of each criterion)
MAX_CONFIG_KEYS = 8  # 0.1.1: branch.name; 0.1.1: plan.review limits the cost of the review of the plan; review.guidelines adds the
# review rules of the project to the packs
MAX_FILE_BYTES = 100 * 1024
MAX_QUESTION_IDS = 19  # 0.2.0: handoff. 0.1.1: commands and guidelines (the first run in a repository), repair-design
MAX_CHECK_ROWS = 30
ALLOWED_QUESTION_IDS = {"repair-design", "intent-question", "approval-1", "branch", "baseline", "approval-2",
                     "file-other-group", "file-no-group", "build-failed", "findings", "lite-limit",
                     "approval-3", "second-start", "abandon", "handoff", "agent-failed", "see",
                        "commands", "guidelines"}
PROMPT_FOLDERS =("plugin/commands/", "plugin/agents/", "plugin/skills/", "plugin/packs/")


class Limits(unittest.TestCase):
    def test_files_in_plugin(self):
        self.assertLessEqual(len(plugin_files()), MAX_FILES)

    def test_cli_lines(self):
        lines = 0
        for rel in plugin_files():
            if rel.endswith(".py"):
                lines += len(read(rel).splitlines())
        self.assertLessEqual(lines, MAX_CLI_LINES)

    def test_agents(self):
        agents = [r for r in plugin_files() if r.startswith("plugin/agents/")]
        self.assertLessEqual(len(agents), MAX_AGENTS)
        data = json.loads(read("plugin/.claude-plugin/plugin.json"))
        self.assertLessEqual(len(data.get("agents", [])), MAX_AGENTS)

    def test_prompt_bytes(self):
        total = sum(os.path.getsize(os.path.join(ROOT, r)) for r in plugin_files()
                    if r.startswith(PROMPT_FOLDERS))
        self.assertLessEqual(total, MAX_PROMPT_BYTES)

    def test_config_keys(self):
        path = os.path.join(ROOT, "plugin", "templates", "temper.config.yaml")
        if not os.path.exists(path):
            return
        keys = [l for l in read("plugin/templates/temper.config.yaml").splitlines()
                if re.match(r"^[A-Za-z][\w.-]*\s*:", l)]
        self.assertLessEqual(len(keys), MAX_CONFIG_KEYS)

    def test_question_ids_and_check_rows(self):
        import sys
        sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
        from temper_lib import catalog
        self.assertLessEqual(len(catalog.QUESTION_IDS), MAX_QUESTION_IDS)
        self.assertLessEqual(set(catalog.QUESTION_IDS), ALLOWED_QUESTION_IDS)
        self.assertLessEqual(len(catalog.CHECK_ROWS), MAX_CHECK_ROWS)
        self.assertLessEqual(len(catalog.AGENTS), MAX_AGENTS)

    def test_size_of_each_file(self):
        for rel in plugin_files():
            self.assertLessEqual(os.path.getsize(os.path.join(ROOT, rel)), MAX_FILE_BYTES, rel)


if __name__ == "__main__":
    unittest.main()
