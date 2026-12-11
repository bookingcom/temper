"""The config, .claude/temper.config.yaml, with six keys."""
import os
import sys
import unittest

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import config, store  # noqa: E402

DEFAULTS = {"packs": ["tdd", "security", "architecture"], "review.block-on": ["critical", "high"],
            "autonomy.park-on-touch": [], "plan.review": "auto", "check.commands": {}, "check.env": {}}

FULL = """# Temper
packs: [tdd, security, quality]
review.block-on:
  - critical
autonomy.park-on-touch: ["**/auth/**", '**/payment/**']
check.commands:
  test: mvn -q test
  coverage: ./gradlew test jacocoTestReport   # the report
  lint: "npm run lint -- --max-warnings=0"
"""


class Parse(unittest.TestCase):
    def test_no_file_gives_the_defaults(self):
        self.assertEqual(config.parse(""), DEFAULTS)

    def test_each_form_of_the_five_keys(self):
        got = config.parse(FULL)
        self.assertEqual(got["packs"], ["tdd", "security", "quality"])
        self.assertEqual(got["review.block-on"], ["critical"])
        self.assertEqual(got["autonomy.park-on-touch"], ["**/auth/**", "**/payment/**"])
        self.assertEqual(got["check.commands"], {"test": "mvn -q test",
                                                 "coverage": "./gradlew test jacocoTestReport",
                                                 "lint": "npm run lint -- --max-warnings=0"})

    def test_plan_review_is_one_word_of_three(self):
        for word in ("auto", "always", "never"):
            self.assertEqual(config.parse("plan.review: %s\n" % word)["plan.review"], word)
        self.assertEqual(config.parse("plan.review: 'never'  # no review\n")["plan.review"], "never")
        for bad in ("plan.review: sometimes\n", "plan.review: [auto]\n", "plan.review:\n"):
            with self.assertRaises(store.Stop) as stop:
                config.parse(bad)
            self.assertIn("plan.review must be one of: auto, always, never", str(stop.exception))

    def test_check_env(self):
        got = config.parse("check.env:\n  JAVA_HOME: /opt/jdk-25   # the JDK\n  MAVEN_OPTS: \"-Xmx2g\"\n")
        self.assertEqual(got["check.env"], {"JAVA_HOME": "/opt/jdk-25", "MAVEN_OPTS": "-Xmx2g"})

    def test_check_env_with_a_bad_name(self):
        with self.assertRaises(store.Stop) as stop:
            config.parse("check.env:\n  JAVA-HOME: /opt\n")
        self.assertIn("check.env: JAVA-HOME is not a name of a variable.", stop.exception.line)

    def test_check_env_with_a_value_on_its_line(self):
        with self.assertRaises(store.Stop) as stop:
            config.parse("check.env: JAVA_HOME\n")
        self.assertIn("check.env needs one indented line for each variable, as NAME: value.", stop.exception.line)

    def test_an_empty_list(self):
        self.assertEqual(config.parse("packs: []\n")["packs"], [])

    def bad(self, text, words):
        with self.assertRaises(store.Stop) as stop:
            config.parse(text)
        line = stop.exception.line
        self.assertTrue(line.startswith("The file .claude/temper.config.yaml"), line)
        self.assertNotIn("\n", line)
        for word in words:
            self.assertIn(word, line)

    def test_an_unknown_key(self):
        self.bad("budget: 3\n", ["line 1", "budget"])

    def test_an_unknown_command_name(self):
        self.bad("check.commands:\n  build: make\n", ["line 2", "build"])

    def test_an_unknown_pack(self):
        self.bad("packs: [tdd, speed]\n", ["speed"])

    def test_a_list_key_with_a_text(self):
        self.bad("review.block-on: high\n", ["review.block-on", "list"])

    def test_commands_with_a_list(self):
        self.bad("check.commands: [make]\n", ["check.commands"])

    def test_an_empty_command(self):
        self.bad("check.commands:\n  test:\n", ["test"])

    def test_a_key_two_times(self):
        self.bad("packs: [tdd]\npacks: [git]\n", ["line 2", "packs"])

    def test_a_line_that_is_not_a_key(self):
        self.bad("packs [tdd]\n", ["line 1"])


class Load(unittest.TestCase):
    def test_reads_the_file_of_the_project(self):
        p = Project()
        try:
            self.assertEqual(config.load(p.path), DEFAULTS)
            p.write(".claude/temper.config.yaml", "check.commands:\n  test: gradle test\n")
            self.assertEqual(config.load(p.path)["check.commands"], {"test": "gradle test"})
        finally:
            p.remove()

    def test_start_stops_on_a_bad_config(self):
        p = Project()
        try:
            p.write(".claude/temper.config.yaml", "budget: 3\n")
            result = p.run("start", "--stdin", stdin="x")
            self.assertEqual(result.returncode, 1)
            self.assertIn("budget", result.stdout)
            self.assertFalse(os.path.exists(p.file(".temper/state.json")))
        finally:
            p.remove()

    def test_start_keeps_the_test_command_of_the_config(self):
        p = Project()
        try:
            p.write(".claude/temper.config.yaml", "check.commands:\n  test: mvn -q test\n")
            self.assertEqual(p.run("start", "--stdin", stdin="x").returncode, 0)
            import json
            with open(p.file(".temper/state.json")) as f:
                self.assertEqual(json.load(f)["test_command"], "mvn -q test")
        finally:
            p.remove()


if __name__ == "__main__":
    unittest.main()
