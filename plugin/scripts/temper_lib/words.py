"""The words of how start finds them, and the texts of status and report."""
import glob
import os
import time

from temper_lib import store, terminal

WORDS = ("status", "report", "init", "abandon")
STAGES = {"intent": "Intent", "plan": "Plan", "build": "Build", "review": "Review", "check": "Check",
          "finish": "Finish", "rca": "Root cause", "fix": "Fix"}


QUOTES = (('"', '"'), ("'", "'"), ("\u201c", "\u201d"))


def unquote(text):
    """The text with one pair of quotes around the whole of it removed."""
    text = text.strip()
    for left, right in QUOTES:
        inner = text[1:-1]
        if len(text) >= 2 and text[0] == left and text[-1] == right and left not in inner and right not in inner:
            return inner.strip()
    return text


def find(text, route="full"):
    """The word of a text, or None when the text is a request. `lite` counts when text follows it; in the bug run
    and in a lite start it is a word of the request."""
    parts = text.split()
    if len(parts) == 1 and parts[0] in WORDS:
        return parts[0]
    if parts == ["init", "--remove"]:
        return "init --remove"
    if len(parts) > 1 and parts[0] == "lite" and route == "full":
        return "lite"
    return None


def _stage(state):
    name = state.get("stage", "")
    try:
        return "%s (%d of %d)" % ((STAGES[name],) + terminal.stage_number(state, name))
    except (KeyError, ValueError):
        return name


def status(state, waits):
    lines = ["Temper · status · %s" % state["slug"],
             " Stage     %s" % _stage(state),
             " Waits     %s" % waits,
             " Last summary:",
             state.get("last_summary") or "No summary yet."]
    return "\n".join(lines)


def seconds(state, end=None):
    """(seconds worked, seconds waited), from the timestamps of state.json. A wait lasts from a question to its
    answer; a Stop does not end it."""
    stamps = state.get("times", [])
    if not stamps:
        return 0, 0
    end = end if end is not None else time.time()
    waited = sum(e - b for b, e in store.waits(state, end))
    return max(end - stamps[0]["epoch"] - waited, 0), waited


GAP = 1800  # seconds: a longer time with no step and no test run is named in the report


def _epoch(at):
    try:
        return time.mktime(time.strptime(at[:19], "%Y-%m-%dT%H:%M:%S"))
    except (TypeError, ValueError):
        return None


def gaps(state, records, end=None):
    """[(begin, end)] epochs of each time of more than GAP seconds with no time event of the run, no test run of
    the ledger (its begin and its end) and no wait for an answer: the computer slept, or an agent waited (a real
    run, 2026-12-16: 3 hours of sleep counted as time of Build). Times stay wall time; the report names the gap."""
    points = [t["epoch"] for t in state.get("times", [])]
    for r in records:
        e = _epoch(r.get("at"))
        if e is not None and r.get("run") == state.get("slug"):
            points += [e - (r.get("seconds") or 0), e]
    if not points:
        return []
    end = end if end is not None else time.time()
    points = sorted(p for p in points + [end] if p <= end)
    waits = store.waits(state, end)
    out = []
    for a, b in zip(points, points[1:]):
        if b - a > GAP and not any(wa <= a + 1 and b - 1 <= we for wa, we in waits):
            out.append((a, b))
    return out


def gap_line(state, records, end=None):
    """The line Gaps of the report, or None."""
    found = gaps(state, records, end)
    if not found:
        return None
    total = int(sum(b - a for a, b in found) // 60)
    spans = ", ".join("%s to %s" % (time.strftime("%H:%M", time.localtime(a)), time.strftime("%H:%M",
                                                                                            time.localtime(b)))
                      for a, b in found)
    return ("- Gaps: %d h %d min with no step and no test run (%s): the computer slept, or an agent waited. The "
            "time worked counts them." % (total // 60, total % 60, spans))


def times(state, end=None):
    """(minutes worked, minutes waited), from the timestamps of state.json."""
    worked, waited = seconds(state, end)
    return int(round(worked / 60.0)), int(round(waited / 60.0))


def report_so_far(state):
    worked, waited = times(state)
    lines = ["# Temper report: %s (so far)" % state["slug"], "",
             "- Request: %s" % state["request"].splitlines()[0],
             "- Route: %s" % state["route"],
             "- Stage: %s" % _stage(state),
             "- Branch: %s" % state.get("branch"),
             "- Time worked: %d min. Time waited: %d min." % (worked, waited), "",
             "## Answers of the person", ""]
    answers = state.get("answers") or []
    lines += ["- %s: %s" % (a["id"], a["answer"]) for a in answers] or ["None yet."]
    return "\n".join(lines)


def newest_report(root):
    found = glob.glob(os.path.join(store.temper_dir(root), "specs", "*", "report.md"))
    if not found:
        return "No run and no report."
    with open(max(found, key=os.path.getmtime), encoding="utf-8") as f:
        return f.read().rstrip("\n")
