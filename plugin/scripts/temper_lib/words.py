"""The words of SPEC section 8: how start finds them, and the texts of status and report."""
import glob
import os
import time

from temper_lib import store, terminal

WORDS = ("status", "report", "init", "abandon")
STAGES = {"intent": "Intent", "plan": "Plan", "build": "Build", "review": "Review", "check": "Check",
          "finish": "Finish", "rca": "Root cause", "fix": "Fix"}


QUOTES = (('"', '"'), ("'", "'"), ("\u201c", "\u201d"))


def unquote(text):
    """The text with one pair of quotes around the whole of it removed (SPEC section 4)."""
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
    answer; a Stop does not end it (6.8)."""
    stamps = state.get("times", [])
    if not stamps:
        return 0, 0
    end = end if end is not None else time.time()
    waited = sum(e - b for b, e in store.waits(state, end))
    return max(end - stamps[0]["epoch"] - waited, 0), waited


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
