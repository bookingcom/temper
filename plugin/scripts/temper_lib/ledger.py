"""ledger.jsonl: one line for each test run that counts. Only the CLI writes it, by running the command."""
import hashlib
import json
import os
import re
import signal
import subprocess
import time
from xml.etree import ElementTree

from temper_lib import config, store


SUITE_KINDS = ("baseline", "check", "repair-test", "pipeline-test")  # the runs of the test command of the run, whole
PASS_KINDS = ("group-check", "task-green", "task-guard")  # runs that must pass: they must run a test


def path(root):
    return os.path.join(store.temper_dir(root), "ledger.jsonl")


def run(root, kind, ident, command, limit=None, judge=None, cwd=None, passing=False, show=None):
    """Run a project command in the root, with the environment of the person and the variables of check.env, and
    record it with the tests of the reports that this run wrote or changed. After limit seconds the command and its
    children stop, and the exit is None. judge(exit, tests) gives more fields for the record. A run of PASS_KINDS,
    or with passing, must pass: pass_fields gives the one rule. The log of a failed run has the line number of its
    record, so a second run of the same kind and id keeps the log of the first. show: where the run is (for example
    "Build · G3 · group check"); the screen shows it with the command before the command starts."""
    if show:
        store.show_running(root, show, command)
    begin, name = time.time(), re.sub(r"[^\w.-]", "_", "%s-%s" % (kind, ident))
    env = dict(os.environ)
    env.update((k, os.path.expandvars(v)) for k, v in config.load(root)["check.env"].items())
    junit = os.path.join(store.temper_dir(root), "reports", name + ".xml")  # pytest writes its report here
    env["PYTEST_ADDOPTS"] = (env.get("PYTEST_ADDOPTS", "") + " --junitxml=" + junit).strip()
    os.makedirs(os.path.dirname(junit), exist_ok=True)
    if os.path.exists(junit):  # only this run writes the report of this run
        os.remove(junit)
    before = store.stamps(_report_files(root, command, cwd or root, junit))  # a report of an earlier run stays out
    for report in _flag_paths(command, cwd or root):  # node --test does not make the folder of its report
        os.makedirs(os.path.dirname(report), exist_ok=True)
    child = subprocess.Popen(command, shell=True, cwd=cwd or root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, start_new_session=limit is not None, env=env)
    try:
        output, code = child.communicate(timeout=limit)[0], child.returncode
    except subprocess.TimeoutExpired:
        os.killpg(child.pid, signal.SIGKILL)
        output, code = child.communicate()[0], None
    named = {"files": set()}  # the test files that the reports name, and "jest" when a report has no failure kind
    text, tests = output.decode("utf-8", "replace"), results(root, before, command, cwd or root, junit, named)
    record = {"at": store.now(), "run": _run_slug(root), "kind": kind, "id": ident, "command": command,
              "exit": code, "seconds": round(time.time() - begin, 1), "tests": len(tests)}
    failed = [[n, "\n".join(m.splitlines()[:3])] for n, r, m in tests if r in ("failed", "error")]
    record.update({"failed": failed} if failed else {})
    errors = [n for n, r, _ in tests if r == "error"]  # an error is no failed assertion: verify needs a failure
    record.update(({"errors": errors} if errors else {}), **({"no_kind": True} if named.get("jest") else {}))
    if kind in SUITE_KINDS + PASS_KINDS + ("project-test", "acceptance"):  # the names of its tests (the end of a
        # group proves the cases that a plan line - Checks: names)
        record["ran"] = sorted(set(n for n, r, _ in tests if r != "skipped"))
        record["skipped"] = sorted(set(n for n, r, _ in tests if r == "skipped"))
    files = sorted(set(os.path.relpath(os.path.join(cwd or root, f), root) for f in named["files"] if f))
    record.update({"files": [f for f in files if not f.startswith("..")]} if files else {})
    if tests and all(r == "skipped" for _, r, _ in tests):  # a skipped test proves nothing (a real run, 2026-12-10)
        record.update(exit=code or 1, no_test=True)
        text = text.rstrip() + "\nTemper: " + NO_TEST_TEXT + "\n"
    elif tests and not failed and code not in (0, None):  # the exit code comes from another step: no test failed
        record["no_failed_test"] = True
    if (passing or kind in PASS_KINDS) and code == 0 and not record.get("no_test"):
        seen = _seen(root, command, cwd or root, junit)
        record.update(pass_fields(root, command, len(tests), seen))
    elif kind == "baseline" and code == 0 and tests and not record.get("no_test"):
        record["seen"] = _seen(root, command, cwd or root, junit)  # a later up-to-date run can take its reports
    if record.get("no_report"):
        record["exit"] = 1
        text = text.rstrip() + "\nTemper: " + NO_REPORT_TEXT + "\n"
    if judge is not None:
        record.update(judge(code, tests))
    if record["exit"] not in (0, None):  # the record keeps the path of the full output, not the text
        record["log"] = os.path.join(".temper", "logs", "%d-%s.log" % (_count(root) + 1, name))
        store.write_file(os.path.join(root, record["log"]), text)
    with open(path(root), "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record, text


def pass_fields(root, command, tests, seen):
    """The one rule of a pass, for a run with exit 0 that must pass: the fields that it adds to the record.
    A run whose reports show tests: its place (seen), so that a later run can find it. A run that wrote or
    changed no report, in a project whose tests write reports (the baseline wrote reports), ran no test: no_report.
    The one case of no new report that passes: each report file is as an earlier pass of the same command (or the
    baseline) left it. That is a test task that Gradle skips as up to date: its inputs did not change, so its last
    result stands (reports_of: the line number of that record). The commit and the work tree are not part of the
    rule: a change of a file that is no input of the tests (a doc, a decision record, a new commit) does not make
    Gradle run the tests again (a full suite run, 2026-12-15).
    When the baseline wrote no report, the tools of the project write none, and the exit code decides."""
    from temper_lib import baseline  # baseline reads this module
    if not tests and not (baseline.load(root) or {}).get("reports"):
        return {}
    if tests:
        return {"seen": seen}
    for n, r in reversed(list(enumerate(records(root), 1))):
        if r.get("command") == command and r.get("seen") == seen and r["exit"] == 0:
            return {"reports_of": n}
    return {"no_report": True}


def _seen(root, command, cwd, junit):
    """One digest of the stamps of each report file after a run."""
    stamps = store.stamps(_report_files(root, command, cwd, junit))
    return hashlib.sha256(json.dumps(sorted(stamps.items())).encode("utf-8")).hexdigest()


def _count(root):
    """The number of records in the ledger."""
    if not os.path.exists(path(root)):
        return 0
    with open(path(root), encoding="utf-8") as f:
        return sum(1 for line in f if line.strip())


def not_red(record, compile_error_is_red=False):
    """The one rule of a red run: why the run is not a red, or None. A run where each test was skipped, a failure
    like the baseline, a failure with no report in a project whose tests write reports, a failure whose reports show
    no failed test, and a pass are not a red.
    The acceptance tests are written before the code, so for them a run with no report is a red."""
    if record.get("no_test"):
        return "no-test"
    if record.get("same_as_baseline"):
        return "same"
    if record.get("no_report") and not compile_error_is_red:
        return "no-report"
    if record.get("no_failed_test") and not compile_error_is_red:
        return "no-failed-test"
    return "passed" if record["exit"] in (0, None) else None


WHY_NOT_RED = {
    "no-test": "each test was skipped, so no test ran",
    "same": "the same tests failed in the baseline, so the project may not build here",
    "no-report": "this run wrote no test report, so no test ran. Read the full output to find why",
    "no-failed-test": "its reports show that no test failed, so another step failed. Read the full output to find "
                      "why",
    "passed": "it passed before the code"}


NO_REPORT_TEXT = ("No test ran: this run passed but wrote no test report, and the tests of this project write reports "
                  "(the baseline wrote them). Make the command run its tests, then run it again.")


NO_TEST_TEXT = ("No test ran: each test of the reports of this run was skipped, so the run proves nothing. Make the "
                "tests run here (a test that needs Docker skips when Docker is not reachable), then run it again.")


def failed_text(record):
    """What Temper shows for a failed run: the failed tests of its reports with the first lines of each message, or
    that it wrote no report, then the path of its full output. It states no cause that it did not read."""
    failed = record.get("failed") or []
    lines = ["%d test%s failed:" % (len(failed), "" if len(failed) == 1 else "s")] if failed else [
        NO_TEST_TEXT if record.get("no_test") else "No test of the reports of this run failed." if record.get("tests")
        else "No test ran: this run wrote no test report." if record.get("no_report") else
        "This run wrote no test report."]
    for name, message in failed[:10]:
        lines += ["  " + name] + ["    " + line for line in message.splitlines()]
    return lines + ["The full output: %s" % record["log"]] if record.get("log") else lines


def _flag_paths(command, cwd):
    """The files of the report options of a command (--outputFile, --test-reporter-destination), from cwd."""
    return [os.path.join(cwd, p) for p in re.findall(r"--(?:outputFile(?:\.junit)?|test-reporter-destination)[= ]"
                                                     r"([^\s;&|'\"]+)", command) if p != "stdout"]


def _report_files(root, command, cwd, junit):
    """The test reports of Maven and Gradle in each module, the report of pytest, and the file of a report flag."""
    found = [junit] + _flag_paths(command, cwd)
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in (".git", ".temper", "node_modules", ".venv", "venv"))  # one order
        parts = folder.split(os.sep)
        if parts[-1] in ("surefire-reports", "failsafe-reports") or parts[-3:-1] == ["build", "test-results"]:
            found += [os.path.join(folder, n) for n in sorted(files) if n.startswith("TEST-") and n.endswith(".xml")]
    return found


def results(root, before, command, cwd, junit, named):
    """[(name, result, message)] of each test of the reports that a run wrote or changed: the files that are not in
    before (the stamps of store.stamps before the run) or that have a new stamp. JUnit XML (Maven, Gradle, pytest,
    Vitest, node:test) and the JSON of Jest. The result: passed, failed, error or skipped. named
    gets each test file that a report names, and jest when a report gives no kind of failure."""
    out, files = [], _report_files(root, command, cwd, junit)
    now = store.stamps(files)
    for p in files:
        if p not in now or before.get(p) == now[p]:  # not there, or as an earlier run left it
            continue
        try:
            if p.endswith(".json"):
                with open(p, encoding="utf-8") as f:
                    suites = json.load(f).get("testResults", [])
                named["files"].update(s.get("name") for s in suites)
                named["jest"] = True
                out += [(a.get("fullName") or a.get("title"), SKIPPED.get(a["status"], a["status"]),
                         "\n".join(a.get("failureMessages") or [])) for s in suites
                        for a in s.get("assertionResults", [])]
                continue
            for case in ElementTree.parse(p).getroot().iter("testcase"):
                bad = [c for c in case if c.tag in ("failure", "error", "skipped")][:1]
                name = case.get("classname") or ""  # Vitest names the file of the test
                named["files"].add(case.get("file") or (name if os.path.isfile(os.path.join(cwd, name)) else None))
                message = "\n".join(x for x in [bad and bad[0].get("message"), bad and bad[0].text] if x).strip()
                out.append((".".join(x for x in (case.get("classname"), case.get("name")) if x),
                            {"failure": "failed"}.get(bad[0].tag, bad[0].tag) if bad else "passed", message))
        except (OSError, ValueError, KeyError, AttributeError, ElementTree.ParseError):
            continue
    return out


SKIPPED = {"pending": "skipped", "todo": "skipped", "disabled": "skipped"}  # the words of Jest


def _run_slug(root):
    """The slug of the active run, so that the rows of two runs in one ledger stay apart; else None."""
    try:
        state = store.load_state(root)
    except store.Stop:
        return None
    return state.get("slug") if state else None


def records(root):
    if not os.path.exists(path(root)):
        return []
    try:
        with open(path(root), encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError):
        raise store.Stop("The file .temper/ledger.jsonl is broken. Temper cannot read the test runs.")
