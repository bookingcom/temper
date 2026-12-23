"""The Check stage: the CLI runs the commands of the project, no model.

Each command of check.commands that is set runs one time. The command `test` is the test command of the run
. A failed command is a finding with the source `check`: the question findings asks about it.
"""
import os

from temper_lib import (baseline, build, config, detect, gates, intent, ledger, plan, repo, review, store, terminal,
                        testguard)

NAMES = ("test", "coverage", "lint", "security")
GUARDS = ("committed", "tests", "records")  # the CLI judges them, with no command of the project
ROW = {"test": "the tests of your project pass (test)",
       "coverage": "coverage is not below the baseline (coverage)",
       "lint": "the lint command passes (lint)",
       "security": "the security command passes (security)",
       "committed": "each file that the run changed is in a commit",
       "tests": "no test of the project was deleted or lost a test",
       "records": "each decision record that the run changed has its tag"}
ROWS = tuple(ROW[n] for n in NAMES + GUARDS)


def commands(root, state):
    """(name, command or None) for each of the four names, in order."""
    found = dict(baseline.found(root), **config.load(root)["check.commands"])  # the config wins
    return [(n, state.get("test_command") if n == "test" else found.get(n)) for n in NAMES]


def judge(name, command, code, output, record, number=None, run=None):
    """(result, detail) of one command. record: the baseline; run: the ledger record of the command. A failed
    command has its claim as the detail. number: the coverage that a report file of the coverage command gives,
    (Temper reads no percent of the output). Against a red baseline, the failed tests of the reports decide, never console text."""
    if not command:
        return "not measured", "not set"
    if name == "test" and baseline.counts_as_none(record):
        return "not measured", "the baseline has no result, and you chose Go on"
    if code is None:
        return "fail", "the command %s ended with no result (%s)" % (name, command)
    if name == "test" and (run or {}).get("no_test") or name == "test" and (run or {}).get("no_report"):
        return "fail", "the command test ran no test (%s): %s" % (command, "each test was skipped" if (
            run or {}).get("no_test") else "it wrote no new test report, and the baseline wrote reports")
    failed = "the command %s failed (%s, exit %s)" % (name, command, code)
    if name == "test" and code != 0 and record and record["status"] == "failed":
        names = [n for n, _ in (run or {}).get("failed") or []]
        if not (record.get("reports") and names):
            return "not measured", ("the baseline failed too, and the reports of this run name no failed test: "
                                    "Temper cannot tell a new failure from an old one (%s, exit %s)" % (command, code))
        new = [n for n in names if n not in set(record.get("failed_tests") or [])]
        if not new:
            return "pass", "each failed test failed in the baseline"
        return "fail", "%s, with a failed test that did not fail in the baseline: %s" % (failed, new[0])
    if code != 0:
        return "fail", failed
    if name != "coverage":
        return "pass", "exit 0"
    base = (record or {}).get("coverage")  # number: from the report files of the command, never from its output
    if number is None or base is None:
        return "not measured", ("the command wrote no coverage report that Temper reads (JaCoCo, Cobertura, lcov, "
                                "Istanbul)" if number is None else "the baseline has no coverage number")
    if number < base:
        return "fail", "coverage is %g%%, below the baseline %g%% (%s)" % (number, base, command)
    return "pass", "%g%% (baseline %g%%)" % (number, base)


def _add(state, name, claim):
    number = max([f["number"] for f in state["findings"]] or [0]) + 1
    state["findings"].append({"number": number, "level": "high", "file": None, "line": None, "claim": claim,
                              "status": "open", "reason": None, "source": "check", "check": name, "row": ROW[name]})


def left_over(root, state):
    """The paths that the run changed or made and that no commit holds: a test that passes with them in the work
    tree does not prove the commits. A path that was changed before the run started is not counted."""
    before = state.get("start_dirty") or {}
    return sorted(p for p, d in repo.dirty(root).items()
                  if (p not in before or before[p] != d) and not repo.is_output(p))


def replaces(root, state):
    """The tests that the plan replaces on purpose (its lines `- Replaces:`): [(task, name, why)]."""
    text = build._read(os.path.join(store.spec_dir(root, state["slug"]), "plan.md"))
    return plan.replaced(plan.parse(text)) if text and state.get("route") == "full" else []


def removes(root, state):
    """The files that the plan removes on purpose (its lines `- Removes:`)."""
    text = build._read(os.path.join(store.spec_dir(root, state["slug"]), "plan.md"))
    return plan.removed(plan.parse(text)) if text and state.get("route") == "full" else []


SUPERSEDES = "Supersedes:"  # the header field of a new record that names the record it replaces
HEADER_LINES = 30


def _supersedes(root, path, records):
    """The records of the project that the header field Supersedes: of a new record names, by path or by file
    name (with or without .md)."""
    try:
        with open(os.path.join(root, path), encoding="utf-8", errors="replace") as f:
            head = [next(f, "") for _ in range(HEADER_LINES)]
    except OSError:
        return []
    values = " ".join(line.split(SUPERSEDES, 1)[1] for line in head if line.lstrip("-*# ").startswith(SUPERSEDES))
    tokens = set(values.replace("`", " ").replace(",", " ").replace("[", " ").replace("]", " ").split())
    return [r for r in records if r in tokens or os.path.basename(r) in tokens
            or os.path.splitext(os.path.basename(r))[0] in tokens]


def record_problems(root, state):
    """Git is the truth: each record of the project that the commits of the run change or remove, and each record
    that a new record supersedes (its header Supersedes:), has the tag changes or supersedes in plan.md (intent.md in
    lite); the new records are not more than the lines New decision record: of the intent."""
    spec = store.spec_dir(root, state["slug"])
    doc = "intent.md" if state.get("route") == "lite" else "plan.md"
    tags = intent.record_tags(build._read(os.path.join(spec, doc)) or "")
    new_lines = intent.new_records(build._read(os.path.join(spec, "intent.md")) or "")
    records = repo.decision_records(root, state["base"])
    out = repo.git(root, "diff", "--name-status", "--no-renames", state["base"], "HEAD", "--",
                   *repo.DECISION_FOLDERS)
    touched, new = [], []
    for line in out.stdout.splitlines() if out.returncode == 0 else []:
        status, _, path = line.partition("\t")
        if path in records:
            touched.append(path)
        elif status.startswith("A") and repo.is_record(path):
            new.append(path)
            touched += [r for r in _supersedes(root, path, records) if r not in touched]
    problems = ["%s: the run changes this decision record, and %s does not tag it [changes] or [supersedes]"
                % (p, doc) for p in touched if tags.get(p) not in ("changes", "supersedes")]
    if len(new) > len(new_lines):
        problems.append("the run adds %d decision record(s) (%s), and the intent asks for %d (New decision record:)"
                        % (len(new), ", ".join(new), len(new_lines)))
    return problems


def guards(root, state):
    """The rows that the CLI judges with git only: the commits hold the change, and no test was lost. A state
    with no record of the work tree at its start (a run of an earlier version) has no row committed."""
    out = []
    if "start_dirty" in state:
        left = left_over(root, state)
        out.append({"name": "committed", "command": None, "guard": True, "exit": None, "seconds": None,
                    "reused": None, "result": "fail" if left else "pass",
                    "detail": ("the run changed these files and no commit holds them: %s. Each part of the push "
                               "holds only its commits, so it does not build without them. Commit them in the "
                               "group that needs them, or remove them" % ", ".join(left)) if left else
                    "the work tree has no change of the run that is not in a commit"})
    if state.get("base"):
        command = state.get("test_command")
        last = [r for r in ledger.records(root) if r["kind"] in ledger.SUITE_KINDS[1:] and r["command"] == command]
        declared = replaces(root, state)
        lost, measured = testguard.lost(root, state["base"], "HEAD", removes(root, state), baseline.load(root),
                                        last[-1] if last else None, [name for _, name, _ in declared])
        out.append({"name": "tests", "command": None, "guard": True, "exit": None, "seconds": None, "reused": None,
                    "result": "fail" if lost else "pass" if measured else "not measured",
                    "detail": ("a test of the project is gone: %s. A test can pin a decision record: put it back. "
                               "Do not give another test its name. When a task replaced it on purpose, the plan "
                               "names it on a line ``- Replaces: `<Class>.<method>`: <why>``, or you accept this "
                               "finding" % "; ".join(lost)) if lost else
                    ("each test of the baseline ran in the last test run" + (
                        "; replaced on purpose (the plan): %s" % ", ".join("%s (%s: %s)" % (n, t, w)
                                                                           for t, n, w in declared)
                        if declared else "")) if measured else "no test file was deleted; the reports do not name the tests of the baseline "
                    "and of the last test run, so Temper did not compare them"})
    if state.get("base") and state.get("route") != "bug":
        found = record_problems(root, state)
        out.append({"name": "records", "command": None, "guard": True, "exit": None, "seconds": None,
                    "reused": None, "result": "fail" if found else "pass",
                    "detail": "; ".join(found) if found else "each changed decision record has its tag"})
    return out


def run(root, state, record):
    """Run each command, record the rows, and keep a finding for each failed command."""
    results, green = [], state.get("green_test")
    head = repo.head_commit(root) if green else None
    clean = "start_dirty" not in state or not left_over(root, state)  # a pass on a work tree with files that no commit holds proves nothing
    test_run = None  # (command, exit, output, start) of a test command that ran in this Check
    for name, command in commands(root, state):
        code, seconds, output, reused, number, shared, done = None, None, "", None, None, False, None
        if name == "test" and command and green and green["commit"] == head and clean:  # passed on this commit
            code, seconds, reused = green["exit"], green["seconds"], green["after"]
        elif name == "coverage" and command and test_run and test_run[0] == command:  # one run gives the two
            code, seconds, output, shared = test_run[1], 0, test_run[2], True
            number = detect.report_coverage(root, test_run[3])
        elif command and not (name == "test" and baseline.counts_as_none(record)):
            since = detect.coverage_stamps(root)  # the coverage files before the run
            done, output = ledger.run(root, "check", name, command, passing=name == "test")  # a test run must run a test
            code, seconds = done["exit"], done["seconds"]
            if name == "test":
                test_run = (command, code, output, since)
            if name == "coverage":
                number = detect.report_coverage(root, since)
        result, detail = judge(name, command, code, output, record, number, done)
        if shared:
            detail += "; from the test run, the same command"
        if reused:
            result, detail = "pass", "exit 0" if code == 0 else "each failed test failed in the baseline"
        results.append({"name": name, "command": command, "exit": code, "seconds": seconds, "result": result,
                        "detail": detail, "reused": reused})
    results += guards(root, state)
    state["check_results"] = results
    mine = [f for f in state["findings"] if f["source"] == "check"]
    for r in results:
        kept = [f for f in mine if f["check"] == r["name"] and f["status"] not in ("repaired", "replanned")]
        if r["result"] != "fail":
            for f in kept:
                if f["status"] == "open":
                    f["status"], f["repaired_by"] = "repaired", review.fixed_by(state)
        elif not kept:
            _add(state, r["name"], r["detail"])
        elif kept[0]["status"] == "open":
            kept[0]["claim"] = r["detail"]
    gates.record(root, "check", [(r["result"], ROW[r["name"]]) for r in results], state)
    review.link(root, state)
    for f in state["findings"]:
        if f["source"] == "check" and f["status"] == "accepted":
            gates.accept(root, "check", f["row"])
    return results


def unset_names(state):
    """The names of the commands that did not run because the config does not set them."""
    return [r["name"] for r in state.get("check_results") or [] if not r["command"] and not r.get("guard")]


def open_findings(state):
    return [f for f in state["findings"] if f["source"] == "check" and f["status"] == "open"]


def _seconds(state):
    return store.stage_seconds(state, "check")


def _status(f):
    if f["status"] == "accepted":
        return "accepted by you: %s" % f["reason"]
    if f["status"] == "repaired":
        return review.repaired_words(f)
    return "open"


def summary(root, state):
    """The row Ran in the place of Made; the commands that are not set share one row."""
    results = state.get("check_results") or []
    accepted = set(r["check"] for r in gates.rows(root) if r["stage"] == "check" and r["accepted"])
    rows, ran = [], []
    for r in results:
        if r.get("guard"):
            rows.append((r["result"], ROW[r["name"]] + (" (accepted by you)" if ROW[r["name"]] in accepted else "")))
            continue
        if not r["command"]:
            continue
        note = "" if r["result"] != "not measured" else ": " + r["detail"]
        rows.append((r["result"], ROW[r["name"]] + note + (" (accepted by you)" if ROW[r["name"]] in accepted else "")))
        if r["exit"] is not None:
            extra = "" if r["result"] != "pass" or r["detail"] == "exit 0" else ": " + r["detail"]
            again = " (after %s, on this commit: not run again)" % r["reused"] if r.get("reused") else ""
            ran.append("%s: %s, exit %s, %s%s%s" % (r["name"], r["command"], r["exit"],
                                                    terminal.duration(r["seconds"]), extra, again))
    unset = unset_names(state)
    if unset:
        rows.append(("not measured", "%s: not run, because .claude/temper.config.yaml has no such command "
                     "(check.commands)" % ", ".join(unset)))
    made = [p for line in ran for p in terminal.wrap(line, 2)] or ["no command ran"]
    details = []
    if unset:
        details.append(("To set", [p for line in detect.how_to_set(root, unset) for p in terminal.wrap(line, 2)]))
    found = [f for f in state["findings"] if f["source"] == "check"]
    if found:
        details.append(("Findings", [p for f in found for p in terminal.wrap("#%d [check] %s: %s" % (
            f["number"], f["claim"], _status(f)), 2)]))
    missed = baseline.not_run(root, state.get("test_command"))
    if missed:
        details.append(("Not run", [p for line in missed for p in terminal.wrap(line, 2)]))
    details.append(("Baseline", terminal.wrap(baseline.line(baseline.load(root)), 0)))
    next_text = review.repair_next(state) or (
        "Your answer about the failed commands" if open_findings(state) else "Your approval of the result")
    return terminal.summary("Check", *(terminal.stage_number(state, "check") + (None, None)), _seconds(state), made, rows, details,
                            next_text, made_label="Ran")
