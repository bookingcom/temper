"""The acceptance tests: the manifest, the form that agent-done needs, the digests and Write the test again."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import subprocess
import sys
import unittest

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import acceptance, repo  # noqa: E402

TESTS = [{"path": "tests/acceptance/ac01.sh", "criteria": ["AC-01"], "command": "sh tests/acceptance/ac01.sh"},
         {"path": "tests/acceptance/ac02.sh", "criteria": ["AC-01", "AC-02"], "command": "sh tests/acceptance/ac02.sh"}]
NEEDED = [("AC-01", "unit test"), ("AC-02", "integration test"), ("AC-03", "by hand")]


def git(path, *args):
    subprocess.run(["git", "-C", path, "-c", "user.name=T", "-c", "user.email=t@example.invalid"] + list(args),
                   check=True, capture_output=True)


class Manifest(unittest.TestCase):
    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.remove()

    def manifest(self, data):
        self.p.write(acceptance.MANIFEST, data if isinstance(data, str) else json.dumps(data))

    def test_a_manifest_in_the_form(self):
        self.manifest({"tests": TESTS})
        tests, reasons = acceptance.read_manifest(self.p.path)
        self.assertEqual(reasons, [])
        self.assertEqual(tests, TESTS)

    def test_no_manifest(self):
        self.assertEqual(acceptance.read_manifest(self.p.path),
                         ([], [".temper/acceptance/manifest.json does not exist"]))

    def test_a_manifest_that_is_not_json(self):
        self.manifest("{tests: ")
        tests, reasons = acceptance.read_manifest(self.p.path)
        self.assertEqual(tests, [])
        self.assertIn("is not JSON in the form", reasons[0])

    def test_a_test_with_no_command_or_a_path_outside_the_project(self):
        self.manifest({"tests": [{"path": "a.sh", "criteria": ["AC-01"]},
                                 {"path": "../a.sh", "criteria": ["AC-01"], "command": "x"},
                                 {"path": ".temper/a.sh", "criteria": ["AC-01"], "command": "x"},
                                 TESTS[0]]})
        tests, reasons = acceptance.read_manifest(self.p.path)
        self.assertEqual(tests, [TESTS[0]])
        self.assertEqual(reasons, ["test 1 of the manifest needs a path, a list of criteria and a command",
                                   "../a.sh is not a path inside the project, outside .temper/",
                                   ".temper/a.sh is not a path inside the project, outside .temper/"])


class Form(unittest.TestCase):
    """What `agent-done acceptance` needs."""

    def setUp(self):
        self.p = Project()
        self.p.write("README.md", "a project\n")
        git(self.p.path, "add", "README.md")
        git(self.p.path, "commit", "-q", "-m", "start")
        self.before = repo.dirty(self.p.path)
        for t in TESTS:
            self.p.write(t["path"], "exit 1\n")

    def tearDown(self):
        self.p.remove()

    def recorded(self, tests=TESTS):
        return [dict(t, result="red", digest=acceptance.digest(self.p.file(t["path"]))) for t in tests]

    def problems(self, tests=TESTS, recorded=None):
        return acceptance.problems(self.p.path, tests, self.recorded() if recorded is None else recorded, NEEDED,
                                   self.before)

    def test_the_form_holds(self):
        self.assertEqual(self.problems(), [])

    def test_a_file_that_does_not_exist(self):
        os.remove(self.p.file(TESTS[1]["path"]))
        self.assertIn("tests/acceptance/ac02.sh does not exist", self.problems())

    def test_a_file_with_no_recorded_run(self):
        self.assertIn("tests/acceptance/ac02.sh has no recorded run: run acceptance record",
                      self.problems(recorded=self.recorded(TESTS[:1])))

    def test_a_file_that_changed_after_its_run(self):
        recorded = self.recorded()
        self.p.write(TESTS[0]["path"], "exit 2\n")
        self.assertIn("tests/acceptance/ac01.sh changed after its recorded run: run acceptance record",
                      self.problems(recorded=recorded))

    def test_a_test_that_skips_each_case_is_not_a_red(self):
        """Testcontainers with no Docker skips each test and exits 0 (a real run, 2026-12-10)."""
        xml = '<testsuite><testcase classname="a" name="b"><skipped/></testcase></testsuite>'
        tests = [dict(TESTS[0], command="echo '%s' > r.xml # tests/acceptance/ac01.sh --outputFile=r.xml" % xml)]
        entries, lines = acceptance.record(self.p.path, tests)
        self.assertEqual(entries[0]["result"], acceptance.NO_TEST)
        self.assertIn("  No test ran: each test of the reports of this run was skipped", "\n".join(lines))
        self.assertIn("tests/acceptance/ac01.sh is not a red: each test was skipped, so no test ran. "
                      "Make it run here, then run acceptance record", self.problems(tests, entries))

    def test_a_new_acceptance_file_has_the_name_pattern(self):
        """A task file cannot have the path of an acceptance test by chance: acceptance tests have names of their own."""
        for good in ("tests/acceptance/ac01.sh", "tests/test_cart_acceptance.py", "t/cart_acceptance.sh",
                     "src/test/java/a/CartAcceptanceTest.java", "src/test/java/a/CartAcceptanceIT.java",
                     "web/cart.acceptance.test.ts"):
            self.assertTrue(acceptance.is_acceptance_name(good), good)
        for bad in ("tests/test_cart.py", "src/test/java/a/CartTest.java", "tests/ac01.sh", "tests/acceptances.sh"):
            self.assertFalse(acceptance.is_acceptance_name(bad), bad)
        self.p.write("tests/ac09.sh", "exit 1\n")
        tests = [{"path": "tests/ac09.sh", "criteria": ["AC-01"], "command": "sh tests/ac09.sh"}]
        entries, lines = acceptance.record(self.p.path, tests)
        self.assertEqual(entries, [])
        self.assertIn("tests/ac09.sh: the name is not the name of an acceptance test", lines[0])
        self.assertIn("tests/ac09.sh is not the name of an acceptance test", "\n".join(self.problems(tests, [])))
        old = [dict(tests[0], result="red", digest=acceptance.digest(self.p.file("tests/ac09.sh")))]
        again, _ = acceptance.record(self.p.path, tests, old)  # an entry of a run before 0.2.0 FA keeps its path
        self.assertEqual([e["path"] for e in again], ["tests/ac09.sh"])

    def test_an_unchanged_test_is_not_run_again(self):
        """A real run (2026-12-15): the agent ran the record two times with no change of the test files."""
        tests = [dict(TESTS[0], command="echo run >> runs.txt; exit 1")]
        first, _ = acceptance.record(self.p.path, tests)
        again, lines = acceptance.record(self.p.path, tests, first)
        with open(self.p.file("runs.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "run\n")
        self.assertEqual(again[0]["result"], first[0]["result"])
        self.assertIn("unchanged since its last record, so it did not run again", lines[0])
        self.p.write(TESTS[0]["path"], "exit 3\n")
        acceptance.record(self.p.path, tests, first)
        with open(self.p.file("runs.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "run\nrun\n")

    def test_each_criterion_with_a_test_validation_is_named_by_a_file(self):
        only = [dict(TESTS[0])]
        self.assertIn("AC-02 (integration test) has no acceptance test in the manifest",
                      self.problems(only, self.recorded(only)))

    def test_a_new_file_that_no_test_names_is_refused(self):
        """A real run (2026-12-08): a shared test base that was in no list went into no commit, so part 1 of the
        push did not build."""
        self.p.write("tests/acceptance/Base.sh", "true\n")
        self.assertIn("you made files that are in no test of the manifest: tests/acceptance/Base.sh. Name each "
                      "helper file in the list support of the test that needs it, or remove it: a file that no list "
                      "names goes into no commit, and the commit of the group does not build without it",
                      self.problems())

    def test_a_support_file_in_the_manifest_is_taken(self):
        self.p.write("tests/acceptance/Base.sh", "true\n")
        tests = [dict(TESTS[0], support=["tests/acceptance/Base.sh"]), TESTS[1]]
        recorded = [dict(r, support_digests={"tests/acceptance/Base.sh": acceptance.digest(
            self.p.file("tests/acceptance/Base.sh"))} if r["path"] == TESTS[0]["path"] else {})
            for r in self.recorded(tests)]
        self.assertEqual(self.problems(tests, recorded), [])
        self.p.write("tests/acceptance/Base.sh", "false\n")
        self.assertIn("the support file tests/acceptance/Base.sh changed after the recorded run of "
                      "tests/acceptance/ac01.sh: run acceptance record", self.problems(tests, recorded))

    def test_a_support_file_must_be_new(self):
        tests = [dict(TESTS[0], support=["README.md"]), TESTS[1]]
        self.assertIn("the support file README.md was there before you started: write new files only",
                      self.problems(tests, self.recorded(tests)))

    def test_each_file_is_new(self):
        tests = TESTS + [{"path": "README.md", "criteria": ["AC-01"], "command": "true"}]
        self.assertIn("README.md is a file that was there before you started: write new files only",
                      self.problems(tests, self.recorded(tests)))

    def test_a_command_that_names_neither_the_file_nor_its_folder_is_refused(self):
        """`true` passes with no test, and a typo runs nothing: a command must name its file (tokens only)."""
        for command in ("true", "sh tests/acceptance/ac0l.sh"):
            tests = [dict(TESTS[0], command=command), TESTS[1]]
            self.assertIn("the command of tests/acceptance/ac01.sh (%s) names neither the file nor a folder that "
                          "holds it, so it may not run it: give a command that runs this file" % command,
                          self.problems(tests, self.recorded(tests)))

    def test_the_words_that_name_a_file(self):
        java, py = "src/test/java/a/CartAcceptanceTest.java", "tests/acceptance/test_cart.py"
        for command in ("mvn -q test -Dtest=CartAcceptanceTest", "./gradlew test --tests a.CartAcceptanceTest",
                        "mvn test -Dtest=CartAcceptanceTest#ac01_limit", "cd src && mvn test"):
            self.assertTrue(acceptance.command_names(command, java), command)
        for command in ("pytest tests/acceptance", "pytest ./tests/acceptance/test_cart.py::test_one",
                        "python -m pytest 'tests/acceptance/'", "pytest acceptance/test_cart.py"):
            self.assertTrue(acceptance.command_names(command, py), command)
        for command in ("mvn test", "true", "pytest .", "pytest tests/acceptance/test_kart.py"):
            self.assertFalse(acceptance.command_names(command, java if command == "mvn test" else py), command)

    def test_a_command_that_runs_no_test_is_not_a_red(self):
        """Exit 127 (a wrong path) and pytest exit 5 (no test collected) fail before the code, and prove nothing."""
        for command, code in (("sh tests/acceptance/ac01.sh missing; exit 127", 127),
                              ("exit 5 # pytest tests/acceptance/ac01.sh", 5)):
            tests = [dict(TESTS[0], command=command), TESTS[1]]
            entries, lines = acceptance.record(self.p.path, tests)
            self.assertEqual((entries[0]["result"], entries[0]["ran_nothing"]), (acceptance.NO_TEST, code))
            self.assertIn("It is not a red: its command ran no test (exit %d" % code, "\n".join(lines))
            self.assertIn("tests/acceptance/ac01.sh is not a red: its command ran no test (exit %d: a wrong path, a "
                          "missing command or no test collected). Make it run here, then run acceptance record" % code,
                          self.problems(tests, entries))
        entries, _ = acceptance.record(self.p.path, [dict(TESTS[0], command="sh tests/acceptance/ac01.sh; exit 5")])
        self.assertEqual(entries[0]["result"], acceptance.RED)  # exit 5 of a script that is no pytest is a red

    def test_the_name_rule_offers_no_name_that_mvn_test_skips(self):
        self.assertNotIn("IT.java", acceptance.NAME_RULE)

    def test_no_file_that_exists_changed(self):
        self.p.write("README.md", "changed\n")
        self.assertIn("you changed files that were there before you started: README.md. Put them back as they "
                      "were", self.problems())

    def test_build_output_that_git_does_not_ignore_is_no_file_of_the_agent(self):
        """0.2.0 FK repair: the project test run after acceptance record writes target/ in a Maven project that does
        not ignore it. These files are not files of the agent: the acceptance step could never pass."""
        self.p.write("target/surefire-reports/old.txt", "a\n")
        self.before = dict(self.before, **{"target/surefire-reports/old.txt": acceptance.digest(
            self.p.file("target/surefire-reports/old.txt"))})
        self.p.write("target/surefire-reports/old.txt", "b\n")
        self.p.write("target/surefire-reports/TEST-acceptance.xml", "<testsuite/>\n")
        self.p.write("build/test-results/x.xml", "<testsuite/>\n")
        self.assertEqual(self.problems(), [])


class EachCaseRed(unittest.TestCase):
    """0.2.0 FJ: at acceptance record each new check must go red before the code exists, not only the whole file."""
    setUp, tearDown, recorded, problems = Form.setUp, Form.tearDown, Form.recorded, Form.problems

    def report(self, cases):
        xml = "<testsuite>%s</testsuite>" % "".join(
            '<testcase classname="ac01" name="%s">%s</testcase>' % (n, "<failure/>" if bad else "") for n, bad in cases)
        return "echo '%s' > r.xml; exit 1 # tests/acceptance/ac01.sh --outputFile=r.xml" % xml

    def test_a_reported_check_that_passes_before_the_code_is_refused(self):
        tests = [dict(TESTS[0], command=self.report([("ac01_limit", True), ("ac01_always", False)]))]
        entries, lines = acceptance.record(self.p.path, tests)
        self.assertEqual(entries[0]["result"], acceptance.RED)
        self.assertIn("ac01.ac01_always", "\n".join(lines))
        self.assertTrue(any("ac01.ac01_always passed before the code exists" in r and "cannot go red" in r
                            for r in self.problems(tests, entries)))

    def test_a_listed_case_that_the_reports_do_not_show_failed_is_refused(self):
        tests = [dict(TESTS[0], command=self.report([("ac01_limit", True)]), cases=["ac01_limit", "ac01_text"])]
        self.p.write(TESTS[0]["path"], "exit 1 # ac01_limit ac01_text\n")
        entries, _ = acceptance.record(self.p.path, tests)
        self.assertTrue(any("the case ac01_text is in no failed test" in r for r in self.problems(tests, entries)))
        tests = [dict(tests[0], cases=["ac01_limit"])]
        entries, _ = acceptance.record(self.p.path, tests)
        self.assertFalse(any("cannot go red" in r for r in self.problems(tests, entries)))

    def test_a_case_with_no_report_runs_alone_with_its_task_command(self):
        """A real run (2026-12-20): `check "name_$(basename "$rel")" "$?"` always got 0; the file still failed."""
        harness = 'case "${1:-all}" in\n  ac01_always) exit 0 ;;\n  *) exit 1 ;;\nesac\n'
        self.p.write(TESTS[0]["path"], harness + "# ac01_limit ac01_always\n")
        tests = [dict(TESTS[0], cases=["ac01_limit", "ac01_always"])]
        commands = [("T1", "sh tests/acceptance/ac01.sh ac01_limit"), ("T2", "sh tests/acceptance/ac01.sh ac01_always")]
        entries, lines = acceptance.record(self.p.path, tests, commands=commands)
        self.assertEqual(entries[0]["result"], acceptance.RED)
        out = self.problems(tests, entries)
        self.assertTrue(any("ac01_always passed alone" in r for r in out), out)
        self.assertFalse(any("ac01_limit passed" in r for r in out))
        entries, lines = acceptance.record(self.p.path, tests, commands=commands[:1])
        self.assertFalse(any("cannot go red" in r for r in self.problems(tests, entries)))
        self.assertIn("ac01_always has no report and no task test command that runs it alone", "\n".join(lines))

    def test_a_passed_test_of_another_file_in_the_same_run_is_no_reason(self):
        """A command for a whole folder (or Maven and Gradle) also runs the acceptance tests of earlier groups. They
        pass by now: they do not make the new file weak."""
        xml = ('<testsuite><testcase classname="ac01" name="ac01_limit"><failure/></testcase>'
               '<testcase classname="ac00" name="ac00_old"/></testsuite>')
        tests = [dict(TESTS[0], command="echo '%s' > r.xml; exit 1 # tests/acceptance/ac01.sh --outputFile=r.xml" % xml)]
        entries, _ = acceptance.record(self.p.path, tests)
        self.assertEqual(entries[0]["result"], acceptance.RED)
        self.assertFalse(any("cannot go red" in r for r in self.problems(tests, entries)),
                         self.problems(tests, entries))

    def test_a_whole_file_that_is_already_true_keeps_its_path(self):
        tests = [dict(TESTS[0], command=self.report([("ac01_limit", False)]).replace("exit 1", "exit 0"))]
        entries, _ = acceptance.record(self.p.path, tests)
        self.assertEqual(entries[0]["result"], acceptance.ALREADY)
        self.assertNotIn("weak", entries[0])


class Places(unittest.TestCase):
    """The digest, the criteria that a group needs, the group that completes a file, and Write the test again."""

    def setUp(self):
        self.p = Project()
        self.p.write(TESTS[0]["path"], "exit 1\n")
        self.entry = dict(TESTS[0], result="red", digest=acceptance.digest(self.p.file(TESTS[0]["path"])))

    def tearDown(self):
        self.p.remove()

    def test_a_support_file_keeps_its_digest(self):
        self.p.write("tests/acceptance/Base.sh", "true\n")
        entry = dict(self.entry, support=["tests/acceptance/Base.sh"],
                     support_digests={"tests/acceptance/Base.sh": acceptance.digest(self.p.file("tests/acceptance/Base.sh"))})
        self.assertTrue(acceptance.unchanged(self.p.path, entry))
        self.p.write("tests/acceptance/Base.sh", "false\n")
        self.assertEqual(acceptance.changed_files(self.p.path, entry), ["tests/acceptance/Base.sh"])

    def test_a_manifest_with_support(self):
        self.p.write(acceptance.MANIFEST, json.dumps({"tests": [dict(TESTS[0], support=["t/Base.sh", "../x"])]}))
        tests, reasons = acceptance.read_manifest(self.p.path)
        self.assertEqual(tests, [])
        self.assertEqual(reasons, ["the support file '../x' of test 1 is not a path inside the project, outside "
                                   ".temper/"])

    def test_a_changed_file_is_not_unchanged(self):
        self.p.write(TESTS[0]["path"], "exit 0\n")
        self.assertFalse(acceptance.unchanged(self.p.path, self.entry))
        os.remove(self.p.file(TESTS[0]["path"]))
        self.assertFalse(acceptance.unchanged(self.p.path, self.entry))

    def test_the_group_that_completes_a_file_is_the_later_one(self):
        found = {"groups": [{"id": "G1"}, {"id": "G2"}],
                 "criteria": {"AC-01": {"group": "G2"}, "AC-02": {"group": "G1"}}}
        self.assertEqual(acceptance.due_group({"criteria": ["AC-02"]}, found), "G1")
        self.assertEqual(acceptance.due_group({"criteria": ["AC-01", "AC-02"]}, found), "G2")
        self.assertIsNone(acceptance.due_group({"criteria": ["AC-09"]}, found))
        self.assertEqual(acceptance.due_group({"criteria": ["AC-09"], "group": "G1"}, found), "G1")
        # a changed plan moved AC-02 to G1, which is done: the file still runs at the end of G2, which wrote it
        self.assertEqual(acceptance.due_group({"criteria": ["AC-02"], "group": "G2"}, found), "G2")

    def test_a_group_needs_the_tests_of_its_criteria_that_no_test_proves(self):
        found = {"groups": [{"id": "G1"}, {"id": "G2"}],
                 "criteria": {"AC-01": {"group": "G1"}, "AC-02": {"group": "G2"}, "AC-03": {"group": "G2"}}}
        self.assertEqual(acceptance.needed(found, NEEDED, [], "G1"), ["AC-01"])
        self.assertEqual(acceptance.needed(found, NEEDED, [], "G2"), ["AC-02"])  # AC-03 is by hand
        self.assertEqual(acceptance.needed(found, NEEDED, [{"criteria": ["AC-01", "AC-02"]}], "G2"), [])

    def rewrite(self):
        git(self.p.path, "init", "-q")
        git(self.p.path, "add", "-A")
        git(self.p.path, "commit", "-q", "-m", "x")
        return repo.dirty(self.p.path)

    def test_write_the_test_again_in_place(self):
        tree = self.rewrite()
        self.assertEqual(acceptance.rewrite_done(self.p.path, tree, [self.entry]),
                         (["tests/acceptance/ac01.sh did not change"], {}))
        self.p.write(TESTS[0]["path"], "exit 0\n")
        self.p.write("src/code.py", "x\n")
        self.p.write("target/surefire-reports/x.xml", "<testsuite/>\n")  # build output is no file of the agent
        self.assertEqual(acceptance.rewrite_done(self.p.path, tree, [self.entry]),
                         (["only the acceptance tests may change; these changed too: src/code.py"], {}))
        os.remove(self.p.file("src/code.py"))
        self.assertEqual(acceptance.rewrite_done(self.p.path, tree, [self.entry]), ([], {}))
        self.assertTrue(acceptance.unchanged(self.p.path, self.entry))
        os.remove(self.p.file(TESTS[0]["path"]))  # no new path in the manifest: the test keeps its path
        self.assertIn("tests/acceptance/ac01.sh is deleted: write it again at its path, or at a new path that you "
                      "declare in", acceptance.rewrite_done(self.p.path, tree, [self.entry])[0][0])

    def test_write_the_test_again_at_a_new_path(self):
        """The test command of the project does not run the file: the manifest declares the new path and command,
        with the same criteria. The entry keeps its criteria and takes the path, the command and the digests."""
        tree = self.rewrite()
        new = "tests/acceptance/test_ac01_acceptance.py"
        declared = {"path": new, "criteria": ["AC-01"], "command": "pytest " + new}
        self.p.write(acceptance.MANIFEST, json.dumps({"tests": [declared]}))
        self.p.write(new, "def test_one(): pass\n")
        self.assertEqual(acceptance.rewrite_done(self.p.path, tree, [dict(self.entry)])[0],
                         ["tests/acceptance/ac01.sh is still there: delete it, its test is %s now" % new])
        os.remove(self.p.file(TESTS[0]["path"]))
        entry = dict(self.entry)
        self.assertEqual(acceptance.rewrite_done(self.p.path, tree, [entry]), ([], {TESTS[0]["path"]: new}))
        self.assertEqual((entry["path"], entry["command"], entry["criteria"]), (new, "pytest " + new, ["AC-01"]))
        self.assertTrue(acceptance.unchanged(self.p.path, entry))
        for bad, why in (({"command": "pytest"}, "names neither the file"),
                         ({"path": "tests/test_ac01.py", "command": "pytest tests/test_ac01.py"},
                          "is not the name of an acceptance test")):
            self.p.write(acceptance.MANIFEST, json.dumps({"tests": [dict(declared, **bad)]}))
            self.p.write(bad.get("path", new), "def test_one(): pass\n")
            reasons, _ = acceptance.rewrite_done(self.p.path, tree, [dict(self.entry)])
            self.assertIn(why, reasons[0])

    def test_write_the_test_again_with_a_new_command(self):
        tree = self.rewrite()
        self.p.write(acceptance.MANIFEST, json.dumps({"tests": [dict(TESTS[0], command="bash " + TESTS[0]["path"])]}))
        entry = dict(self.entry)
        self.assertEqual(acceptance.rewrite_done(self.p.path, tree, [entry]), ([], {}))
        self.assertEqual(entry["command"], "bash tests/acceptance/ac01.sh")


class FullNames(unittest.TestCase):
    """0.2.0 FI repair: a task test command that names an acceptance class by its package, with a star or quotes, or a
    path with backslashes, names the file and its case."""

    def test_full_names(self):
        java = "src/test/java/com/x/FooAcceptanceIT.java"
        for command in ("gradle test --tests com.x.FooAcceptanceIT.caseA",
                        'gradle test --tests "*FooAcceptanceIT.caseA"',
                        "mvn test -Dtest=com.x.FooAcceptanceIT#caseA"):
            self.assertEqual(acceptance.named_cases(command, java), (True, ["caseA"]), command)
        self.assertEqual(acceptance.named_cases("pytest .\\tests\\acceptance\\test_api.py::t",
                                                "tests/acceptance/test_api.py"), (True, ["t"]))

    def test_an_escaped_quote_and_a_package_word(self):
        self.assertTrue(acceptance.named_cases('pytest "tests/a/test_x.py::t\\"q"', "tests/a/test_x.py")[0])
        self.assertEqual(acceptance.named_cases('gradle test --tests "com.FooIT.sub.BarIT"',
                                                "src/test/java/com/x/FooIT.java"), (False, []))

    def test_short_names_still_work(self):
        self.assertEqual(acceptance.named_cases("gradle test --tests FooAcceptanceIT.caseA",
                                                "src/test/java/com/x/FooAcceptanceIT.java"), (True, ["caseA"]))
        self.assertEqual(acceptance.named_cases("gradle test --tests com.x.OtherIT.caseA",
                                                "src/test/java/com/x/FooAcceptanceIT.java"), (False, []))


class Cases(unittest.TestCase):
    """0.2.0 FI: each case that a task test command names is in the list cases of the file, and in the file."""

    def setUp(self):
        self.p = Project()
        self.p.write("tests/acceptance/harness.sh", "case \"$1\" in\n  check) true ;;\nesac\n")
        self.test = {"path": "tests/acceptance/harness.sh", "criteria": ["AC-01"],
                     "command": "sh tests/acceptance/harness.sh"}

    def tearDown(self):
        self.p.remove()

    def test_the_manifest_reads_cases_and_an_old_one_stays_valid(self):
        self.p.write(acceptance.MANIFEST, json.dumps({"tests": [dict(self.test, cases=["check"]), TESTS[0]]}))
        tests, reasons = acceptance.read_manifest(self.p.path)
        self.assertEqual(reasons, [])
        self.assertEqual(tests, [dict(self.test, cases=["check"]), TESTS[0]])
        self.p.write(acceptance.MANIFEST, json.dumps({"tests": [dict(self.test, cases="check")]}))
        self.assertIn("cases of test 1", acceptance.read_manifest(self.p.path)[1][0])

    def test_named_cases_of_the_forms(self):
        path = "tests/acceptance/harness.sh"
        self.assertEqual(acceptance.named_cases("sh tests/acceptance/harness.sh record -v", path), (True, ["record"]))
        self.assertEqual(acceptance.named_cases("pytest tests/x/test_a.py::test_one", "tests/x/test_a.py"),
                         (True, ["test_one"]))
        self.assertEqual(acceptance.named_cases("./mvnw test -Dtest=LimitIT#ac01_limit -q", "src/LimitIT.java"),
                         (True, ["ac01_limit"]))
        self.assertEqual(acceptance.named_cases("gradle test --tests LimitTest.ac01", "src/LimitTest.kt"),
                         (True, ["ac01"]))
        self.assertEqual(acceptance.named_cases("grep -q 10 cart/limit.txt", path), (False, []))

    def test_a_build_goal_after_the_file_is_no_case(self):
        """0.2.0 FI repair: the goal test after -Dtest=FooIT or --tests FooIT is no case name, so a valid run is not
        blocked. Only a word attached to the file counts, or the next word after a script harness."""
        java, kt = "src/FooIT.java", "src/FooIT.kt"
        self.assertEqual(acceptance.named_cases("./mvnw -Dtest=FooIT test", java), (True, []))
        self.assertEqual(acceptance.named_cases("mvn -q -Dtest=FooIT test", java), (True, []))
        self.assertEqual(acceptance.named_cases("gradle test --tests FooIT", kt), (True, []))
        self.assertEqual(acceptance.named_cases("./gradlew --tests FooIT test --info", kt), (True, []))
        self.assertEqual(acceptance.named_cases("mvn -Dtest=FooIT#one+two verify", java), (True, ["one", "two"]))
        self.assertEqual(acceptance.named_cases("pytest tests/x/test_a.py -k one", "tests/x/test_a.py"),
                         (True, ["one"]))
        self.assertEqual(acceptance.named_cases("pytest -q tests/x/test_a.py", "tests/x/test_a.py"), (True, []))
        test = {"path": java, "criteria": ["AC-01"], "command": "./mvnw -Dtest=FooIT test"}
        self.p.write(java, "class FooIT {}\n")
        self.assertEqual(acceptance.case_problems(self.p.path, [test], [("T1", "./mvnw -Dtest=FooIT test"),
                                                                        ("T2", "gradle test --tests FooIT")]), [])

    def test_a_case_that_no_file_has(self):
        """A real run (2026-12-20): the task test command named the case record, and the harness had none."""
        commands = [("T12", "sh tests/acceptance/harness.sh record")]
        out = acceptance.case_problems(self.p.path, [self.test], commands)
        self.assertEqual(len(out), 1)
        self.assertIn("T12", out[0])
        self.assertIn("record", out[0])
        out = acceptance.case_problems(self.p.path, [dict(self.test, cases=["check"])], commands)
        self.assertEqual(len(out), 1)
        self.assertEqual(acceptance.case_problems(self.p.path, [dict(self.test, cases=["check"])],
                                                  [("T12", "sh tests/acceptance/harness.sh check")]), [])

    def test_a_listed_case_must_be_in_the_file(self):
        out = acceptance.case_problems(self.p.path, [dict(self.test, cases=["check", "record"])], [])
        self.assertEqual(len(out), 1)
        self.assertIn("the case record", out[0])

    def test_a_whole_file_command_needs_no_cases(self):
        self.assertEqual(acceptance.case_problems(self.p.path, [self.test],
                                                  [("T1", "sh tests/acceptance/harness.sh")]), [])


if __name__ == "__main__":
    unittest.main()
