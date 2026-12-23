"""The quality gate of the Pipeline stage (item 12): the review agent reads the gate with the SonarQube tools of its
session and writes quality.json; Temper reads only that file. A real request (2026-12-22) failed its quality gate
with 8 new issues and 78% coverage, and Temper did not see it."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import shutil
import sys
import tempfile
import unittest

from clihelp import ROOT

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import config, pipequality, ready  # noqa: E402

BRANCH, HEAD = "feature/x", "a" * 40
FAILED = {"head": HEAD, "gate": "failed",
          "conditions": [{"metric": "new_coverage", "actual": "78.0", "threshold": "80"},
                         {"metric": "new_violations", "actual": "8", "threshold": "0"}],
          "issues": [{"file": "src/A.java", "line": 12, "rule": "java:S1192", "severity": "MAJOR",
                      "message": "Define a constant for this literal."},
                     {"file": None, "line": None, "rule": "java:S100", "severity": "MINOR", "message": "A name."}]}


class Gate(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)

    def write(self, data):
        path = pipequality.path(self.root, BRANCH)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(data, f)

    def test_the_config_takes_a_project_of_sonarqube(self):
        os.makedirs(os.path.join(self.root, ".claude"))
        with open(os.path.join(self.root, config.REL), "w") as f:
            f.write("pipeline.quality-gate: sonarqube:team:repo\n")
        self.assertEqual(config.load(self.root)["pipeline.quality-gate"], "sonarqube:team:repo")
        with open(os.path.join(self.root, config.REL), "w") as f:
            f.write("pipeline.quality-gate: other:repo\n")
        with self.assertRaises(Exception):
            config.load(self.root)

    def test_a_gate_with_no_project_key_lets_the_agent_find_the_project(self):
        self.assertIsNone(pipequality.form_problem("sonarqube"))
        self.assertIsNotNone(pipequality.form_problem("sonarqube:"))
        self.assertTrue(pipequality.needed({}, "sonarqube", HEAD))
        text = pipequality.prompt(self.root, BRANCH, "https://host/r/-/merge_requests/9", 9, "sonarqube", HEAD)
        self.assertIn("Find the project key of SonarQube for this repository", text)
        self.assertNotIn("project None", text)
        self.assertNotEqual(pipequality.item({}, "sonarqube", HEAD)[0], ready.NOT_APPLICABLE)

    def test_no_project_of_a_repository_does_not_block_a_gate_of_the_user_file(self):
        self.write({"head": HEAD, "gate": "no-project"})
        got, problem = pipequality.read(self.root, BRANCH, HEAD)
        self.assertIsNone(problem)
        state, why = pipequality.item({"quality": got}, "sonarqube", HEAD)
        self.assertEqual(state, ready.NOT_APPLICABLE)
        self.assertIn("no SonarQube project", why)
        self.assertNotEqual(pipequality.item({"quality": got}, "sonarqube:team:repo", HEAD)[0], ready.NOT_APPLICABLE)
        self.assertIn("write gate no-project", pipequality.prompt(self.root, BRANCH, "u", 9, "sonarqube", HEAD))
        self.assertNotIn("no-project", pipequality.prompt(self.root, BRANCH, "u", 9, "sonarqube:team:repo", HEAD))
        self.write({"head": HEAD, "gate": "unknown"})
        got, _ = pipequality.read(self.root, BRANCH, HEAD)
        self.assertEqual(pipequality.item({"quality": got}, "sonarqube", HEAD)[0], ready.NOT_MEASURED)

    def test_no_gate_in_the_config_is_not_applicable(self):
        self.assertEqual(pipequality.item({}, None, HEAD)[0], ready.NOT_APPLICABLE)
        self.assertFalse(pipequality.needed({}, None, HEAD))

    def test_a_new_head_needs_the_agent_and_the_prompt_names_the_tools_and_the_file(self):
        self.assertTrue(pipequality.needed({}, "sonarqube:team:repo", HEAD))
        self.assertFalse(pipequality.needed({"quality": {"head": HEAD}}, "sonarqube:team:repo", HEAD))
        text = pipequality.prompt(self.root, BRANCH, "https://host/r/-/merge_requests/9", 9,
                                  "sonarqube:team:repo", HEAD)
        for part in ("SonarQube", "team:repo", "9", HEAD, os.path.relpath(pipequality.path(self.root, BRANCH),
                                                                           self.root), '"gate"',
                     "tool catalog", "pullRequest"):
            self.assertIn(part, text)

    def test_a_failed_gate_fails_item_12_with_its_conditions(self):
        self.write(FAILED)
        got, problem = pipequality.read(self.root, BRANCH, HEAD)
        self.assertIsNone(problem)
        state, why = pipequality.item({"quality": got}, "sonarqube:team:repo", HEAD)
        self.assertEqual(state, ready.FAIL)
        self.assertIn("new_coverage 78.0 (needs 80)", why)
        self.assertIn("2 issues", why)

    def test_a_passed_gate_passes_and_no_analysis_is_not_known(self):
        self.write(dict(FAILED, gate="passed", conditions=[], issues=[]))
        got, _ = pipequality.read(self.root, BRANCH, HEAD)
        self.assertEqual(pipequality.item({"quality": got}, "sonarqube:team:repo", HEAD)[0], ready.PASS)
        self.write(dict(FAILED, gate="none", conditions=[], issues=[]))
        got, _ = pipequality.read(self.root, BRANCH, HEAD)
        self.assertEqual(pipequality.item({"quality": got}, "sonarqube:team:repo", HEAD)[0], ready.NOT_MEASURED)

    def test_a_file_of_another_head_or_a_bad_form_is_a_problem(self):
        self.write(dict(FAILED, head="b" * 40))
        got, problem = pipequality.read(self.root, BRANCH, HEAD)
        self.assertEqual(got["gate"], "unknown")
        self.assertIn("quality.json", problem)
        self.write({"gate": "maybe"})
        self.assertIsNotNone(pipequality.read(self.root, BRANCH, HEAD)[1])

    def test_each_issue_with_a_file_is_a_thread_of_a_bot_for_the_fix_agent(self):
        self.write(FAILED)
        got, _ = pipequality.read(self.root, BRANCH, HEAD)
        found = pipequality.threads({"quality": got})
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0]["path"], found[0]["line"], found[0]["bot"]), ("src/A.java", 12, True))
        self.assertIn("java:S1192", found[0]["body"])
        self.assertEqual(pipequality.threads({"quality": got, "tried": [found[0]["id"]]}), [])

    def test_the_lines_say_what_fails_and_what_temper_does(self):
        self.write(FAILED)
        got, _ = pipequality.read(self.root, BRANCH, HEAD)
        lines = pipequality.lines({"quality": got})
        self.assertTrue(lines[0].startswith("The quality gate of SonarQube fails"))
        self.assertTrue(any("src/A.java:12" in line for line in lines))


if __name__ == "__main__":
    unittest.main()


class AcceptanceIssues(unittest.TestCase):
    def test_an_issue_in_an_acceptance_test_is_named_as_yours(self):
        data = {"quality": {"head": "h", "gate": "failed", "conditions": [], "issues": [
            {"file": "tests/CreditAcceptanceTest.java", "line": 3, "rule": "java:S5785", "severity": "MINOR",
             "message": "Use hasToString."}]}}
        text = "\n".join(pipequality.lines(data))
        self.assertIn("tests/CreditAcceptanceTest.java:3 java:S5785: Use hasToString. (an acceptance test: yours)", text)
        self.assertIn("Temper does not change an acceptance test", text)
