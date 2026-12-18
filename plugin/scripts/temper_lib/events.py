"""The events command (config key events.command): one JSON line on stdin for each event of a run.

The events: run_start, stage_start, stage_end, question, answer, repair, run_end. The line (format 1) holds the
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
import shlex
import subprocess
import time

FORMAT = 1
LIMIT = 5  # seconds
STAGES = ("intent", "plan", "build", "review", "check", "finish", "rca", "fix")
NAMES = ("run_start", "stage_start", "stage_end", "question", "answer", "repair", "run_end")


def utc(epoch=None):
    """The time of an event: UTC, ISO 8601."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch if epoch is not None else time.time()))


def line(state, event, stage, at, extra=None):
    """The JSON line of one event, format 1."""
    from temper_lib import store
    body = {"format": FORMAT, "event": event, "stage": stage, "run": store.run_id(state),
            "ticket": state.get("key") or None, "time": at, "temper": store.version()}
    body.update(extra or {})
    return json.dumps(body, sort_keys=True)


def of_time(state, t):
    """(event, stage, extra) of one time event of state.json, or None when it is not an event of the list."""
    name, stage = t.get("event") or "", t.get("stage") or state.get("stage")  # the stage at the stamp
    if name == "start":
        return "run_start", stage, {}
    if name == "repair":
        return "repair", stage, {}
    if name == "asked":
        return "question", stage, {"question": t.get("id")}
    if name in ("answer", "stopped"):
        return "answer", stage, {"question": t.get("id"), "option": t.get("option") or
                                 ("stop" if name == "stopped" else None)}
    for end, event in (("-start", "stage_start"), ("-done", "stage_end")):
        if name.endswith(end) and name[:-len(end)] in STAGES:
            return event, name[:-len(end)], {}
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
    """run_end: at Finish (how: finished) or at abandon (how: abandoned). The state is not saved after it."""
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
