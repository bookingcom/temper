"""The four workflows of the repository. They run for the first time at the
release, so this test reads their text: Python has no YAML reader in its standard library."""
import isolate  # noqa: F401  (first: no test reads the user file)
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

    def test_quality_has_three_jobs(self):
        text = read("quality.yml")
        self.assertIn("pull_request:", text)
        self.assertEqual(re.findall(r"^  (\w+):$", text.split("\njobs:\n")[1], re.M), ["tests", "secrets", "words"])
        self.assertIn("ghcr.io/gitleaks/gitleaks:", text)  # not Docker Hub: its pulls failed on the runner
        self.assertIn("python3 tests/run.py", text)
        self.assertIn("gitleaks", text)
        self.assertIn("python3 tests/plugin/test_rules.py", text)

    def test_quality_saves_minutes(self):
        text = read("quality.yml")
        # A pull request and a merge to main: one cell. A run by hand: the full matrix. No week.
        one, full = re.search(r"github.event_name != 'workflow_dispatch' && '(\[.*?\])' \|\| '(\[.*?\])'", text).groups()
        self.assertEqual(json.loads(one), [{"os": "ubuntu-24.04", "python": "3.9"}])
        self.assertEqual(json.loads(full), [{"os": "ubuntu-24.04", "python": "3.9"},
                                            {"os": "ubuntu-24.04", "python": "3.x"},
                                            {"os": "macos-latest", "python": "3.x"}])
        self.assertNotIn("macos-15-intel", text)  # Intel macOS runners end in 2027
        self.assertIn("\n  push:\n    branches: [main]\n", text)  # after the merge of a pull request
        self.assertNotIn("schedule", text)
        self.assertIn("workflow_dispatch:", text)
        self.assertIn("cancel-in-progress: ${{ github.event_name == 'pull_request' }}", text)  # main runs each merge
        self.assertEqual(text.count("timeout-minutes:"), 3)
        # A pull request runs --quick; a merge to main and a run by hand run the default suite.
        self.assertIn("python3 tests/run.py ${{ github.event_name == 'pull_request' && '--quick' || '' }}", text)
        # A pull request of documents only runs the fast tests.
        self.assertIn("steps.scope.outputs.full != 'true'", text)

    def test_release_has_a_time_limit(self):
        text = read("release.yml")
        self.assertEqual(text.count("timeout-minutes:"), 6)  # each job

    def test_release_runs_five_jobs_at_the_same_time_then_the_release(self):
        text = read("release.yml")
        jobs = re.findall(r"^  ([\w-]+):$", text.split("\njobs:\n")[1], re.M)
        self.assertEqual(jobs, ["check-tag", "tests-python", "tests-maven", "tests-gradle", "tests-typescript",
                                "release"])
        self.assertIn("needs: [check-tag, tests-python, tests-maven, tests-gradle, tests-typescript]", text)
        self.assertEqual(text.count("needs:"), 1)  # the five jobs wait for nothing
        for tool in ("python", "maven", "gradle", "typescript"):
            self.assertIn("python3 tests/run.py --all --only %s" % tool, text)
        # The first failed job cancels the run: fail-fast works only in a matrix.
        self.assertEqual(text.count("if: failure()"), 5)
        self.assertEqual(text.count("gh run cancel ${{ github.run_id }}"), 5)
        self.assertIn("actions: write", text)

    def test_each_java_job_warms_only_its_own_tool(self):
        jobs = dict(re.findall(r"^  ([\w-]+):\n(.*?)(?=^  [\w-]+:\n|\Z)", read("release.yml"), re.M | re.S))
        self.assertIn("~/.m2/repository", jobs["tests-maven"])
        self.assertNotIn("gradle", jobs["tests-maven"])
        self.assertIn("~/.gradle/caches", jobs["tests-gradle"])
        self.assertNotIn("mvn", jobs["tests-gradle"])
        self.assertIn("key: maven-", jobs["tests-maven"])
        self.assertIn("key: gradle-", jobs["tests-gradle"])
        self.assertNotIn("cache", jobs["tests-python"])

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

    def test_release_has_the_java_files_before_the_suite(self):
        text = read("release.yml")
        self.assertIn("~/.m2/repository", text)
        self.assertLess(text.index("mvn -q test"), text.index("python3 tests/run.py --all --only maven"))
        self.assertLess(text.index("gradle -q test"), text.index("python3 tests/run.py --all --only gradle"))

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
