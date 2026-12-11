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

MARKERS = ("FAIL", "ERROR", "not ok", "✗", "✕")
MAX_LINES = 200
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
        return "npm test"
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
    try:
        with open(os.path.join(root, "pom.xml"), encoding="utf-8") as f:
            return "maven-failsafe-plugin" in f.read()
    except (OSError, UnicodeDecodeError):
        return False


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


def failing_lines(text):
    return [line.rstrip() for line in text.splitlines() if any(m in line for m in MARKERS)][:MAX_LINES]


def compare_form(line):
    """A failing line with its digits removed, for a compare."""
    return re.sub(r"\d", "", line).strip()


def same_failure(record, code, output):
    """True when a failing run fails the same way as a failed baseline: each of its failing lines is a failing
    line of the baseline, digits too (a test number is part of the name of the test). Such a run is not a red: the project may not build here."""
    if code in (0, None) or record is None or record.get("status") != "failed":
        return False
    lines = [line.strip() for line in failing_lines(output)]
    known = set(line.strip() for line in record.get("failing_lines") or [])
    return bool(lines) and all(line in known for line in lines)


def judge(root):
    """For ledger.run: a failing run that fails the same way as the baseline is marked."""
    record = load(root)
    return lambda code, output: {"same_as_baseline": True} if same_failure(record, code, output) else {}




def coverage_number(text):
    found = re.findall(r"(\d+(?:\.\d+)?)\s*%", text)
    return float(found[-1]) if found else None


def coverage_of(root, output, since):
    """The coverage of a run of the coverage command: the last percent of its output, else the line coverage
    of the report files that it wrote (JaCoCo, Cobertura, lcov, Istanbul)."""
    from temper_lib import detect
    number = coverage_number(output)
    return number if number is not None else detect.report_coverage(root, since)


def lines_of_failure(code, output):
    """The failing lines of a run that failed. A run that passed has none: its ERROR log lines are not
    failures, and they would hide a new failure with the same text."""
    return failing_lines(output) if code not in (0, None) else []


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
            "exit": None, "seconds": None, "failing_lines": [], "coverage": None, "started": time.time()}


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
    start_test = time.time()
    result, output = ledger.run(root, "baseline", "test", record["command"])
    record.update({"exit": result["exit"], "seconds": result["seconds"],
                   "failing_lines": lines_of_failure(result["exit"], output),
                   "status": "passed" if result["exit"] == 0 else "failed"})
    if same_command(record):  # one run gives the two: the coverage is in the output or the report of the test run
        record["coverage"] = coverage_of(root, output, start_test)
    elif record.get("coverage_command"):
        since = time.time()
        _, cov_output = ledger.run(root, "baseline", "coverage", record["coverage_command"])
        record["coverage"] = coverage_of(root, cov_output, since)
    record["pid"] = None
    _save(root, record)
    for name in sorted(record.get("found") or {}):  # after the result of the tests: they never wait for these
        since = time.time()
        result, output = ledger.run(root, "baseline", name, record["found"][name]["command"], limit=FOUND_LIMIT)
        record = load(root)
        if not record or name not in (record.get("found") or {}):
            return
        record["found"][name]["exit"] = result["exit"]
        if name == "coverage" and result["exit"] == 0 and record.get("coverage") is None:
            record["coverage"] = coverage_of(root, output, since)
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


def run_now(root, command, limit=WAIT_LIMIT, output_box=None):
    """The baseline again, in the foreground, with a command that the person typed."""
    record = load(root) or _blank(None, None, None, "none")
    result, output = ledger.run(root, "baseline", "test", command, limit)
    if output_box is not None:
        output_box.append(output)
    record.update({"pid": None, "command": command, "exit": result["exit"], "seconds": result["seconds"],
                   "failing_lines": lines_of_failure(result["exit"], output),
                   "status": "died" if result["exit"] is None else "passed" if result["exit"] == 0 else "failed"})
    _save(root, record)
    return record


def again(root, command, commit, limit=WAIT_LIMIT):
    """The baseline again, in the foreground, on the commit where the branch starts. It only replaces
    the record."""
    start_test, box = time.time(), []
    record = run_now(root, command, limit, box)
    record["commit"] = commit
    if same_command(record) and record["status"] != "died":
        record["coverage"] = coverage_of(root, box[0], start_test)
    elif record.get("coverage_command") and record["status"] != "died":
        since = time.time()
        _, output = ledger.run(root, "baseline", "coverage", record["coverage_command"], limit)
        record["coverage"] = coverage_of(root, output, since)
    _save(root, record)
    return record


def red_text(record):
    """The first line of the question `baseline`."""
    if record is None or record["status"] == "none":
        return "No test command was found in your project."
    if record["status"] == "died":
        return "The test suite of the project ended with no result (%s)." % record["command"]
    return ("The test suite of the project is red on the code as it is (%s, exit %s, %d failing lines).\n"
            "A test of this run that fails with only these lines is not a red. If the lines show that the "
            "project cannot build here, repair that first." % (record["command"], record["exit"],
                                                               len(record["failing_lines"])))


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
        text = ("your project's tests failed before any change (%s, exit %s, %d failing lines)"
                % (command, record["exit"], len(record["failing_lines"])))
    if record.get("coverage") is not None:
        text += ", coverage %g%%" % record["coverage"]
    good = ["%s (%s)" % (n, f["command"]) for n, f in sorted((record.get("found") or {}).items()) if f.get("exit") == 0]
    text += "; found in the build files and passed, so Check runs them: %s" % ", ".join(good) if good else ""
    for name, command, code in found_failed(record):
        text += ("; %s (%s, found in the build files) %s before any change, so Check does not run it: repair the "
                 "cause, or set check.commands.%s in .claude/temper.config.yaml before Check" % (
                     name, command, "failed (exit %s)" % code if code is not None else "did not end", name))
    return text
