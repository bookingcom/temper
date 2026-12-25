"""detect.py: the check commands that the build files of a project show, and the coverage of a report file."""
import isolate  # noqa: F401  (first: no test reads the user file)
import builtins
import os
import sys
import unittest
from unittest import mock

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
        self.p.write("api/pom.xml", '<project xmlns="http://maven.apache.org/POM/4.0.0"><build><plugins>'
                                    "<plugin><artifactId>jacoco-maven-plugin</artifactId></plugin>"
                                    "<plugin><artifactId>spotless-maven-plugin</artifactId></plugin>"
                                    "</plugins></build></project>")
        found = detect.suggest(self.p.path)
        self.assertEqual(found["coverage"][0], "mvn -q verify")
        self.assertEqual(found["lint"][0], "mvn -q spotless:check")
        self.assertNotIn("security", found)

    def test_each_language_gets_its_own_commands(self):
        self.p.write("go.mod", "module x\n")
        self.assertNotIn("coverage", detect.suggest(self.p.path))  # go test writes no report that Temper reads
        self.assertEqual(detect.suggest(self.p.path)["lint"][0], "go vet ./...")
        other = Project()
        try:
            other.write("package.json", '{"scripts": {"test": "jest", "lint": "eslint ."}}')
            found = detect.suggest(other.path)
            self.assertEqual((found["lint"][0], found["security"][0]), ("npm run lint", "npm audit --audit-level=high"))
            self.assertNotIn("coverage", found)
        finally:
            other.remove()
        # TypeScript: the tool of the lockfile; the type check joins the lint command (no check of its own)
        for files, lint, security in (
                ({"package.json": '{"scripts": {"lint": "eslint .", "typecheck": "tsc"}}', "pnpm-lock.yaml": ""},
                 "pnpm run lint && pnpm run typecheck", "pnpm audit --audit-level high"),
                ({"package.json": '{"scripts": {"test": "jest"}}', "tsconfig.json": "{}", "yarn.lock": ""},
                 "yarn tsc --noEmit", None)):  # yarn: no security command, its audit differs by version
            other = Project()
            try:
                for name, text in files.items():
                    other.write(name, text)
                found = detect.suggest(other.path)
                self.assertEqual((found["lint"][0], found.get("security", (None,))[0]), (lint, security))
            finally:
                other.remove()

    def test_a_python_project_and_a_makefile_target_that_wins(self):
        self.p.write("pyproject.toml", "[tool.ruff]\n[tool.coverage.run]\n")
        self.p.write("Makefile", "lint:\n\tflake8\n")
        found = detect.suggest(self.p.path)
        self.assertEqual(found["coverage"][0], "python3 -m pytest -q --cov --cov-report=xml")
        self.assertEqual(found["lint"][0], "make lint")

    def test_a_python_with_no_toml_parser_reads_the_table_headers(self):
        # Python 3.9 and 3.10 have no tomllib: [tool.coverage.run] also makes the table tool.coverage
        self.p.write("pyproject.toml", "[tool.ruff]\n[tool.coverage.run]\n")
        real = builtins.__import__

        def no_tomllib(name, *args, **kwargs):
            if name == "tomllib":
                raise ImportError(name)
            return real(name, *args, **kwargs)
        with mock.patch("builtins.__import__", no_tomllib):
            found = detect.suggest(self.p.path)
        self.assertEqual(found["coverage"][0], "python3 -m pytest -q --cov --cov-report=xml")

    def test_how_to_set_names_the_file_and_the_command(self):
        self.p.write("go.mod", "module x\n")
        lines = detect.how_to_set(self.p.path, ["coverage", "lint"])
        self.assertIn("Temper did not run coverage, lint: .claude/temper.config.yaml has no such command", lines[0])
        self.assertIn("    lint: go vet ./...   # go vet is part of Go", lines)
        empty = Project(git=False)
        try:
            self.assertIn("    security: <the security command of your project>",
                          detect.how_to_set(empty.path, ["security"]))
        finally:
            empty.remove()

    def test_init_writes_the_commands_that_it_finds_and_the_config_reads_them(self):
        self.p.write("pom.xml", "<project><build><plugins><plugin><artifactId>jacoco-maven-plugin</artifactId>"
                                "</plugin></plugins></build></project>")
        text = install.template(self.p.path)
        commands = config.parse(text)["check.commands"]
        self.assertEqual(commands["coverage"], "mvn -q verify")
        self.assertEqual(commands["test"], "mvn -q test")
        self.assertNotIn("lint", commands)
        self.assertIn("#  lint: <the lint command of your project>   # not found in the build files", text)


class Structured(unittest.TestCase):
    """Temper reads the build files as data, never as text: a word in a comment, a property or a dependency of
    another kind proposes nothing."""

    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.remove()

    def test_a_word_in_a_pom_that_is_not_a_plugin_proposes_nothing(self):
        self.p.write("pom.xml", "<project><!-- jacoco-maven-plugin later --><properties><x>spotless-maven-plugin"
                                "</x></properties><dependencies><dependency><artifactId>maven-checkstyle-plugin"
                                "</artifactId></dependency></dependencies></project>")
        self.assertEqual(detect.suggest(self.p.path), {})
        self.p.write("pom.xml", "<project><build><pluginManagement><plugins><plugin><artifactId>maven-pmd-plugin"
                                "</artifactId></plugin></plugins></pluginManagement></build></project>")
        self.assertEqual(detect.suggest(self.p.path)["lint"][0], "mvn -q pmd:check")
        self.p.write("pom.xml", "<project><build><plugins>")  # a pom that does not parse
        self.assertEqual(detect.suggest(self.p.path), {})

    def test_gradle_proposes_only_the_tasks_that_gradle_names(self):
        """A Gradle file is code: the baseline asks Gradle for its tasks, and Temper compares their exact names."""
        self.p.write("build.gradle", "// spotless and jacoco are not applied here\n")
        self.p.write("gradlew", "")
        self.assertEqual(detect.suggest(self.p.path, {}), {})
        output = "Verification tasks\n------------------\napi:jacocoTestReport - the report\ncheck - all\n" \
                 "detekt\nspotlessCheckX - not ours\n"
        names = detect.gradle_task_names(output)
        self.assertEqual(names, {"jacocoTestReport", "check", "detekt", "spotlessCheckX"})
        found = detect.suggest(self.p.path, {"gradle_tasks": sorted(names)})
        self.assertEqual((found["coverage"][0], found["lint"][0]), ("./gradlew jacocoTestReport", "./gradlew detekt"))
        self.assertNotIn("security", found)

    def test_python_reads_toml_tables_requirement_names_and_cfg_sections(self):
        self.p.write("pyproject.toml", "# [tool.ruff] in a comment\n[project]\nname = 'x'\n")
        self.p.write("requirements-dev.txt", "pytest-cov>=4\n# bandit later\nflake8-bugbear==1\n")
        found = detect.suggest(self.p.path)
        self.assertEqual(sorted(found), ["coverage"])  # flake8-bugbear is not flake8, a comment is not a package
        self.p.write("setup.cfg", "[flake8]\nmax-line-length = 120\n")
        self.p.write("requirements.txt", "Bandit[toml]\n")
        found = detect.suggest(self.p.path)
        self.assertEqual((found["lint"][0], found["security"][0]), ("python3 -m flake8", "bandit -q -r ."))
        self.assertEqual(detect.requirement_names("ruff==0.1\n-r base.txt\nPy_Yaml>=6 ; python_version>'3'\n"),
                         {"ruff", "py-yaml"})

    def test_the_report_hint_compares_exact_tool_names(self):
        self.assertIsNone(detect.report_hint(self.p.path, "mvn -q verify"))
        self.assertIsNone(detect.report_hint(self.p.path, "./gradlew test"))
        self.assertIsNone(detect.report_hint(self.p.path, "python3 -m pytest -q"))
        self.assertIn("--json --outputFile=<path>", detect.report_hint(self.p.path, "npx jest"))
        self.assertIn("Temper uses only its exit code", detect.report_hint(self.p.path, "./run-mvn-like-tests.sh"))
        self.p.write("package.json", '{"scripts": {"test": "vitest run"}}')
        self.assertIn("--reporter=junit", detect.report_hint(self.p.path, "npm test"))
        self.assertIsNone(detect.report_hint(self.p.path, "npm test -- --reporter=default --reporter=junit "
                                                          "--outputFile.junit=.temper/reports/vitest.xml"))



class Coverage(unittest.TestCase):
    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.remove()

    def test_a_jacoco_report_written_after_the_command_started(self):
        before = detect.coverage_stamps(self.p.path)
        self.p.write("api/target/site/jacoco/jacoco.xml", JACOCO)
        self.assertEqual(detect.report_coverage(self.p.path, before), 75.0)
        self.assertIsNone(detect.report_coverage(self.p.path, detect.coverage_stamps(self.p.path)))

    def test_a_report_of_an_earlier_run_is_left_out_with_no_time_window(self):
        """A real run (2026-12-15): a report one second older than the start counted. Temper compares stamps."""
        self.p.write("coverage/lcov.info", "LF:10\nLH:1\nend_of_record\n")
        before = detect.coverage_stamps(self.p.path)
        self.p.write("coverage.xml", '<coverage lines-valid="10" lines-covered="10"/>')
        self.assertEqual(detect.report_coverage(self.p.path, before), 100.0)

    def test_lcov_and_cobertura_add_up(self):
        before = detect.coverage_stamps(self.p.path)
        self.p.write("coverage/lcov.info", "LF:10\nLH:5\nend_of_record\n")
        self.p.write("coverage.xml", '<coverage lines-valid="10" lines-covered="10"/>')
        self.assertEqual(detect.report_coverage(self.p.path, before), 75.0)

    def test_a_broken_report_is_left_out(self):
        self.p.write("jacoco.xml", "<report")
        self.assertIsNone(detect.report_coverage(self.p.path, {}))


if __name__ == "__main__":
    unittest.main()
