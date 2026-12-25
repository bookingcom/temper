"""The events command (config key events.command): one JSON line on stdin for each event of a run.

The events: run_start, stage_start, stage_end, unit_start, unit_end, question, answer, repair, check, milestone,
wait_start, wait_end, run_end. A unit is a part of a stage: a task (T1), a group (G1), the acceptance agent, the
request agent or the picture agent. repair has the optional fields why (by rule, answer, checks, findings), unit, group, agent and
request. check: each row of the gates of a stage. milestone: spec-approved, review-ready. A wait is the baseline.
run_end has end paused at a Stop; run_start has resumed at the continue. A repair of review findings gives
stage_start and stage_end of build (or fix) with rework. Format 1 only adds names and optional
fields: a reader of format 1 ignores what it does not know. The line (format 1) holds the
event, the stage, the run id, the ticket key, the time (UTC) and the version of Temper. It holds no code, no
prompt, no file content and no text of the person: a question gives the id of the question, an answer the id of
the option (its number, or typed, stop, back).

Temper splits the command with shlex.split, expands a ~ at the start of each part, and starts the program with no shell, in the root of the repository,
with the environment of the session. It waits up to LIMIT seconds for each event, so the order is exact. A failure
or a timeout never stops a run: the report has one warning line.

The events come from the time events of state.json (store.stamp), at each save: state["events_sent"] counts the
time events already sent. With no command, nothing runs and the state does not change.
"""
import json
import os
import re
import shlex
import subprocess
import time

FORMAT = 1
LIMIT = 5  # seconds
STAGES = ("intent", "plan", "build", "review", "check", "finish", "rca", "fix", "pipeline")
NAMES = ("run_start", "stage_start", "stage_end", "unit_start", "unit_end", "question", "answer", "repair", "check",
         "milestone", "wait_start", "wait_end", "run_end")
UNIT = re.compile(r"^(T\d+|G\d+|acceptance|request|picture)-(start|done)$")  # a part of a stage: a task, a group, an agent
REPAIR_FIELDS = ("why", "unit", "group", "agent", "request", "attempt", "check")  # the optional fields of repair; each one is a word or an id
NOT_EVENTS = ("plan approved again", "hold lifted", "make a plan", "review-passed")  # notes of the report only


def utc(epoch=None):
    """The time of an event: UTC, ISO 8601."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch if epoch is not None else time.time()))


def line(state, event, stage, at, extra=None):
    """The JSON line of one event, format 1."""
    from temper_lib import store
    run = state["run_id"] if "run_id" in state and state["run_id"] is None else store.run_id(state)
    body = {"format": FORMAT, "event": event, "stage": stage, "run": run,
            "ticket": state.get("key") or None, "time": at, "temper": store.version()}
    body.update(extra or {})
    return json.dumps(body, sort_keys=True)


def of_time(state, t):
    """(event, stage, extra) of one time event of state.json, or None when it is not an event of the list."""
    name, stage = t.get("event") or "", t.get("stage") or state.get("stage")  # the stage at the stamp
    if name == "start":
        return "run_start", stage, {}
    if name == "resumed":
        return "run_start", stage, {"resumed": True}
    if name == "paused":
        return "run_end", stage, {"end": "paused"}
    if name == "check":
        return "check", stage, {k: t[k] for k in ("check", "result", "group") if t.get(k)}
    if name == "milestone":
        return "milestone", stage, {k: t[k] for k in ("name", "doc", "request") if t.get(k) is not None}
    if name in ("wait-start", "wait-done"):
        return ("wait_start" if name == "wait-start" else "wait_end"), stage, {"reason": t.get("reason")}
    if name in ("rework-start", "rework-done") and t.get("to") in STAGES:
        return ("stage_start" if name == "rework-start" else "stage_end"), t["to"], {"rework": True}
    if name == "repair":
        return "repair", stage, {k: t[k] for k in REPAIR_FIELDS if t.get(k)}
    if name == "asked":
        return "question", stage, {"question": t.get("id")}
    if name in ("answer", "stopped"):
        return "answer", stage, {"question": t.get("id"), "option": t.get("option") or
                                 ("stop" if name == "stopped" else None)}
    for end, event in (("-start", "stage_start"), ("-done", "stage_end")):
        if name.endswith(end) and name[:-len(end)] in STAGES:
            return event, name[:-len(end)], {}
    unit = UNIT.match(name)
    if unit:
        return ("unit_start" if unit.group(2) == "start" else "unit_end"), stage, {"unit": unit.group(1)}
    return None


def run(root, command, text):
    """Run the command with one line on stdin. None when it passed, else the reason of the failure."""
    try:
        args = [os.path.expanduser(a) if a.startswith("~") else a for a in shlex.split(command)]  # ~ as in packs
        out = subprocess.run(args, input=text + "\n", cwd=root, capture_output=True, text=True,
                             timeout=LIMIT)
    except subprocess.TimeoutExpired:
        return "it ran more than %d s" % LIMIT
    except (OSError, ValueError) as e:
        return "it did not start (%s)" % (e.strerror if isinstance(e, OSError) and e.strerror else e)
    return None if out.returncode == 0 else "it ended with the exit code %d" % out.returncode


def _command(root):
    from temper_lib import config
    try:
        return config.load(root, rules=False)["events.command"]
    except Exception:  # a bad config stops the run elsewhere, with its own line
        return None


def _send(root, state, command, event, stage, at, extra=None):
    reason = run(root, command, line(state, event, stage, at, extra))
    if reason:
        fails = state.setdefault("event_failures", {"count": 0, "first": None})
        fails["count"] += 1
        fails["first"] = fails["first"] or "%s: %s" % (event, reason)


def direct(root, run_id, events, key=None):
    """Send events at once, with no state.json: the Pipeline stage, which runs with no active run. run is the id
    of the run of Temper that made the request, or None; key is the ticket key of the branch, or None. events: [(event, stage, extra)]. Returns the reason of
    the first failure, or None."""
    command = _command(root)
    if not command:
        return None
    state, first = {"run_id": run_id, "key": key}, None
    for event, stage, extra in events:
        reason = run(root, command, line(state, event, stage, utc(), extra))
        first = first or (reason and "%s: %s" % (event, reason))
    return first


def flush(root, state):
    """Send each time event of the state that is not sent yet. At each save of the state."""
    command = _command(root)
    if not command:
        return
    times = state.get("times") or []
    sent = state.get("events_sent", 0)
    for t in times[sent:]:
        found = of_time(state, t)
        if found:
            _send(root, state, command, found[0], found[1], utc(t.get("epoch")), found[2])
    state["events_sent"] = len(times)


def end(root, state, how):
    """run_end: at Finish (how: finished), at abandon (how: abandoned) or at handoff (how: handed-off). The state is not saved after it."""
    command = _command(root)
    if command:
        flush(root, state)
        _send(root, state, command, "run_end", state.get("stage"), utc(), {"end": how})


def report_line(state):
    """The one warning line of report.md when the events command failed, or None."""
    fails = state.get("event_failures")
    if not fails or not fails.get("count"):
        return None
    return ("Warning: the events command failed %d time%s (the first: %s). The run did not stop; the events of "
            "these times are lost. Check events.command." % (fails["count"], "" if fails["count"] == 1 else "s",
                                                            fails["first"]))
