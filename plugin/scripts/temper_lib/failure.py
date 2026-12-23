"""A failed step of Build, of lite or of the bug run: the one rule for all three routes.

One repair by rule, then the question build-failed. No repair by rule for an agent that stopped and changed no
file. The repair note says what to do for the kind of failure. Each route gives only its own options and its next
step."""

from temper_lib import baseline, repo, store, terminal

CHANGED = "an acceptance test changed"
KINDS = ("changed", "no-red", "red-passed", "other")  # the kind of a failure: a field, never read from its text
REPAIR = ("Repair again", "One more start of the build agent with the failing output.")
STOP = ("Stop", "Save the run and stop. Nothing is removed.")
CHECK = ("Check again", "Change the files yourself first. Then Temper runs the same checks again. No agent starts.")
NO_RED_STEPS = ("Keep your test. Undo the code of your task for a moment (for example git stash push -- <the files "
                "of your code, not the test>), run task red: the test must fail on its assertion. Then restore your "
                "code (git stash pop) and run task green.")


def form(text):
    """Each line of a reason, with the digits removed: the times and counts of a run do not make it a new
    failure."""
    return [baseline.compare_form(line) for line in (text or "").splitlines()]


def record(root, state, unit, reason, **more):
    """The failure in the state. True when the rule gives one repair: the first failure of the unit, and the
    agent did not stop with no change."""
    f = state.get("failure") or {}
    if f.get("unit") != unit:
        f = {"unit": unit, "repairs": 0}
    stopped = state.get("stopped")
    idle = repo.dirty(root) == (state.get("attempt_tree") or {})
    f.update(dict(more, reason=reason, stopped=stopped,
                  same=f["repairs"] > 0 and form(f.get("reason")) == form(reason)))
    state["failure"], state["stopped"] = f, None
    return f["repairs"] == 0 and not (stopped and idle)


def note(reason, stopped=None, kind="other"):
    """The note for a repair. An agent that stopped gets its own reason back first. A changed acceptance test and
    a task with no red run need their own step, not a repair of the code."""
    first = reason.splitlines()[0]
    if stopped:
        return ("Your last attempt stopped: %s\nTemper found: %s\nIf you can go on within your files, do it, with "
                "the task commands of your prompt. If the reason is still true, run task stop again with it, and stop: "
                "Temper asks the person. Do not make a test weaker, and do not change an acceptance test."
                % (" ".join(stopped.split()), first))
    if kind == "changed":
        return ("Your last attempt failed: %s\nNo task changes an acceptance test. Undo your change to it, then make "
                "the code pass the test as it was. When the code cannot pass without a change to the test, run task "
                "stop with the reason, and stop: Temper asks the person, who can have the test written again."
                % reason)
    if kind == "no-red":
        return ("Your last attempt failed: %s\nYou ran no task red, so Temper has no proof that your test failed "
                "before your code. %s Do not make a test weaker, and do not change an acceptance test."
                % (first, NO_RED_STEPS))
    return ("Your last attempt failed: %s\nRepair the code. Do not make a test weaker, and do not change an "
            "acceptance test." % reason)


def repair(state, why, stage, group=None):
    """One more start of the agent: the count, the line of the repair, and the note."""
    f = state["failure"]
    f["repairs"] += 1
    first = f["reason"].splitlines()[0]
    state.setdefault("repairs", []).append({"unit": f["unit"], "group": group, "why": why, "reason": first})
    store.stamp(state, "repair", stage=stage.split(" · ")[0].lower(), why=why, unit=f["unit"],
                group=group)  # an event of the events command: the plain stage, the unit and the group as fields
    state["show_next"].append("Temper · %s · %s failed: %s · %s" % (
        stage, f["unit"], first, "one repair by rule" if why == "by rule" else "repair %d (your answer)" % f["repairs"]))
    state["agent_note"] = note(f["reason"], f.get("stopped"), f.get("kind", "other"))


def head(f, who, why=None):
    """The first line of build-failed, for a failure with no repair by rule (why) or after the repairs."""
    if f["repairs"] == 0:
        return "%s failed. %s, so there is no repair by rule:" % (who, why or "The agent stopped and changed no file")
    return "%s failed again after %s%s:" % (
        who, "one repair" if f["repairs"] == 1 else "%d repairs" % f["repairs"],
        ", with the same failure as before the last repair" if f.get("same") else "")


def ask(f, first, options, change_label="Change the plan"):
    """The question build-failed: the head, the reason, the reason of the agent, and the exit for a changed
    acceptance test (change_label: Write the test again)."""
    lines = f["reason"].splitlines() + ["The agent: %s" % line for line in (f.get("stopped") or "").splitlines()
                                        if line.strip()]
    if f.get("kind") == "changed":
        lines.append("What to do: when the acceptance test is wrong, choose %s: the acceptance agent "
                     "writes it again at once. When the code is wrong, choose Repair again: the agent puts the test back "
                     "and repairs the code." % change_label)
    elif f.get("agent_reason"):
        lines.append("What to do: the build agent says that the test is wrong (its reason is above). When you agree, "
                     "choose %s: Temper gives its reason to the acceptance agent at once. When the code is "
                     "wrong, choose Repair again." % change_label)
    elif f.get("acceptance") and f.get("kind") != "red-passed":
        lines.append("What to do: read the output of the test. When the code is wrong, choose Repair again. When the "
                     "test is wrong (it asks for more than the intent, or it calls a name that the code does not "
                     "have), choose %s: the acceptance agent writes it again at once." % change_label)
    return terminal.ask("build-failed", "\n".join([first] + ["  " + line for line in lines]), options)
