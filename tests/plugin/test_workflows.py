"""The four workflows of the repository. They run for the first time at the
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
        self.assertIn("python3 tests/run.py", text)
        self.assertIn("gitleaks", text)
        self.assertIn("python3 tests/plugin/test_rules.py", text)

    def test_quality_saves_minutes(self):
        text = read("quality.yml")
        # A pull request: one cell. The week and a run by hand: the full matrix. No run on the push to main.
        pr, full = re.search(r"github.event_name == 'pull_request' && '(\[.*?\])' \|\| '(\[.*?\])'", text).groups()
        self.assertEqual(json.loads(pr), [{"os": "ubuntu-24.04", "python": "3.9"}])
        self.assertEqual(json.loads(full), [{"os": "ubuntu-24.04", "python": "3.9"},
                                            {"os": "ubuntu-24.04", "python": "3.x"},
                                            {"os": "macos-latest", "python": "3.x"}])
        self.assertNotIn("macos-15-intel", text)  # Intel macOS runners end in 2027
        self.assertNotRegex(text, r"\n  push:")
        self.assertIn("schedule:", text)
        self.assertIn("workflow_dispatch:", text)
        self.assertIn("cancel-in-progress: true", text)
        self.assertEqual(text.count("timeout-minutes:"), 3)
        # A pull request runs --quick; the week and a run by hand run the full suite.
        self.assertIn("python3 tests/run.py ${{ github.event_name == 'pull_request' && '--quick' || '' }}", text)
        # A pull request of documents only runs the fast tests.
        self.assertIn("steps.scope.outputs.full != 'true'", text)

    def test_the_week_does_not_run_while_the_repository_is_private(self):
        # A private repository pays for its minutes: the full matrix costs about 660 of them (macOS counts 10 times).
        text = read("quality.yml")
        rule = "(github.event_name != 'schedule' || !github.event.repository.private)"
        for job in ("tests", "secrets", "words", "quality"):
            block = re.search(r"\n  %s:\n((?:    .*\n|\n)*?)(?=\n  \w|\Z)" % job, text).group(1)
            self.assertIn(rule, block, job)

    def test_release_has_a_time_limit(self):
        self.assertIn("timeout-minutes: 90", read("release.yml"))

    def test_the_documents_only_pattern(self):
        pattern = re.search(r"grep -qvE '([^']+)'", read("quality.yml")).group(1)
        docs = ["README.md", "CHANGELOG.md", "NOTICE", "docs/flow.md", "docs/assets/flow-dark.svg"]
        code = ["plugin/README.md", "plugin/scripts/temper_lib/finish.py", "tests/run.py", ".github/workflows/quality.yml"]
        for name in docs:
            self.assertRegex(name, pattern, name)
        for name in code:
            self.assertNotRegex(name, pattern, name)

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

    def test_release_updates_a_release_that_exists(self):
        # A release made first in the page of the host has the same tag: the job updates it, and does not fail.
        text = read("release.yml")
        self.assertIn('if gh release view "${GITHUB_REF_NAME}" >/dev/null 2>&1; then', text)
        self.assertIn('gh release edit "${GITHUB_REF_NAME}" --title "$title" --notes-file notes.md', text)
        self.assertIn('gh release create "${GITHUB_REF_NAME}" --title "$title" --notes-file notes.md', text)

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
