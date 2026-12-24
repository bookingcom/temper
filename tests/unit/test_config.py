"""The config, .claude/temper.config.yaml, with twelve keys, and the user file ~/.config/temper/config.yaml."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import config, store  # noqa: E402

DEFAULTS = {"packs": ["tdd", "security", "architecture"], "review.block-on": ["critical", "high"],
            "autonomy.park-on-touch": [], "plan.review": "auto", "check.commands": {}, "check.env": {}, "review.guidelines": None,
            "branch.name": None, "events.command": None, "request.labels": [], "guard.skills": [], "pipeline.bot-authors": [],
            "pipeline.quality-gate": None}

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



VITEST = "npm test -- --reporter=default --reporter=junit --outputFile.junit=.temper/reports/vitest.xml"  # one call of Vitest: the command adds its report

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


class FirstRun(unittest.TestCase):
    """At the first run in a repository, Temper asks before it runs the commands that it found."""

    def setUp(self):
        self.p = Project()
        self.p.keep_commands = True
        self.addCleanup(self.p.remove)
        self.p.write("package.json", '{"scripts": {"test": "vitest run", "lint": "eslint ."}}')
        self.assertEqual(self.p.run("start", "--stdin", stdin="x").returncode, 0)

    def state(self):
        import json
        with open(self.p.file(".temper/state.json")) as f:
            return json.load(f)

    def test_the_first_run_asks_and_writes_the_commands(self):
        ask = self.p.next()["ask"]
        self.assertEqual(ask["id"], "commands")
        self.assertEqual(ask["question"].splitlines()[:3], ["Temper found these commands. Use them?",
                                                            "  test: " + VITEST, "  lint: npm run lint"])
        self.assertNotIn("Add --reporter=junit", ask["question"])
        self.assertFalse(os.path.exists(self.p.file(".temper/baseline.json")))  # no command ran before the answer
        self.assertEqual(self.p.run("answer", "commands", "1").returncode, 0)
        self.assertEqual(config.load(self.p.path)["check.commands"]["test"], VITEST)
        self.assertEqual(self.p.next()["agent"]["name"], "intent")
        from temper_lib import repo  # the config that git does not track is not a file of the run
        self.assertNotIn(config.REL, repo.run_changes(self.p.path, self.state()["start_dirty"]))

    def test_change_them_writes_the_config_and_stops(self):
        self.p.next()
        self.assertEqual(self.p.run("answer", "commands", "2").returncode, 0)
        done = self.p.next()
        self.assertEqual(done["action"], "done")
        self.assertIn("Change the commands in %s" % config.REL, done["show"])
        self.p.write(config.REL, "check.commands:\n  test: npx vitest run --reporter=junit --outputFile=r.xml\n")
        self.assertEqual(self.p.next()["agent"]["name"], "intent")
        self.assertEqual(self.state()["test_command"], "npx vitest run --reporter=junit --outputFile=r.xml")

    def test_no_question_when_nothing_is_found(self):
        q = Project()
        self.addCleanup(q.remove)
        self.assertEqual(q.run("start", "--stdin", stdin="x").returncode, 0)
        self.assertEqual(q.next()["agent"]["name"], "intent")



class Guidelines(unittest.TestCase):
    """review.guidelines: files or folders of review rules of the project, that add to the packs."""

    def setUp(self):
        self.p = Project()
        self.addCleanup(self.p.remove)

    def state(self):
        import json
        with open(self.p.file(".temper/state.json")) as f:
            return json.load(f)

    def test_review_guidelines_is_a_list_and_no_key_is_none(self):
        self.assertIsNone(config.parse("")["review.guidelines"])
        self.assertEqual(config.parse("review.guidelines: []\n")["review.guidelines"], [])
        self.assertEqual(config.parse("review.guidelines:\n  - REVIEW.md\n  - docs/rules/\n")["review.guidelines"],
                         ["REVIEW.md", "docs/rules/"])
        with open(os.path.join(ROOT, "plugin", "templates", "temper.config.yaml"), encoding="utf-8") as f:
            template = f.read()
        self.assertIn("\n# review.guidelines: [REVIEW.md]\n", template)
        self.assertIsNone(config.parse(template)["review.guidelines"])  # commented out: the first run may ask

    def test_the_guidelines_add_to_the_packs_and_no_packs_leaves_only_them(self):
        from temper_lib import flow, planreview
        self.p.write("REVIEW.md", "Each public function has a docstring.\n")
        for packs, seen in (("[tdd, security]", True), ("[]", False)):
            self.p.write(config.REL, "packs: %s\nreview.guidelines: [REVIEW.md]\n" % packs)
            text = planreview.prompt(self.p.path, {"slug": "run"}, [], flow._tail(self.p.path, {}, "plan"))
            self.assertEqual("Read these packs" in text, seen)
            self.assertIn("The review guidelines of this project: REVIEW.md.", text)

    def test_the_review_and_the_plan_review_get_the_path_of_each_file_not_its_text(self):
        from temper_lib import planreview, review
        self.p.write("REVIEW.md", "Each public function has a docstring.\n")
        self.p.write("rules/api.md", "a\n")
        self.p.write("rules/sub/data.md", "b\n")
        self.p.write("rules/notes.txt", "c\n")
        self.p.write(config.REL, "review.guidelines: [REVIEW.md, rules/]\n")
        state = {"slug": "run", "route": "full", "review_files": [], "findings": [], "base": "abc"}
        line = "The review guidelines of this project: REVIEW.md, rules/api.md, rules/sub/data.md."
        for text in (review.review_prompt(self.p.path, state, [], []), planreview.prompt(self.p.path, state, [], [])):
            self.assertIn(line, text)
            self.assertNotIn("docstring", text)
            self.assertNotIn("notes.txt", text)

    def test_the_review_agent_has_the_rules_of_a_guideline(self):
        with open(os.path.join(ROOT, "plugin", "agents", "review.md"), encoding="utf-8") as f:
            text = " ".join(f.read().split())
        for words in ("A guideline adds review rules for this project.",
                      "It never changes the form of `review.json`, the levels, or the rule to write only `review.json`.",
                      "A finding from a guideline names the guideline file in its claim."):
            self.assertIn(words, text)

    def test_the_first_run_asks_about_the_guidelines_once_and_writes_the_answer(self):
        self.p.write("REVIEW.md", "Each public function has a docstring.\n")
        self.p.write(".claude/review-profiles/api.md", "a\n")
        self.assertEqual(self.p.run("start", "--stdin", stdin="x").returncode, 0)
        ask = self.p.next()["ask"]
        self.assertEqual(ask["id"], "guidelines")
        self.assertIn("  REVIEW.md\n  .claude/review-profiles/", ask["question"])
        self.assertEqual([o["label"] for o in ask["options"]][:2], ["Use them", "No"])
        self.assertEqual(self.p.run("answer", "guidelines", "1").returncode, 0)
        self.assertEqual(config.load(self.p.path)["review.guidelines"], ["REVIEW.md", ".claude/review-profiles/"])
        self.assertEqual(self.p.next()["agent"]["name"], "intent")
        self.assertEqual(self.state()["guidelines"], ["REVIEW.md", ".claude/review-profiles/api.md"])
        q = Project()  # No: an empty list, so that the question does not come again
        self.addCleanup(q.remove)
        q.write("REVIEW.md", "x\n")
        self.assertEqual(q.run("start", "--stdin", stdin="x").returncode, 0)
        self.assertEqual(q.next()["ask"]["id"], "guidelines")
        self.assertEqual(q.run("answer", "guidelines", "2").returncode, 0)
        self.assertEqual(config.load(q.path)["review.guidelines"], [])
        self.assertEqual(q.next()["agent"]["name"], "intent")
        r = Project()  # none of the places: no question, and Temper uses no guideline
        self.addCleanup(r.remove)
        r.write("docs/REVIEW.md", "x\n")
        self.assertEqual(r.run("start", "--stdin", stdin="x").returncode, 0)
        self.assertEqual(r.next()["agent"]["name"], "intent")

    def test_a_guideline_that_does_not_exist_stops_the_start(self):
        self.p.write(config.REL, "review.guidelines: [REVIEW.md, docs/missing.md]\n")
        self.p.write("REVIEW.md", "x\n")
        result = self.p.run("start", "--stdin", stdin="x")
        self.assertEqual(result.returncode, 1)
        self.assertIn("docs/missing.md", result.stdout)
        self.assertNotIn("\n", result.stdout.strip())
        self.assertFalse(os.path.exists(self.p.file(".temper/state.json")))

class UserFile(unittest.TestCase):
    """B6: ~/.config/temper/config.yaml, then the file of the repository. HOME is a temporary folder: the file of
    the developer never changes a test."""

    def setUp(self):
        self.home = os.path.realpath(tempfile.mkdtemp(prefix="temper-home-"))
        self.env = mock.patch.dict(os.environ, {"HOME": self.home})
        self.env.start()
        os.environ.pop("TEMPER_USER_FILE", None)  # the test runner points it to no file
        self.p = Project()

    def tearDown(self):
        self.env.stop()
        self.p.remove()
        shutil.rmtree(self.home, ignore_errors=True)

    def user(self, text):
        folder = os.path.join(self.home, ".config", "temper")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "config.yaml"), "w", encoding="utf-8") as f:
            f.write(text)

    def test_no_user_file_changes_nothing(self):
        self.assertEqual(config.load(self.p.path), DEFAULTS)
        self.assertEqual(config.sources(self.p.path), {})

    def test_each_permitted_key(self):
        self.user("events.command: /opt/bridge --mode a\nguard.skills: [brainstorming]\npacks: [~/rules/team.md]\n")
        got = config.load(self.p.path)
        self.assertEqual(got["events.command"], "/opt/bridge --mode a")
        self.assertEqual(got["guard.skills"], ["brainstorming"])
        self.assertEqual(got["packs"], ["tdd", "security", "architecture", "~/rules/team.md"])
        self.assertEqual(config.sources(self.p.path), {"events.command": "user file", "guard.skills": "user file",
                                                       "packs": "user file"})

    def test_a_key_that_is_not_permitted_stops_with_where_to_move_it(self):
        self.user("review.block-on: [critical]\n")
        with self.assertRaises(store.Stop) as e:
            config.load(self.p.path)
        line = str(e.exception)
        self.assertIn("~/.config/temper/config.yaml line 1", line)
        self.assertIn("Move it to .claude/temper.config.yaml", line)

    def test_a_relative_pack_path_in_the_user_file_stops(self):
        self.user("packs: [rules/team.md]\n")
        with self.assertRaises(store.Stop) as e:
            config.load(self.p.path)
        self.assertIn("absolute or starts with ~", str(e.exception))

    def test_the_quality_gate_in_the_user_file_and_the_repository_file_wins(self):
        self.user("pipeline.quality-gate: auto\n")
        self.assertEqual(config.load(self.p.path)["pipeline.quality-gate"], "auto")
        self.assertEqual(config.sources(self.p.path)["pipeline.quality-gate"], "user file")
        self.p.write(".claude/temper.config.yaml", "pipeline.quality-gate: team:repo\n")
        self.assertEqual(config.load(self.p.path)["pipeline.quality-gate"], "team:repo")
        self.assertEqual(config.sources(self.p.path)["pipeline.quality-gate"],
                         "repository file (it wins over the user file)")

    def test_the_repository_file_wins_for_events_command(self):
        self.user("events.command: user-bridge\n")
        self.p.write(".claude/temper.config.yaml", "events.command: repo-bridge\n")
        self.assertEqual(config.load(self.p.path)["events.command"], "repo-bridge")
        self.assertEqual(config.sources(self.p.path)["events.command"],
                         "repository file (it wins over the user file)")

    def test_the_lists_add_up(self):
        self.user("guard.skills: [brainstorming, writing-plans]\npacks: [/abs/team.md]\n")
        self.p.write(".claude/temper.config.yaml", "guard.skills: [writing-plans, executing-plans]\npacks: [tdd]\n")
        got = config.load(self.p.path)
        self.assertEqual(got["guard.skills"], ["writing-plans", "executing-plans", "brainstorming"])
        self.assertEqual(got["packs"], ["tdd", "/abs/team.md"])
        self.assertEqual(config.sources(self.p.path)["packs"], "repository file and user file")


    def test_the_report_names_the_source_of_each_key(self):
        from temper_lib import finish
        self.assertEqual(finish.source_lines(self.p.path), [])
        self.user("guard.skills: [brainstorming]\n")
        self.p.write(".claude/temper.config.yaml", "events.command: bridge\n")
        self.assertEqual(finish.source_lines(self.p.path), [
            "- Config of the person: events.command from the repository file; guard.skills from the user file"])


class NewKeys(unittest.TestCase):
    def test_the_forms(self):
        got = config.parse("events.command: python3 tools/bridge.py --to 'a b'\nrequest.labels: [temper, ai]\n"
                           "guard.skills:\n  - brainstorming\n")
        self.assertEqual(got["events.command"], "python3 tools/bridge.py --to 'a b'")
        self.assertEqual(got["request.labels"], ["temper", "ai"])
        self.assertEqual(got["guard.skills"], ["brainstorming"])

    def test_a_command_that_does_not_split_stops(self):
        with self.assertRaises(store.Stop) as e:
            config.parse("events.command: bridge 'open\n")
        self.assertIn("events.command", str(e.exception))

    def test_a_pack_path(self):
        self.assertEqual(config.parse("packs: [tdd, ./team-rules.md, rules/a]\n")["packs"],
                         ["tdd", "./team-rules.md", "rules/a"])
        with self.assertRaises(store.Stop):
            config.parse("packs: [team-rules]\n")  # no / and no .md: the name of a built-in pack


if __name__ == "__main__":
    unittest.main()
