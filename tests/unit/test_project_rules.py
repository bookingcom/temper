"""The project rules: the section Project rules of intent.md, its sources, the branch form and the config."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "plugin", "scripts"))

from temper_lib import config, intent, rules, store  # noqa: E402

SECTION = ("## Project rules\n- Branch: `feature/{user}/{key}_{slug}` (source: AGENTS.md:3)\n"
           "- Command test: `mvn -q verify` (source: AGENTS.md:5)\n")


class Section(unittest.TestCase):
    def test_the_two_forms(self):
        found, reasons = intent.project_rules("# Intent: x\n\n" + SECTION)
        self.assertEqual(reasons, [])
        self.assertEqual(found, {"branch": {"form": "feature/{user}/{key}_{slug}", "source": "AGENTS.md:3"},
                                 "commands": {"test": {"command": "mvn -q verify", "source": "AGENTS.md:5"}}})

    def test_no_section_and_none_are_no_rule(self):
        self.assertEqual(intent.project_rules("# Intent: x\n")[0], {"branch": None, "commands": {}})
        self.assertEqual(intent.project_rules("## Project rules\nNone.\n"), ({"branch": None, "commands": {}}, []))

    def test_another_form_fails(self):
        _, reasons = intent.project_rules("## Project rules\n- Branches start with feature/ (AGENTS.md)\n"
                                          "- Branch: `feature/{ticket}-{slug}` (source: AGENTS.md:3)\n"
                                          "- Command build: `make` (source: AGENTS.md:4)\n")
        self.assertEqual(len(reasons), 3, reasons)
        self.assertIn("is not in a form of Temper", reasons[0])
        self.assertEqual(reasons[1], "Project rules: the branch form feature/{ticket}-{slug} has the field {ticket}; "
                                     "the fields are {user}, {key} and {slug}")
        self.assertIn(intent.ROW_RULES, [row for row, _ in intent.problems("## Project rules\n- x\n")])


class Sources(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        with open(os.path.join(self.root, "AGENTS.md"), "w") as f:
            f.write("# Rules\n\nBranch: feature/<user>/<key>_<slug>\n\nTests: mvn -q verify\n")

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_a_source_line_of_a_project_instruction(self):
        found = intent.project_rules(SECTION)[0]
        self.assertEqual(rules.source_problems(self.root, found), [])

    def test_a_line_that_does_not_exist_and_a_file_that_is_no_instruction(self):
        found = intent.project_rules("## Project rules\n- Branch: `x/{slug}` (source: AGENTS.md:9)\n"
                                     "- Command lint: `make lint` (source: Makefile:1)\n")[0]
        self.assertEqual(rules.source_problems(self.root, found), [
            "Project rules: AGENTS.md has 5 lines, so the source AGENTS.md:9 of the branch does not exist",
            "Project rules: the source Makefile:1 of the command lint is not a project instruction of this "
            "repository (AGENTS.md)"])

    def test_a_file_of_the_rules_folder_is_a_project_instruction(self):
        """B2 of 0.1.2: .claude/rules/*.md has the rank of AGENTS.md and CLAUDE.md."""
        from temper_lib import repo
        os.makedirs(os.path.join(self.root, ".claude", "rules", "java"))
        for rel in (".claude/rules/git.md", ".claude/rules/java/style.md", ".claude/rules/notes.txt"):
            with open(os.path.join(self.root, rel), "w") as f:
                f.write("# Git\n\nBranch: team/<key>-<slug>\n")
        self.assertEqual(repo.instruction_files(self.root),
                         ["AGENTS.md", ".claude/rules/git.md", ".claude/rules/java/style.md"])
        # the product, design and security documents of the project: each agent reads them; a root SECURITY.md is
        # the vulnerability report policy of the host, not a threat model
        for rel in ("PRODUCT.md", "docs/DESIGN.md", "docs/SECURITY.md", "SECURITY.md"):
            os.makedirs(os.path.dirname(os.path.join(self.root, rel)), exist_ok=True)
            with open(os.path.join(self.root, rel), "w") as f:
                f.write("# %s\n" % rel)
        self.assertEqual(repo.instruction_files(self.root),
                         ["AGENTS.md", "PRODUCT.md", "docs/DESIGN.md", "docs/SECURITY.md", ".claude/rules/git.md",
                          ".claude/rules/java/style.md"])
        self.assertIn(".claude/rules/git.md", repo.instruction_line(self.root))
        found = intent.project_rules("## Project rules\n- Branch: `team/{key}-{slug}` (source: .claude/rules/git.md:3)\n")[0]
        self.assertEqual(rules.source_problems(self.root, found), [])


class Render(unittest.TestCase):
    def test_each_field(self):
        self.assertEqual(rules.render("feature/{user}/{key}_{slug}", "ana", "ABC-1", "abc-1-limit-the-cart"),
                         "feature/ana/ABC-1_limit-the-cart")
        self.assertEqual(rules.render(rules.DEFAULT, None, "ABC-1", "limit-the-cart"), "feature/ABC-1-limit-the-cart")

    def test_with_no_key_or_user_the_parts_around_go(self):
        self.assertEqual(rules.render("feature/{user}/{key}_{slug}", "ana", None, "limit"), "feature/ana/limit")
        self.assertEqual(rules.render("feature/{user}/{key}_{slug}", "", None, "limit"), "feature/limit")
        self.assertEqual(rules.render("{slug}-{key}", None, None, "limit"), "limit")


class Config(unittest.TestCase):
    def test_the_key_branch_name(self):
        self.assertEqual(config.parse("branch.name: feature/{user}/{key}_{slug}\n")["branch.name"],
                         "feature/{user}/{key}_{slug}")
        self.assertIsNone(config.parse("")["branch.name"])
        with self.assertRaises(store.Stop) as stop:
            config.parse("branch.name: feature/{key}\n")
        self.assertIn("has no {slug}", stop.exception.line)

    def test_a_declared_rule_wins_over_the_config_for_the_run(self):
        root = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(root, ".claude"))
            os.makedirs(os.path.join(root, ".temper"))
            with open(os.path.join(root, config.REL), "w") as f:
                f.write("check.commands:\n  test: make test\n  lint: make lint\n")
            declared = intent.project_rules(SECTION)[0]
            with open(os.path.join(root, ".temper", "state.json"), "w") as f:
                json.dump({"project_rules": declared, "route": "full"}, f)
            self.assertEqual(config.load(root)["check.commands"], {"test": "mvn -q verify", "lint": "make lint"})
            self.assertEqual(config.load(root)["branch.name"], "feature/{user}/{key}_{slug}")
            self.assertEqual(config.load(root, rules=False)["check.commands"]["test"], "make test")
            with open(os.path.join(root, config.REL), "w") as f:  # coverage was the test command: it follows
                f.write("check.commands:\n  test: make test\n  coverage: make test\n")
            self.assertEqual(config.load(root)["check.commands"], {"test": "mvn -q verify", "coverage": "mvn -q verify"})
            with open(os.path.join(root, config.REL), "w") as f:  # another coverage command stays
                f.write("check.commands:\n  test: make test\n  coverage: make cover\n")
            self.assertEqual(config.load(root)["check.commands"]["coverage"], "make cover")
            self.assertEqual(rules.box_lines(root, {"project_rules": declared}), [
                "Branch feature/{user}/{key}_{slug} (AGENTS.md:3): wins over the default of Temper "
                "(feature/{key}-{slug})",
                "Command test mvn -q verify (AGENTS.md:5): wins over the config (make test)"])
        finally:
            shutil.rmtree(root)


class BranchFor(unittest.TestCase):
    def test_the_form_of_the_config_with_the_user_of_git(self):
        root = tempfile.mkdtemp()
        try:
            subprocess.run(["git", "init", "-q", root], check=True)
            subprocess.run(["git", "-C", root, "config", "user.email", "ana.b@example.invalid"], check=True)
            os.makedirs(os.path.join(root, ".claude"))
            with open(os.path.join(root, config.REL), "w") as f:
                f.write("branch.name: feature/{user}/{key}_{slug}\n")
            state = {"slug": "limit-the-cart", "key": "ABC-1", "route": "full"}
            self.assertEqual(rules.branch_for(root, state), "feature/ana.b/ABC-1_limit-the-cart")
            self.assertEqual(rules.branch_for(root, dict(state, key=None)), "feature/ana.b/limit-the-cart")
            self.assertEqual(rules.form_of(root, dict(state, route="bug"))[1], config.REL)
            # the folder abc-1-limit-the-cart-2 exists because of another run: the branch has no -2
            named = dict(state, slug="abc-1-limit-the-cart-2", branch_slug="limit-the-cart")
            self.assertEqual(rules.branch_for(root, named), "feature/ana.b/ABC-1_limit-the-cart")
        finally:
            shutil.rmtree(root)


if __name__ == "__main__":
    unittest.main()
