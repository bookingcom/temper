"""ledger.jsonl: one line for each test run that counts. Only the CLI writes it, by running the command."""
import glob
import json
import os
import re
import signal
import subprocess
import time

from temper_lib import config, store


def path(root):
    return os.path.join(store.temper_dir(root), "ledger.jsonl")


def run(root, kind, ident, command, limit=None, judge=None, cwd=None):
    """Run a project command in the root, with the environment of the person and the variables of check.env,
    and record it. After limit seconds the command and its children stop, and the exit is None. judge(exit,
    output) gives more fields for the record."""
    begin = time.time()
    env = dict(os.environ)
    env.update((k, os.path.expandvars(v)) for k, v in config.load(root)["check.env"].items())
    child = subprocess.Popen(command, shell=True, cwd=cwd or root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, start_new_session=limit is not None, env=env)
    try:
        output, code = child.communicate(timeout=limit)[0], child.returncode
    except subprocess.TimeoutExpired:
        os.killpg(child.pid, signal.SIGKILL)
        output, code = child.communicate()[0], None
    record = {"at": store.now(), "run": _run_slug(root), "kind": kind, "id": ident, "command": command,
              "exit": code, "seconds": round(time.time() - begin, 1)}
    text = output.decode("utf-8", "replace")
    if code == 0 and ran_no_test(text):  # a skipped test proves nothing: never a pass (a real run, 2026-12-10)
        record.update(exit=1, no_test=True)
        text = text.rstrip() + "\nTemper: " + NO_TEST_TEXT + "\n"
    if code not in (0, None) and did_not_build(text):  # a compile error is not a red: no test ran
        record["no_build"] = True
    text += report_lines(text, begin) if code not in (0, None) else ""  # a repair read a javadoc warning as the failure
    if judge is not None:
        record.update(judge(code, text))
    os.makedirs(store.temper_dir(root), exist_ok=True)
    with open(path(root), "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record, text


def not_red(record, compile_error_is_red=False):
    """The one rule of a red run: why the run is not a red, or None. A run where each test was skipped, a failure
    like the baseline, a compile or import error, and a pass are not a red. The acceptance tests are written before
    the code, so for them a compile error is a red (compile_error_is_red)."""
    if record.get("no_test"):
        return "no-test"
    if record.get("same_as_baseline"):
        return "same"
    if record.get("no_build") and not compile_error_is_red:
        return "no-build"
    return "passed" if record["exit"] in (0, None) else None


WHY_NOT_RED = {
    "no-test": "each test was skipped, so no test ran",
    "same": "it failed the same way as the baseline, so the project may not build here",
    "no-build": "it did not build, so no test ran: a compile or import error is not a red. Write the signature of "
                "the code first (an empty function or class), so that the test fails on its assertion",
    "passed": "it passed before the code"}


NO_TEST_TEXT = ("No test ran: the command exited 0, but each of its tests was skipped, so the run proves nothing. "
                "Make the tests run here (a test that needs Docker skips when Docker is not reachable), then run it "
                "again.")
# The summary lines of a test run: Maven (Surefire and Failsafe), pytest, Jest and Vitest.
_MAVEN = re.compile(r"Tests run: (\d+), Failures: \d+, Errors: \d+, Skipped: (\d+)")
_PYTEST = re.compile(r"^=+ (.*) in [\d.]+s(?: \([^)]*\))? =+$", re.M)
_JEST = re.compile(r"^Tests:\s+(.*\d+ total)$", re.M)
_VITEST = re.compile(r"^\s*Tests\s+(.*)\(\d+\)\s*$", re.M)


# The lines of a build that stopped before a test ran: Maven, Gradle (Java and Kotlin), the TypeScript compiler,
# Python (a test file that cannot import or parse) and Go.
_NO_BUILD = re.compile(r"COMPILATION ERROR|Compilation failure|Compilation failed|Execution failed for task '[^']*:"
                       r"compile\w*'|^e: file:|error TS\d+:|^E\s+(ImportError|ModuleNotFoundError|SyntaxError)\b|"
                       r"^(ImportError|ModuleNotFoundError|SyntaxError): |ERROR collecting |\[build failed\]|"
                       r"^FAIL\s+\S+\s+\[setup failed\]", re.M)


def report_lines(text, since):  # the failed tests of the Maven reports whose folder a -q output names
    parts = sorted(p for d in set(re.findall(r"See (\S+-reports) for the individual", text))
                   for p in glob.glob(os.path.join(d, "*.txt")) if os.path.getmtime(p) >= since - 1)
    found = [line for p in parts for lines in [open(p, encoding="utf-8", errors="replace").read().splitlines()]
             if any("<<< " in x for x in lines) for line in lines[3:15]]
    return "\nTemper: the failed tests in the reports of this run:\n%s\n" % "\n".join(found[:40]) if found else ""


def did_not_build(text):
    """True when the output says that the build or the import of a test stopped before any test ran."""
    return bool(_NO_BUILD.search(text))


def build_lines(text, most=12):
    """The lines of the output that name a compile or import error, for a reason."""
    hits = [l.rstrip() for l in text.splitlines() if re.search(r"ERROR|[Ee]rror|error TS|^e: ", l)]
    return hits[:most]


def ran_no_test(text):
    """True when the output of a test command says that its tests ran, and each one was skipped."""
    totals = [m for line in text.splitlines() if "Time elapsed" not in line for m in _MAVEN.findall(line)]
    if totals:  # a line with no time is the total of one module: add the modules (Surefire and Failsafe)
        run, skipped = sum(int(m[0]) for m in totals), sum(int(m[1]) for m in totals)
        return run > 0 and run == skipped
    for pattern, ran in ((_PYTEST, r"\d+ (passed|failed|errors?|xpassed|xfailed)"), (_JEST, r"\d+ (passed|failed)"),
                         (_VITEST, r"\d+ (passed|failed)")):
        found = pattern.findall(text)
        if found:  # a command can print more than one summary: no test ran only when each one says so
            return all("skipped" in s and not re.search(ran, s) for s in found)
    return False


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
