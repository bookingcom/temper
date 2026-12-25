"""The baseline: the project's own test suite, one time, on the code as it is.

`start` writes .temper/baseline.json and starts a separate process (`temper.py _baseline`), then returns at
once. That process runs the test command, then the coverage command when one is set, and writes the result.
Then it runs each command that the build files show and the config does not set (found): Check runs a found
command only when it passed here, so an old fault is never a fault of the run.
"""
import json
import os
import re
import signal
import subprocess
import sys
import time

from temper_lib import ledger, store

START_GRACE = 30
WAIT_LIMIT = 9 * 60
FOUND_LIMIT = 5 * 60


def path(root):
    return os.path.join(store.temper_dir(root), "baseline.json")


def _make_target(root):
    try:
        with open(os.path.join(root, "Makefile"), encoding="utf-8") as f:
            return any(re.match(r"^test\s*:", line) for line in f)
    except (OSError, UnicodeDecodeError):
        return False


def _npm_test(root):
    try:
        with open(os.path.join(root, "package.json"), encoding="utf-8") as f:
            data = json.load(f)
        return isinstance(data, dict) and isinstance(data.get("scripts"), dict) and "test" in data["scripts"]
    except (OSError, ValueError):
        return False


def find_command(root):
    """The test command from the root of the project, or None. The CLI does not search below the root."""
    has = lambda name: os.path.exists(os.path.join(root, name))  # noqa: E731
    if _npm_test(root):
        from temper_lib import detect  # detect reads the baseline: no import at the top
        return detect.node_test_command(root)
    if has("pom.xml"):
        return "mvn -q verify" if _failsafe(root) else "mvn -q test"
    if has("build.gradle") or has("build.gradle.kts"):
        return "./gradlew test" if has("gradlew") else "gradle test"
    if has("pyproject.toml") or has("pytest.ini"):
        return "python3 -m pytest -q"
    if _make_target(root):
        return "make test"
    return None


def _failsafe(root):
    """The poms of the project have the plugin maven-failsafe-plugin (read with an XML parser)."""
    from temper_lib import detect
    return "maven-failsafe-plugin" in detect.maven_plugins(root)


def not_run(root, command):
    """Each kind of test that the test command does not run, for the summary of Check."""
    if (command or "").split() != ["mvn", "-q", "test"]:
        return []
    for folder, _, names in os.walk(root):
        if ".git" in folder.split(os.sep) or ".temper" in folder.split(os.sep):
            continue
        if any(n.endswith("IT.java") for n in names):
            return ["the integration tests of the project (files named *IT.java): %s does not run them" % command]
    return []


def compare_form(line):
    """A line of a reason with its digits removed, for a compare."""
    return re.sub(r"\d", "", line).strip()


def judge(root):
    """For ledger.run, at a red run. A failed run whose failed tests each failed in the baseline is "same": the
    project may not build here. A failed run with no report, where the baseline wrote reports, is "no report". When
    the baseline wrote no report, the tools of the project write none, and the exit code decides."""
    record = load(root) or {}

    def fields(code, tests):
        failed = set(n for n, r, _ in tests if r in ("failed", "error"))
        if code in (0, None):
            return {}
        if failed and record.get("status") == "failed" and failed <= set(record.get("failed_tests") or []):
            return {"same_as_baseline": True}
        return {"no_report": True} if not tests and record.get("reports") else {}
    return fields


def coverage_of(root, output, before):
    """The coverage of a run of the coverage command: the line coverage of the report files that it wrote or
    changed (JaCoCo, Cobertura, lcov, Istanbul). before: the stamps of coverage_before. Temper reads no percent of
    the console: with no report, the coverage is not measured. output stays for the callers."""
    from temper_lib import detect
    return detect.report_coverage(root, before)


def coverage_before(root):
    """The stamps of the coverage report files before a command, for coverage_of."""
    from temper_lib import detect
    return detect.coverage_stamps(root)


def _of(result, output):
    """The fields of a baseline run: whether it wrote a test report, the tests that failed in its reports, and the
    path of its full output. Temper reads no console text."""
    return {"exit": result["exit"], "seconds": result["seconds"], "reports": result["tests"] > 0,
            "failed_tests": [n for n, _ in result.get("failed", [])], "log": result.get("log"),
            "ran": result.get("ran") or [], "skipped": result.get("skipped") or []}


def save(root, record):
    _save(root, record)


def _save(root, record):
    store.write_file(path(root), json.dumps(record, indent=2, ensure_ascii=False) + "\n")


def load(root):
    """The record, with a process that is gone with no result read as `died`. None when there is none."""
    if not os.path.exists(path(root)):
        return None
    try:
        with open(path(root), encoding="utf-8") as f:
            record = json.load(f)
    except (OSError, ValueError):
        raise store.Stop("The file .temper/baseline.json is broken. Temper cannot read the baseline.")
    if record.get("status") == "running":
        pid = record.get("pid")
        late = time.time() - record.get("started", 0) > START_GRACE
        if (pid and not _alive(pid)) or (not pid and late):
            record["status"] = "died"
    return record


def _alive(pid):
    try:
        done, _ = os.waitpid(pid, os.WNOHANG)
        if done == pid:
            return False
    except ChildProcessError:
        pass
    except OSError:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def stop(root):
    """Stop a baseline that still runs (at abandon), so it writes nothing after the run."""
    record = load(root)
    if record and record["status"] == "running" and record.get("pid"):
        try:
            os.killpg(record["pid"], signal.SIGTERM)
        except OSError:
            pass


def counts_as_none(record):
    return record is None or record["status"] in ("none", "died")


def _blank(command, coverage, commit, status):
    return {"pid": None, "status": status, "commit": commit, "command": command, "coverage_command": coverage,
            "exit": None, "seconds": None, "failed_tests": [], "coverage": None, "started": time.time()}


def start(root, command, coverage, commit, found=None):
    """Write the record and start the separate process. With no test command the status is `none`.
    found: {name: command} that the build files show and that the config does not set."""
    if not command:
        _save(root, _blank(None, coverage, commit, "none"))
        return
    _save(root, dict(_blank(command, coverage, commit, "running"),
                     found=dict((n, {"command": c}) for n, c in (found or {}).items())))
    cli = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "temper.py")
    child = subprocess.Popen([sys.executable, "-I", cli, "_baseline"], cwd=root, start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    child.returncode = 0  # it is detached on purpose: the CLI does not wait for it


def run_here(root):
    """The work of the separate process: run the test command, then the coverage command, and record them."""
    with open(path(root), encoding="utf-8") as f:
        record = json.load(f)
    record["pid"] = os.getpid()
    _save(root, record)
    start_test = coverage_before(root)
    result, output = ledger.run(root, "baseline", "test", record["command"])
    record.update(_of(result, output), status="passed" if result["exit"] == 0 else "failed")
    if same_command(record):  # one run gives the two: the coverage is in the output or the report of the test run
        record["coverage"] = coverage_of(root, output, start_test)
    elif record.get("coverage_command"):
        since = coverage_before(root)
        _, cov_output = ledger.run(root, "baseline", "coverage", record["coverage_command"])
        record["coverage"] = coverage_of(root, cov_output, since)
    record["pid"] = None
    _save(root, record)
    _gradle_tasks(root, record)
    for name in sorted(record.get("found") or {}):  # after the result of the tests: they never wait for these
        since = coverage_before(root)
        result, output = ledger.run(root, "baseline", name, record["found"][name]["command"], limit=FOUND_LIMIT)
        record = load(root)
        if not record or name not in (record.get("found") or {}):
            return
        record["found"][name]["exit"] = result["exit"]
        if name == "coverage" and result["exit"] == 0 and record.get("coverage") is None:
            record["coverage"] = coverage_of(root, output, since)
        _save(root, record)


def _gradle_tasks(root, record):
    """A Gradle file is code: Gradle tells its tasks. Ask it one time, keep the names, and add each command of a task
    that Temper knows and that the config does not set, so it runs on the code before any change too."""
    from temper_lib import config, detect
    tool = detect.gradle_tool(root)
    if tool is None:
        return
    result, output = ledger.run(root, "baseline", "gradle-tasks", "%s tasks --all -q" % tool, limit=FOUND_LIMIT)
    record["gradle_tasks"] = sorted(detect.gradle_task_names(output)) if result["exit"] == 0 else []
    taken = set(config.load(root)["check.commands"]) | set(record.get("found") or {})
    for name, (command, _) in sorted(detect.suggest(root, record).items()):
        if name not in taken and command.split()[0] == tool:
            record.setdefault("found", {})[name] = {"command": command}
    _save(root, record)


def found(root):
    """{name: command}: each found command that passed on the code before any change. Check runs these."""
    return dict((n, f["command"]) for n, f in ((load(root) or {}).get("found") or {}).items() if f.get("exit") == 0)


def found_failed(record):
    """[(name, command, exit)]: each found command that failed or did not end on the code before any change."""
    return [(n, f["command"], f["exit"]) for n, f in sorted(((record or {}).get("found") or {}).items())
            if "exit" in f and f["exit"] != 0]


def wait(root, limit=WAIT_LIMIT, poll=0.2):
    """Wait for a baseline that runs, at most limit seconds. After that, stop it and record `died`.
    Returns (the record, True when it had to wait)."""
    end, waited = time.time() + limit, False
    while True:
        record = load(root)
        if record is None or record["status"] != "running":
            return record, waited
        waited = True
        if time.time() >= end:
            stop(root)
            record.update({"status": "died", "pid": None})
            _save(root, record)
            return record, waited
        time.sleep(poll)


def same_command(record):
    """True when the coverage command is the test command: Temper runs it one time, not two."""
    return bool(record.get("coverage_command")) and record.get("coverage_command") == record.get("command")


def run_now(root, command, limit=WAIT_LIMIT, output_box=None, show="Baseline · the tests of your project"):
    """The baseline again, in the foreground, with a command that the person typed. The screen shows it while it
    runs (a real run, 2026-12-15: 204 s with the line of the last question on the screen)."""
    record = load(root) or _blank(None, None, None, "none")
    result, output = ledger.run(root, "baseline", "test", command, limit, show=show)
    if output_box is not None:
        output_box.append(output)
    record.update(_of(result, output), pid=None, command=command,
                  status="died" if result["exit"] is None else "passed" if result["exit"] == 0 else "failed")
    _save(root, record)
    return record


def again(root, command, commit, limit=WAIT_LIMIT):
    """The baseline again, in the foreground, on the commit where the branch starts. It only replaces the record."""
    start_test, box = coverage_before(root), []
    record = run_now(root, command, limit, box, show="Baseline · runs again on the start of the branch")
    record["commit"] = commit
    if same_command(record) and record["status"] != "died":
        record["coverage"] = coverage_of(root, box[0], start_test)
    elif record.get("coverage_command") and record["status"] != "died":
        since = coverage_before(root)
        _, output = ledger.run(root, "baseline", "coverage", record["coverage_command"], limit)
        record["coverage"] = coverage_of(root, output, since)
    _save(root, record)
    return record


NOT_FOUND = ("The command was not found (exit 127): install the dependencies of the project (for example npm ci), "
             "then choose Run it again.")


def not_found(record):
    """True when the shell did not find the command of the baseline (exit 127): a project with no dependencies yet
    (a real run, 2026-12-24)."""
    return bool(record) and record.get("status") == "failed" and record.get("exit") == 127


def red_text(record):
    """The first line of the question `baseline`."""
    if record is None or record["status"] == "none":
        return "No test command was found in your project."
    if record["status"] == "died":
        return "The test suite of the project ended with no result (%s)." % record["command"]
    return ("The test suite of the project is red on the code as it is (%s, exit %s, %s).\n"
            "A test run of this run whose failed tests each fail here too is not a red. If its full output%s shows "
            "that the project cannot build here, repair that first." % (
                record["command"], record["exit"], failed_words(record),
                " (%s)" % record["log"] if record.get("log") else ""))


def untracked_failed(root, record):
    """(files, count): the files that git does not track and that hold failed tests of the baseline, and the count
    of those tests. A report name (com.x.FeeTest.test_a, tests.test_fee.test_a) matches a file whose path, with no
    extension, ends with its dotted part as folders. Temper reads names and git, no text of a file (a real run,
    2026-12-16: the test files of an abandoned run made the baseline red)."""
    from temper_lib import repo
    names = record.get("failed_tests") or [] if record else []
    return files_of(names, [p for p, d in repo.dirty(root).items() if d is not None and not repo.tracked(root, p)])


def files_of(names, paths):
    """(files, count): the paths that hold the tests of these report names, and the count of the names that a path
    holds. A report name (com.x.FeeTest.test_a, tests.test_fee.test_a) matches a path whose form with no extension
    ends with its dotted part as folders."""
    stems = dict((os.path.splitext(p)[0], p) for p in paths)
    files, count = set(), 0
    for name in names:
        parts = name.replace("/", ".").split(".")
        for k in range(len(parts), 1, -1):
            cand = "/".join(parts[:k])
            hit = [p for s, p in stems.items() if s == cand or s.endswith("/" + cand)]
            if hit:
                files.update(hit)
                count += 1
                break
    return sorted(files), count


def untracked_lines(root, record):
    """The lines of the question baseline when failed tests are in files that git does not track."""
    files, count = untracked_failed(root, record)
    if not files:
        return []
    every = count == len(record.get("failed_tests") or [])
    return ["%s of the failed tests %s in %s that git does not track: %s. %s can be left from an earlier run."
            % ("Each" if every else "%d" % count, "is" if every else "are", "a file" if len(files) == 1 else "files",
               ", ".join(files), "It" if len(files) == 1 else "They"),
            "What to do: when %s not part of your project, remove %s, then type the test command (%s): the "
            "baseline runs again without %s." % ("it is" if len(files) == 1 else "they are",
                                                 "it" if len(files) == 1 else "them", record["command"],
                                                 "it" if len(files) == 1 else "them")]


def failed_words(record):
    """The failed tests of a red baseline, from its reports: Temper counts no console line."""
    n = len(record.get("failed_tests") or [])
    return "%d failed test%s in its reports" % (n, "" if n == 1 else "s") if record.get("reports") \
        else "no test report"


def line(record):
    """One line for a summary, that says what the baseline is."""
    if record is None or record["status"] == "none":
        return "no test command was found in your project"
    command = record["command"]
    if record["status"] == "died":
        return "your project's tests ended with no result (%s)" % command
    if record["status"] == "running":
        return "your project's tests run now, on the code before any change (%s)" % command
    seconds = int(round(record["seconds"] or 0))
    if record["status"] == "passed":
        text = "your project's tests passed before any change (%s, %d s)" % (command, seconds)
    else:
        text = ("your project's tests failed before any change (%s, exit %s, %s)"
                % (command, record["exit"], failed_words(record)))
    if record.get("coverage") is not None:
        text += ", coverage %g%%" % record["coverage"]
    good = ["%s (%s)" % (n, f["command"]) for n, f in sorted((record.get("found") or {}).items()) if f.get("exit") == 0]
    text += "; found in the build files and passed, so Check runs them: %s" % ", ".join(good) if good else ""
    for name, command, code in found_failed(record):
        text += ("; %s (%s, found in the build files) %s before any change, so Check does not run it: repair the "
                 "cause, or set check.commands.%s in .claude/temper.config.yaml before Check" % (
                     name, command, "failed (exit %s)" % code if code is not None else "did not end", name))
    return text
