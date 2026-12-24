"""Run the tests of Temper: python3 tests/run.py [--serial] [--quick | --all] [--only python|maven|gradle|typescript]

The tests use the standard library only, and run on Python 3.9 or later. Each test runs in a process of its own,
several at the same time: most of them wait on git, on the samples and on their baselines.
With --serial, all the tests run in this process, one after the other.
The end-to-end classes of the Maven, Gradle and TypeScript samples repeat the scenarios of the Python sample (the
Maven and Gradle ones start JVMs). With no flag, they run only where the build tool matters (JAVA_TESTS: the reports of a task run,
Check, the test command after a repair, the baseline, the bug run). With --all, each copy runs (a release).
With --quick, none runs; test_samples still builds both samples. A pull request runs --quick. TEMPER_TEST_WORKERS
sets the number of tests at the same time. After a merge, main runs the default suite.
With --only, the run keeps the tests of one build tool: maven (the Maven copies and the Maven sample), gradle (the
same for Gradle), typescript (the same for TypeScript) or python (each other test). The four sets together are the
set of the mode: the release runs them as four jobs at the same time.
"""
import os
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
# Many Maven JVMs start at the same time: each one compiles with several threads at its start, so they fight for
# the CPU. These options halve the time of 18 runs at the same time (measured 12 s -> 6 s). Your MAVEN_OPTS wins.
# The user file of the developer (~/.config/temper/config.yaml) must not change a test: no file here. A test of
# the user file removes the variable and sets HOME to a temporary folder.
os.environ["TEMPER_USER_FILE"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "no-user-file", "config.yaml")
os.environ.setdefault("MAVEN_OPTS", "-XX:TieredStopAtLevel=1 -XX:+UseSerialGC -XX:CICompilerCount=1")

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDERS = ("unit", "plugin", "e2e")


def suites():
    loader = unittest.TestLoader()
    for name in FOLDERS:
        folder = os.path.join(HERE, name)
        if os.path.isdir(folder):
            yield folder, loader.discover(folder, pattern="test_*.py", top_level_dir=folder)


# The Maven and Gradle copies that the default run keeps: a whole module, or module.method.
JAVA_TESTS = {"test_build_run", "test_check_run", "test_review_run.test_the_first_repair_starts_with_no_question",
              "test_review_run.test_repair_names_finding", "test_review_run.test_build_check_after_repair",
              "test_finish.test_change_that_fails_a_build_check", "test_plan_run.test_waits_for_the_baseline",
              "test_start_run.test_approve_the_intent", "test_fix_run.test_bug_run"}


def skips(case, mode):
    """True for a Maven or Gradle copy of an end-to-end test that this mode (quick, default, all) does not run."""
    module = type(case).__module__
    if mode == "all" or not type(case).__name__.endswith(tuple(t.capitalize() for t in COPIES)) or \
            module == "test_samples":
        return False
    return mode == "quick" or not ({module, "%s.%s" % (module, case._testMethodName)} & JAVA_TESTS)


KINDS = ("python", "maven", "gradle", "typescript")
COPIES = ("maven", "gradle", "typescript")  # the build tools of the copies of the end-to-end tests


def kind(case):
    """The build tool of a test: maven, gradle or python (each test that is not a Maven or Gradle copy)."""
    name = type(case).__name__
    for tool in COPIES:
        if name.endswith(tool.capitalize()):
            return tool
        if type(case).__module__ == "test_samples" and getattr(case, "_testMethodName", "") == "test_" + tool:
            return tool
    return "python"


def leaves_out(case, mode, only=None):
    """True for a test that this run does not run: the mode skips it, or --only names another build tool."""
    return skips(case, mode) or (only is not None and kind(case) != only)


def cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            for case in cases(item):
                yield case
        else:
            yield item


def serial(mode="default", only=None):
    suite = unittest.TestSuite(c for _, s in suites() for c in cases(s) if not leaves_out(c, mode, only))
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    return 0 if result.wasSuccessful() else 1


def progress_line(done, total, failed, seconds):
    return "%d/%d tests done, %d failed, %dm %02ds" % (done, total, failed, seconds // 60, seconds % 60)


def shows_progress(done, total):
    """A progress line every 50 tests and at the end, so that a long run does not look stuck."""
    return done % 50 == 0 or done == total


def run_one(job):
    folder, name = job
    begin = time.time()
    out = subprocess.run([sys.executable, "-m", "unittest", "-q", name], cwd=folder, capture_output=True,
                         text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return name, out.returncode, out.stderr + out.stdout, time.time() - begin


def parallel(mode="default", only=None):
    jobs, count = [], 0
    for folder, suite in suites():
        for case in cases(suite):
            if isinstance(case, unittest.loader._FailedTest):  # a module that does not import
                if only not in (None, "python"):
                    continue
                jobs.append((folder, case.id().split(".", 1)[1]))
                continue
            if leaves_out(case, mode, only):
                continue
            count += 1
            name = "%s.%s.%s" % (type(case).__module__, type(case).__name__, case._testMethodName)
            if (folder, name) not in jobs:
                jobs.append((folder, name))
    jobs.sort(key=lambda job: os.path.basename(job[0]) != "e2e")  # the slow tests first: no long tail at the end
    begin, failed, times = time.time(), [], []
    workers = int(os.environ.get("TEMPER_TEST_WORKERS") or max(2, os.cpu_count() or 2))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for done, (name, code, output, seconds) in enumerate(pool.map(run_one, jobs), 1):
            times.append((seconds, name))
            if code != 0:
                failed.append(name)
                print(output)
            if shows_progress(done, len(jobs)):
                print(progress_line(done, len(jobs), len(failed), int(time.time() - begin)), flush=True)
    print("Ran %d tests in %d processes in %.0f s" % (count, len(jobs), time.time() - begin))
    print("The slowest: %s" % ", ".join("%s %.0f s" % (n, t) for t, n in sorted(times, reverse=True)[:3]))
    print("FAILED: %s" % ", ".join(failed) if failed else "OK")
    return 1 if failed else 0


def only_option(args):
    """The value of --only, or None. A value that is not a build tool stops with the four values."""
    if "--only" not in args:
        return None
    index = args.index("--only")
    value = args[index + 1] if index + 1 < len(args) else ""
    if value not in KINDS:
        sys.exit("--only takes one of: %s" % ", ".join(KINDS))
    return value


if __name__ == "__main__":
    args = sys.argv[1:]
    mode = "quick" if "--quick" in args else "all" if "--all" in args else "default"
    only = only_option(args)
    sys.exit(serial(mode, only) if "--serial" in args else parallel(mode, only))
