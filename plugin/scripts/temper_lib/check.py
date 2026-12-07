"""The Check stage (SPEC 6.6): the CLI runs the commands of the project, no model.

Each command of check.commands that is set runs one time. The command `test` is the test command of the run
(6.1). A failed command is a finding with the source `check`: the question findings (6.7) asks about it.
"""
from temper_lib import baseline, config, gates, ledger, repo, review, store, terminal

NAMES = ("test", "coverage", "lint", "security")
ROW = {"test": "the tests of your project pass (test)",
       "coverage": "coverage is not below the baseline (coverage)",
       "lint": "the lint command passes (lint)",
       "security": "the security command passes (security)"}
ROWS = tuple(ROW[n] for n in NAMES)


def commands(root, state):
    """(name, command or None) for each of the four names, in order."""
    found = config.load(root)["check.commands"]
    return [(n, state.get("test_command") if n == "test" else found.get(n)) for n in NAMES]


def judge(name, command, code, output, record):
    """(result, detail) of one command. record: the baseline. A failed command has its claim as the detail."""
    if not command:
        return "not measured", "not set"
    if name == "test" and baseline.counts_as_none(record):
        return "not measured", "the baseline has no result, and you chose Go on"
    if code is None:
        return "fail", "the command %s ended with no result (%s)" % (name, command)
    failed = "the command %s failed (%s, exit %s)" % (name, command, code)
    if name == "test" and code != 0 and record and record["status"] == "failed":
        old = set(baseline.compare_form(line) for line in record["failing_lines"])
        new = [line for line in baseline.failing_lines(output) if baseline.compare_form(line) not in old]
        if not new:
            return "pass", "each failing line was a failing line of the baseline"
        return "fail", "%s, with a failing line that was not red in the baseline: %s" % (failed, new[0].strip())
    if code != 0:
        return "fail", failed
    if name != "coverage":
        return "pass", "exit 0"
    number, base = baseline.coverage_number(output), (record or {}).get("coverage")
    if number is None or base is None:
        return "not measured", "no coverage number" if number is None else "the baseline has no coverage number"
    if number < base:
        return "fail", "coverage is %g%%, below the baseline %g%% (%s)" % (number, base, command)
    return "pass", "%g%% (baseline %g%%)" % (number, base)


def _add(state, name, claim):
    number = max([f["number"] for f in state["findings"]] or [0]) + 1
    state["findings"].append({"number": number, "level": "high", "file": None, "line": None, "claim": claim,
                              "status": "open", "reason": None, "source": "check", "check": name, "row": ROW[name]})


def run(root, state, record):
    """Run each command, record the rows, and keep a finding for each failed command."""
    results, green = [], state.get("green_test")
    head = repo.head_commit(root) if green else None
    for name, command in commands(root, state):
        code, seconds, output, reused = None, None, "", None
        if name == "test" and command and green and green["commit"] == head:  # passed on this commit (6.6)
            code, seconds, reused = green["exit"], green["seconds"], green["after"]
        elif command and not (name == "test" and baseline.counts_as_none(record)):
            done, output = ledger.run(root, "check", name, command)
            code, seconds = done["exit"], done["seconds"]
        result, detail = judge(name, command, code, output, record)
        if reused:
            result, detail = "pass", "exit 0" if code == 0 else "each failing line was a failing line of the baseline"
        results.append({"name": name, "command": command, "exit": code, "seconds": seconds, "result": result,
                        "detail": detail, "reused": reused})
    state["check_results"] = results
    mine = [f for f in state["findings"] if f["source"] == "check"]
    for r in results:
        kept = [f for f in mine if f["check"] == r["name"] and f["status"] != "repaired"]
        if r["result"] != "fail":
            for f in kept:
                if f["status"] == "open":
                    f["status"], f["repaired_by"] = "repaired", review.fixed_by(state)
        elif not kept:
            _add(state, r["name"], r["detail"])
        elif kept[0]["status"] == "open":
            kept[0]["claim"] = r["detail"]
    gates.record(root, "check", [(r["result"], ROW[r["name"]]) for r in results])
    review.link(root, state)
    for f in state["findings"]:
        if f["source"] == "check" and f["status"] == "accepted":
            gates.accept(root, "check", f["row"])
    return results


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
    """The row Ran in the place of Made; the commands that are not set share one row (SPEC 5 and 6.6)."""
    results = state.get("check_results") or []
    accepted = set(r["check"] for r in gates.rows(root) if r["stage"] == "check" and r["accepted"])
    rows, ran = [], []
    for r in results:
        if not r["command"]:
            continue
        note = "" if r["result"] != "not measured" else ": " + r["detail"]
        rows.append((r["result"], ROW[r["name"]] + note + (" (accepted by you)" if ROW[r["name"]] in accepted else "")))
        if r["exit"] is not None:
            extra = "" if r["result"] != "pass" or r["detail"] == "exit 0" else ": " + r["detail"]
            again = " (after %s, on this commit: not run again)" % r["reused"] if r.get("reused") else ""
            ran.append("%s: %s, exit %s, %s%s%s" % (r["name"], r["command"], r["exit"],
                                                    terminal.duration(r["seconds"]), extra, again))
    unset = [r["name"] for r in results if not r["command"]]
    if unset:
        rows.append(("not measured", "%s: not set in .claude/temper.config.yaml (check.commands)" % ", ".join(unset)))
    made = [p for line in ran for p in terminal.wrap(line, 2)] or ["no command ran"]
    details = []
    found = [f for f in state["findings"] if f["source"] == "check"]
    if found:
        details.append(("Findings", [p for f in found for p in terminal.wrap("#%d [check] %s: %s" % (
            f["number"], f["claim"], _status(f)), 2)]))
    missed = baseline.not_run(root, state.get("test_command"))
    if missed:
        details.append(("Not run", [p for line in missed for p in terminal.wrap(line, 2)]))
    details.append(("Baseline", terminal.wrap(baseline.line(baseline.load(root)), 0)))
    next_text = "Your answer about the failed commands" if open_findings(state) else "Your approval of the result"
    return terminal.summary("Check", *(terminal.stage_number(state, "check") + (None, None)), _seconds(state), made, rows, details,
                            next_text, made_label="Ran")
