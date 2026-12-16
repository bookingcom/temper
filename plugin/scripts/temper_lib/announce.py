"""The line before a step that runs commands of the project: what runs, and about how long.

A real run (2026-12-16): the checks after a repair ran for 5 minutes in one call of the CLI, and the screen showed
nothing new. The model shows the text of Temper only between two calls, so `next` first gives this line alone, and
the next call runs the commands. The time comes from the ledger: the last run of the same command in this
checkout. A command with no earlier run gives no time. No setting is needed.
"""
import os
import time

from temper_lib import config, ledger, repo

LONG = ("group-end", "repair-after", "check-run")  # the steps that run commands of the project
SHORT = 10  # seconds: a shorter wait needs no time on the line
TITLE = {"group-end": "Build", "repair-after": "Review", "check-run": "Check"}


def last_seconds(root, command):
    """The seconds of the last run of the command that ended (exit not None), or None."""
    for r in reversed(ledger.records(root)):
        if r.get("command") == command and r.get("exit") is not None and r.get("seconds") is not None:
            return r["seconds"]
    return None


def _name(path):
    return os.path.basename(path)


def commands(root, state, step):
    """(what, [(label, command)]) of the step, or None when it runs no command of the project."""
    if step == "group-end":
        from temper_lib import acceptance, build
        _, found = build._plan(root, state)
        g = build._group_of(found, state["group"])
        out = [("the check of %s" % g["id"], g["check"])] if g.get("check") else []
        entries = state.get("acceptance") or []
        out += [("acceptance test %s" % _name(e["path"]), e["command"]) for e in entries
                if e.get("where") == "project" and acceptance.due_group(e, found) == g["id"]]
        out += [("acceptance test %s builds" % _name(e["path"]), e["command"]) for e in entries
                if e.get("where") == "hidden" and e.get("built") and acceptance.due_group(e, found) != g["id"]]
        return "%s · end of the group" % g["id"], out
    if step == "repair-after":
        from temper_lib import review
        kind, last = review.last_fix(state)
        if kind == "repair" and not repo.run_changes(root, state.get("start_dirty")) and not last.get("commit"):
            return None  # nothing changed: no command runs
        if kind == "repair" and last.get("design") == "changed" and not last.get("design_answer"):
            return None  # the question repair-design comes first: no command runs before the answer
        out = [("acceptance test %s" % _name(e["path"]), e["command"]) for e in state.get("acceptance") or []]
        if state.get("test_command"):
            out.append(("the test command", state["test_command"]))
        return "checks after %s %d" % (kind, last["n"]), out
    if step == "check-run":
        found = dict(config.load(root)["check.commands"])
        if state.get("test_command"):
            found.setdefault("test", state["test_command"])
        out = [(name, found[name]) for name in ("test", "coverage", "lint", "security") if found.get(name)]
        return "your check commands", out
    return None


def _minutes(seconds):
    return "%d s" % round(seconds) if seconds < 60 else "%d min" % round(seconds / 60.0)


def line(root, state, step):
    """The line before the step, or None when it runs no command. A command that runs two times in the step (the
    test command is also the coverage command) counts one time."""
    found = commands(root, state, step)
    if not found or not found[1]:
        return None
    what, runs = found
    seen, known, unknown = set(), 0.0, False
    for _, command in runs:
        if command in seen:
            continue
        seen.add(command)
        seconds = last_seconds(root, command)
        if seconds is None:
            unknown = True
        else:
            known += seconds
    labels = [label for label, _ in runs]
    shown = ", ".join(labels[:4]) + (" and %d more" % (len(labels) - 4) if len(labels) > 4 else "")
    took = (" · about %s%s" % (_minutes(known), " or more" if unknown else "")) if known >= SHORT else ""
    return "Temper · %s · %s: %s%s · started %s" % (TITLE[step], what, shown, took, time.strftime("%H:%M"))
