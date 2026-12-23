"""The workflow guard (B5 of 0.1.2): a PreToolUse hook on the tool Skill. It only denies, or says nothing."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from clihelp import ROOT, Project

SKILL_GUARD = os.path.join(ROOT, "plugin", "scripts", "guard_skill.py")
MESSAGE = ("A Temper run is active (stage intent). The skill brainstorming is in `guard.skills`. Continue the run "
           "with `/temper:temper`, or stop the run first.")


class SkillGuard(unittest.TestCase):
    def setUp(self):
        self.home = os.path.realpath(tempfile.mkdtemp(prefix="temper-home-"))
        self.p = Project()
        self.p.write(".claude/temper.config.yaml", "guard.skills: [brainstorming, writing-plans]\n")

    def tearDown(self):
        self.p.remove()
        shutil.rmtree(self.home, ignore_errors=True)

    def start(self):
        self.assertEqual(self.p.run("start", "--stdin", stdin="hello").returncode, 0)

    def guard(self, skill, tool="Skill"):
        data = json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool, "cwd": self.p.path,
                           "tool_input": {"skill": skill}})
        result = subprocess.run([sys.executable, "-I", SKILL_GUARD], input=data, capture_output=True, text=True,
                                env=dict({k: v for k, v in os.environ.items() if k != "TEMPER_USER_FILE"}, HOME=self.home))
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def test_an_active_run_denies_a_listed_skill_with_the_message(self):
        self.start()
        data = json.loads(self.guard("brainstorming"))["hookSpecificOutput"]
        self.assertEqual((data["hookEventName"], data["permissionDecision"]), ("PreToolUse", "deny"))
        self.assertEqual(data["permissionDecisionReason"], MESSAGE)

    def test_no_run_allows_each_skill(self):
        self.assertEqual(self.guard("brainstorming"), "")

    def test_the_skills_of_temper_always_pass(self):
        self.p.write(".claude/temper.config.yaml", "guard.skills: [temper:grill-me]\n")
        self.start()
        self.assertEqual(self.guard("temper:grill-me"), "")
        self.assertEqual(self.guard("temper:teach-me"), "")

    def test_a_skill_that_is_not_listed_passes(self):
        self.start()
        self.assertEqual(self.guard("ticket-cli"), "")
        self.assertEqual(self.guard("other:brainstorming"), "")  # exact names, no pattern

    def test_the_default_list_is_empty(self):
        self.p.write(".claude/temper.config.yaml", "packs: [tdd]\n")
        self.start()
        self.assertEqual(self.guard("brainstorming"), "")

    def test_the_user_file_adds_skills(self):
        os.makedirs(os.path.join(self.home, ".config", "temper"))
        with open(os.path.join(self.home, ".config", "temper", "config.yaml"), "w") as f:
            f.write("guard.skills: [executing-plans]\n")
        self.start()
        self.assertIn("executing-plans", self.guard("executing-plans"))

    def test_another_tool_and_a_broken_input_say_nothing(self):
        self.start()
        self.assertEqual(self.guard("brainstorming", tool="Write"), "")
        result = subprocess.run([sys.executable, "-I", SKILL_GUARD], input="not json", capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
