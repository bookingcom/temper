"""The four workflows of the repository (SPEC section 13; PLAN step 11). They run for the first time at the
release, so this test reads their text: Python has no YAML reader in its standard library."""
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FOLDER = os.path.join(ROOT, ".github", "workflows")


def read(name):
    with open(os.path.join(FOLDER, name), encoding="utf-8") as f:
        return f.read()


class Workflows(unittest.TestCase):
    def test_the_four_workflows_are_there(self):
        self.assertEqual(sorted(os.listdir(FOLDER)), ["pages.yml", "quality.yml", "release-bump.yml", "release.yml"])

    def test_each_action_has_a_fixed_version(self):
        for name in os.listdir(FOLDER):
            for action in re.findall(r"uses:\s*(\S+)", read(name)):
                self.assertRegex(action, r"@v\d+(\.\d+)*$", "%s: %s" % (name, action))

    def test_quality_has_one_required_job_that_needs_the_others(self):
        text = read("quality.yml")
        self.assertIn("pull_request:", text)
        self.assertRegex(text, r"\n  quality:\n(    .*\n)*    needs: \[tests, secrets, words\]")
        for cell in ('{ os: ubuntu-24.04, python: "3.9" }', '{ os: ubuntu-24.04, python: "3.x" }',
                     '{ os: macos-latest, python: "3.x" }'):
            self.assertIn(cell, text)
        self.assertNotIn("macos-15-intel", text)  # Intel macOS runners end in 2027
        self.assertIn("python3 tests/run.py", text)
        self.assertIn("gitleaks", text)
        self.assertIn("python3 tests/plugin/test_rules.py", text)

    def test_no_job_runs_on_ubuntu_latest(self):
        # ubuntu-latest is Ubuntu 26.04, which has no build of Python 3.9 for setup-python.
        for name in ("quality.yml", "release.yml", "release-bump.yml", "pages.yml"):
            self.assertNotRegex(read(name), r"(runs-on|os): ubuntu-latest", name)

    def test_release_checks_the_tag_against_the_version(self):
        text = read("release.yml")
        self.assertIn("tags: [\"v*\"]", text)
        self.assertIn("python3 tests/run.py", text)
        self.assertIn("plugin/.claude-plugin/plugin.json", text)
        self.assertIn("CHANGELOG.md", text)
        version = json.load(open(os.path.join(ROOT, "plugin", ".claude-plugin", "plugin.json")))["version"]
        self.assertRegex(version, r"^0\.\d+\.\d+$")

    def test_release_bump_is_started_by_hand_and_pushes_a_branch(self):
        text = read("release-bump.yml")
        self.assertIn("workflow_dispatch:", text)
        self.assertIn("plugin/.claude-plugin/plugin.json", text)
        self.assertIn("CHANGELOG.md", text)
        self.assertIn("git push origin", text)

    def test_pages_publishes_the_folder_docs(self):
        text = read("pages.yml")
        self.assertIn("source: ./docs", text)
        self.assertIn("deploy-pages", text)


if __name__ == "__main__":
    unittest.main()
