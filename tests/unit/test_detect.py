"""detect.py: the check commands that the build files of a project show, and the coverage of a report file."""
import os
import sys
import time
import unittest

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import config, detect, install  # noqa: E402

JACOCO = ('<?xml version="1.0"?><report name="api"><package name="a"/>'
          '<counter type="INSTRUCTION" missed="10" covered="90"/><counter type="LINE" missed="25" covered="75"/>'
          '</report>')


class Suggest(unittest.TestCase):
    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.remove()

    def test_a_maven_project_with_jacoco_in_a_module_pom(self):
        """A real run (2026-12-08): jacoco was in api/pom.xml, and Temper said coverage was not measured."""
        self.p.write("pom.xml", "<project><modules><module>api</module></modules></project>")
        self.p.write("api/pom.xml", "<project><artifactId>jacoco-maven-plugin</artifactId>"
                                    "<artifactId>spotless-maven-plugin</artifactId></project>")
        found = detect.suggest(self.p.path)
        self.assertEqual(found["coverage"][0], "mvn -q verify")
        self.assertEqual(found["lint"][0], "mvn -q spotless:check")
        self.assertNotIn("security", found)

    def test_each_language_gets_its_own_commands(self):
        self.p.write("go.mod", "module x\n")
        self.assertEqual(detect.suggest(self.p.path)["coverage"][0], "go test -cover ./...")
        other = Project()
        try:
            other.write("package.json", '{"scripts": {"test": "jest", "lint": "eslint ."}}')
            found = detect.suggest(other.path)
            self.assertEqual((found["lint"][0], found["security"][0]), ("npm run lint", "npm audit --audit-level=high"))
            self.assertNotIn("coverage", found)
        finally:
            other.remove()

    def test_a_python_project_and_a_makefile_target_that_wins(self):
        self.p.write("pyproject.toml", "[tool.ruff]\n[tool.coverage.run]\n")
        self.p.write("Makefile", "lint:\n\tflake8\n")
        found = detect.suggest(self.p.path)
        self.assertEqual(found["coverage"][0], "python3 -m pytest -q --cov --cov-report=term")
        self.assertEqual(found["lint"][0], "make lint")

    def test_how_to_set_names_the_file_and_the_command(self):
        self.p.write("go.mod", "module x\n")
        lines = detect.how_to_set(self.p.path, ["coverage", "lint"])
        self.assertIn("Temper did not run coverage, lint: .claude/temper.config.yaml has no such command", lines[0])
        self.assertIn("    coverage: go test -cover ./...   # go test prints the coverage of each package", lines)
        empty = Project(git=False)
        try:
            self.assertIn("    security: <the security command of your project>",
                          detect.how_to_set(empty.path, ["security"]))
        finally:
            empty.remove()

    def test_init_writes_the_commands_that_it_finds_and_the_config_reads_them(self):
        self.p.write("pom.xml", "<project><artifactId>jacoco-maven-plugin</artifactId></project>")
        text = install.template(self.p.path)
        commands = config.parse(text)["check.commands"]
        self.assertEqual(commands["coverage"], "mvn -q verify")
        self.assertEqual(commands["test"], "mvn -q test")
        self.assertNotIn("lint", commands)
        self.assertIn("#  lint: <the lint command of your project>   # not found in the build files", text)


class Coverage(unittest.TestCase):
    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.remove()

    def test_a_jacoco_report_written_after_the_command_started(self):
        since = time.time() - 1
        self.p.write("api/target/site/jacoco/jacoco.xml", JACOCO)
        self.assertEqual(detect.report_coverage(self.p.path, since), 75.0)
        self.assertIsNone(detect.report_coverage(self.p.path, time.time() + 60))

    def test_lcov_and_cobertura_add_up(self):
        since = time.time() - 1
        self.p.write("coverage/lcov.info", "LF:10\nLH:5\nend_of_record\n")
        self.p.write("coverage.xml", '<coverage lines-valid="10" lines-covered="10"/>')
        self.assertEqual(detect.report_coverage(self.p.path, since), 75.0)

    def test_a_broken_report_is_left_out(self):
        self.p.write("jacoco.xml", "<report")
        self.assertIsNone(detect.report_coverage(self.p.path, 0))


if __name__ == "__main__":
    unittest.main()
