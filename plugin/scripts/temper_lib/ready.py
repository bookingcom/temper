"""The list of "ready" of the Pipeline stage: the items that the facts of the host decide.

Each item is pass, fail, not measured or not applicable (item 10 also accepted), with one line that says why. Only the CLI judges: a
fact that the host did not give is "not measured", and that never passes.
"""
from temper_lib import hostread

PASS, FAIL, NOT_MEASURED, NOT_APPLICABLE = "pass", "fail", "not measured", "not applicable"
ACCEPTED = "accepted"  # item 10 only: a check command that the person accepted for the request; never a pass
GOOD = (PASS, NOT_APPLICABLE, ACCEPTED)  # the states that count as ready
HOST_ITEMS = (1, 2, 3, 4, 5, 6, 8, 11)
NAMES = {1: "The request is open", 2: "The request is not a draft", 3: "Each required check is green",
         4: "No required check waits, is cancelled, is skipped or is missing", 5: "No conflict with the base",
         6: "No update from the base is necessary", 7: "No blocking finding of Temper is open",
         8: "No comment thread is open", 9: "The description holds the run id of Temper",
         10: "The check commands pass on the head commit", 11: "The newest overview of each review bot is for the head",
         12: "The quality gate passes"}
# What each item is about, in plain words for the screen: the person never sees an item number there.
TOPICS = {1: "The request", 2: "Draft", 3: "The checks of the request on the host",
          4: "Checks of the request that did not end", 5: "Conflicts with the base", 6: "Update from the base",
          7: "The findings of Temper", 8: "Comment threads", 9: "The description of the request",
          10: "Your check commands on this computer", 11: "The review bots", 12: "The code quality check"}
NO_FACT = "the host did not give this fact"
NO_CHECKS = ("Temper could not read the checks from the host (no answer, or the login ended). Run gh auth status or "
             "glab auth status, then /temper:temper pipeline again")
STOPPED = {hostread.PENDING: "waits", hostread.CANCEL: "was cancelled", hostread.SKIP: "was skipped",
           hostread.MANUAL: "waits for a person to start it"}


def is_bot(entry, names=()):
    """A bot: the mark of the host on the author, or a name of the config list pipeline.bot-authors."""
    return bool(entry.get("bot")) or entry.get("author") in names


def overviews(facts, names=()):
    """The newest comment of each bot that is not on a line of the change: {author: comment}."""
    newest = {}
    for c in facts.get("comments") or []:
        if is_bot(c, names) and (c["author"] not in newest or (c.get("at") or 0) >= (newest[c["author"]].get("at") or 0)):
            newest[c["author"]] = c
    return newest


def _truth(value, bad, good):
    if value is None:
        return NOT_MEASURED, NO_FACT
    return (FAIL, bad) if value else (PASS, good)


OVERVIEW_GRACE = 1200  # s after the head commit: a review bot that wrote no overview of the head by then does not block


def host_items(facts, head_at, names=(), now=None):
    """{number: (state, why)} for the items of HOST_ITEMS. facts is None with no program, no login or no
    request; head_at is None when this computer does not have the head commit. now: the time, for the grace of
    item 11 (a bot that reviews only some heads); None waits for the overview with no end."""
    if facts is None:
        return {n: (NOT_MEASURED, "no program of the host, no login, or no request of this branch") for n in HOST_ITEMS}
    out = {}
    state = facts.get("state")
    out[1] = (NOT_MEASURED, NO_FACT) if state is None else \
        (PASS, "open") if state == hostread.OPEN else (FAIL, "the request is %s" % state)
    out[2] = (FAIL, "the request is a draft") if facts.get("draft") else (PASS, "not a draft")
    checks = facts.get("checks")
    if checks is None:
        out[3] = out[4] = (NOT_MEASURED, NO_CHECKS)
    else:
        failed = [c["name"] for c in checks if c["state"] == hostread.FAIL]
        running = [c["name"] for c in checks if c["state"] == hostread.PENDING]
        out[3] = (FAIL, "failed: %s" % ", ".join(map(str, failed))) if failed else \
            (NOT_MEASURED, "still runs: %s" % ", ".join(map(str, running))) if running else \
            (PASS, "%d of %d" % (len([c for c in checks if c["state"] == hostread.PASS]), len(checks)))
        later = [c for c in checks if c["state"] == hostread.SKIP and c.get("after")]
        stopped = ["%s %s" % (c["name"], STOPPED[c["state"]]) for c in checks if c["state"] in STOPPED
                   and c not in later]
        after = list(dict.fromkeys(n for c in later for n in c["after"]))
        wait = "%s skipped because %s failed; they run after it passes" % (
            ", ".join(map(str, (c["name"] for c in later))), ", ".join(map(str, after))) if later else None
        out[4] = (FAIL, "; ".join(stopped + ([wait] if wait else []))) if stopped else \
            (NOT_MEASURED, wait) if wait else (PASS, "none")
    out[5] = _truth(facts.get("conflict"), "the branch has a conflict with %s" % facts.get("base"), "none")
    out[6] = _truth(facts.get("update"), "the host asks for an update from %s" % facts.get("base"), "none")
    threads = facts.get("threads")
    if threads is None:
        out[8] = (NOT_MEASURED, NO_FACT)
    else:
        left = [t for t in threads if not t["resolved"]]
        bots = len([t for t in left if is_bot(t, names)])
        out[8] = (FAIL, "%d open: %d of a person, %d of a bot" % (len(left), len(left) - bots, bots)) if left \
            else (PASS, "%d threads, none open" % len(threads))
    if facts.get("comments") is None:
        out[11] = (NOT_MEASURED, NO_FACT)
    else:
        found = overviews(facts, names)
        old = sorted(a for a, c in found.items() if head_at is not None and (c.get("at") is None or c["at"] < head_at))
        late = old and now is not None and now - head_at >= OVERVIEW_GRACE
        out[11] = (NOT_APPLICABLE, "no bot wrote an overview") if not found else \
            (NOT_MEASURED, "this computer does not have the head commit") if head_at is None else \
            (NOT_APPLICABLE, "%s wrote no overview of the head in %d min" % (
                ", ".join(map(str, old)), OVERVIEW_GRACE // 60)) if late else \
            (FAIL, "older than the head: %s" % ", ".join(map(str, old))) if old else \
            (PASS, "%d of the head" % len(found))
    return out


MERGE = "the host computes the merge state of the request"  # the condition of a wait for items 5 and 6


def waits(facts, items):
    """The condition to wait for, in one line, when only time can change the list; else None. A check that waits
    or a pipeline that runs, an overview that is older than the head, or no conflict and update fact yet while
    nothing fails (the host computes them after CI: the merge state of gh is UNKNOWN for a while)."""
    pending = [c["name"] for c in (facts or {}).get("checks") or [] if c["state"] == hostread.PENDING]
    if pending:
        return "the checks end: %s" % ", ".join(map(str, pending))
    if items.get(11, (None,))[0] == FAIL:
        return "the review bot reads the head commit"
    if any((facts or {}).get(k) is None for k in ("conflict", "update")) and \
            not any(s == FAIL for n, (s, _) in items.items() if n != 2):  # a draft waits too: Mark comes after
        return MERGE
    return None
