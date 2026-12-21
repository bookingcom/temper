"""The Pipeline stage (SPEC section 20): one start reads the request of the branch, gives the list of "ready",
writes the state file, and stops in one state. It never waits and never runs again by itself.

The state file .temper/pipeline/<branch>.json stays after a run ends: it is not a file of store.RUN_FILES.
"""
import json
import os

from temper_lib import config, events, fix, hostread, pipefix, plan, ready, repo, store, terminal

READY, WAITING, NEEDS_HUMAN, BOUND = "ready", "waiting", "needs-human", "bound-reached"
STATES = (READY, WAITING, NEEDS_HUMAN, BOUND)
BOUND_SIGNATURE, BOUND_REQUEST = pipefix.BOUND_SIGNATURE, pipefix.BOUND_REQUEST
HEAD_ID = "pipeline-head"
LATER = "Temper does not compute this item yet"


def path(root, branch):
    return os.path.join(store.temper_dir(root), "pipeline", branch + ".json")


def load(root, branch):
    try:
        with open(path(root, branch), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(root, branch, data):
    store.write_file(path(root, branch), json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n")


def run_ids(root, base):
    """The ids of the trailer Temper-Run on the commits of the branch, in the order of git log."""
    out = repo.git(root, "log", "--format=%(trailers:key=Temper-Run,valueonly)", "origin/%s..HEAD" % base) \
        if base else None
    return [line.strip() for line in (out.stdout if out is not None and out.returncode == 0 else "").splitlines()
            if line.strip()]


def source_sha(root, base):
    """The commit that Temper delivered: the newest commit of the branch with the trailer Temper-Run, or None."""
    out = repo.git(root, "log", "--format=%H %(trailers:key=Temper-Run,valueonly)", "origin/%s..HEAD" % base) \
        if base else None
    for line in (out.stdout if out is not None and out.returncode == 0 else "").splitlines():
        parts = line.split()
        if len(parts) > 1:
            return parts[0]
    return None


def status(pstate, found, head, source):
    """success, failure or unknown, for the head that Temper delivered. unknown: the checks did not end, or the head
    of the request is not the commit that Temper delivered."""
    if source is not None and source != head:
        return "unknown"
    return "success" if pstate == READY else "failure" if found[3][0] == ready.FAIL else "unknown"


def run_slug(root, base):
    """The slug of the run of Temper that made this request, or None: the trailer Temper-Run on a commit of the
    branch, and a folder .temper/specs/<slug>/ with that run id in its state or report."""
    ids = set(run_ids(root, base))
    if not ids:
        return None
    specs = os.path.join(store.temper_dir(root), "specs")
    for slug in sorted(os.listdir(specs)) if os.path.isdir(specs) else []:
        for name in ("run.json", "report.md"):
            try:
                with open(os.path.join(specs, slug, name), encoding="utf-8") as f:
                    text = f.read()
            except OSError:
                continue
            if any(i in text for i in ids):
                return slug
    return None


def scope(root, base, slug):
    """(files, source): the files that a repair may change (SPEC 20.5). With a run of Temper: the files of the
    approved plan.md, or of rca.md for a bug run. With no run: the files that the request already changes, from git
    (the base on origin to the head). files is None when Temper cannot read them: then no repair is possible."""
    if slug is not None:
        spec = store.spec_dir(root, slug)
        for name, read in (("plan.md", lambda t: plan.files(plan.parse(t))), ("rca.md", fix.files)):
            try:
                with open(os.path.join(spec, name), encoding="utf-8") as f:
                    return read(f.read()), name
            except OSError:
                continue
        return None, "the run %s" % slug
    if not base:
        return None, "the request"
    out = repo.git(root, "diff", "--name-only", "--no-renames", "origin/%s...HEAD" % base)
    if out.returncode != 0:
        return None, "the request"
    return [line for line in out.stdout.splitlines() if line.strip()], "the request"


def outside(root, base, slug, paths):
    """The paths of a repair that are not in the scope, in order. With no scope that Temper can read, each path."""
    allowed, _ = scope(root, base, slug)
    return list(paths) if allowed is None else [p for p in paths if p not in allowed]


def bot_names(root):
    try:
        return tuple(config.load(root).get("pipeline.bot-authors") or ())
    except Exception:  # a config that does not load: no names, the mark of the host still counts
        return ()


def items(root, facts, slug, ids=(), ten=None):
    """{number: (state, why)} for the eleven items. ids: the run ids of the trailers of the branch. ten: item 10,
    from pipefix.item10."""
    out = ready.host_items(facts, hostread.head_time(root, (facts or {}).get("head")), bot_names(root))
    for n in (7, 9):
        out[n] = (ready.NOT_APPLICABLE, "no run of Temper made this request") if not ids else \
            (ready.NOT_MEASURED, "the files of the run %s are not on this computer" % ids[0]) if slug is None \
            else (ready.NOT_MEASURED, LATER)
    out[10] = ten or (ready.NOT_MEASURED, "Temper did not run the check commands")
    return out


def causes(facts, found, names=()):
    """What the person does next, one line for each cause of needs-human."""
    lines = []
    if found[3][0] == ready.FAIL and found[10][0] == ready.PASS:
        lines.append("A check fails on the host and each check command passes on this computer. Read the log of the "
                     "check on the host.")
    if found[5][0] == ready.FAIL:
        lines.append("Merge or rebase %s into the branch and end the conflict, then push." % facts.get("base"))
    people = [t for t in facts.get("threads") or [] if not t["resolved"] and not ready.is_bot(t, names)]
    if people:
        lines.append("Answer the %d open threads of a person on the host. Temper does not close them." % len(people))
    manual = [c["name"] for c in facts.get("checks") or [] if c["state"] == hostread.MANUAL]
    if manual:
        lines.append("Start the manual jobs on the host, or remove them from the pipeline: %s." % ", ".join(manual))
    others = [n for n, (s, _) in sorted(found.items())
              if s in (ready.FAIL, ready.NOT_MEASURED) and n != 2 and not (n == 5 and lines)]
    for n in others:
        if n == 8 and people and not [t for t in facts.get("threads") or [] if not t["resolved"]
                                      and ready.is_bot(t, names)]:
            continue
        if n == 11 or (n == 4 and manual):
            continue
        lines.append("Item %d, %s: %s." % (n, ready.NAMES[n], found[n][1]))
    if not lines and found[2][0] == ready.FAIL:
        lines.append("Each other item passes. Mark the request ready for review on the host.")
    return lines


def decide(facts, found, names=()):
    """(state, lines): the state of this start and what to do next, before a repair. The bound comes only with a
    repair (pipefix.begin): a request that is ready is ready, also after many attempts."""
    condition = ready.waits(facts, found)
    if condition:
        return WAITING, ["Waits until %s." % condition,
                         "Run /temper:temper pipeline again when %s." % condition]
    if all(s in (ready.PASS, ready.NOT_APPLICABLE) for n, (s, _) in found.items()):
        return READY, ["The request is ready for review. Temper does not merge it."]
    return NEEDS_HUMAN, causes(facts, found, names)


def summary(facts, found, state, lines, slug, ids=()):
    run = slug or ("%s: its files are not on this computer" % ids[0] if ids else "none: Temper did not make this request")
    rows = ["Temper · Pipeline · %s %s" % ("request" if facts else "no request", (facts or {}).get("url") or ""),
            " Run       %s" % run]
    rows += [" %2d %-14s %s: %s" % (n, s, ready.NAMES[n], why) for n, (s, why) in sorted(found.items())]
    rows.append(" State     %s" % state)
    rows += [" Next      " + lines[0]] + ["           " + line for line in lines[1:]]
    return "\n".join(rows)


def head_ask(old, new):
    return terminal.ask(HEAD_ID, terminal.question_text(
        "The head of the request changed with no commit of Temper since the last start: %s was %s.\nWhat to do: "
        "continue when the new commit is yours or of your team. The counters of the repairs stay." % (new[:12], old[:12])),
        [("Continue with the new head", "Temper reads the request again with the new head"),
         ("Stop", "Temper stops here. Run /temper:temper pipeline again to read it")])


def label(branch, slug):
    """The scope of the message of a repair commit: the slug of the run, else the ticket key, else the branch."""
    return slug or repo.ticket_key(branch) or branch.split("/")[-1]


def start(root, accept_head=False):
    """One start of the pipeline step: the action for the command."""
    state = store.load_state(root)
    if state is not None:
        return {"show": "Finish the run %s first." % state["slug"], "action": "done"}
    branch = repo.current_branch(root)
    if branch is None:
        return {"show": "No branch is checked out. Check out the branch of the request, then run "
                        "/temper:temper pipeline again.", "action": "done"}
    facts = hostread.facts(root, branch)
    if facts is None:
        return {"show": summary(None, items(root, None, None), NEEDS_HUMAN, [
            "Temper cannot read a request of %s. Install gh or glab and log in, or open a request for the branch, "
            "then run /temper:temper pipeline again." % branch], None), "action": "done"}
    if facts.get("state") in (hostread.CLOSED, hostread.MERGED):
        return {"show": "The request of %s is %s. Temper has nothing to do." % (branch, facts["state"]),
                "action": "done"}
    data = load(root, branch)
    slug, ids = run_slug(root, facts.get("base")), run_ids(root, facts.get("base"))
    if (data.get("repair") or {}).get("step") == "after":  # the fix agent is done
        act = pipefix.after_agent(root, data, scope(root, facts.get("base"), slug)[0], ids[0] if ids else None,
                                  label(branch, slug))
        return _close(root, branch, facts, data, act, None, slug, ids, [])
    old, new = data.get("head"), facts.get("head")
    if old and new and old != new and new not in (data.get("own_heads") or []) and not accept_head:
        data["asked"] = HEAD_ID
        data["new_head"] = new
        save(root, branch, data)
        warn = _events(root, branch, facts, [("stage_start", "pipeline", {}),
                                             ("question", "pipeline", {"question": HEAD_ID})])
        return {"show": warn or "", "action": "ask", "ask": head_ask(old, new)}
    names = bot_names(root)
    ten, rows = pipefix.item10(root, data, new)
    found = items(root, facts, slug, ids, ten)
    resumed = bool(data.get("continue"))  # the stage started at a question of the pipeline
    pstate, lines = decide(facts, found, names)
    data.update({"host": facts["tool"], "id": facts["id"], "url": facts.get("url"), "head": new,
                 "base": facts.get("base"), "slug": slug, "state": pstate, "attempts": data.get("attempts") or {},
                 "at": store.now(), "items": {str(n): [s, why] for n, (s, why) in sorted(found.items())}})
    for key in ("asked", "new_head", "continue"):
        data.pop(key, None)
    act = None
    if pstate == NEEDS_HUMAN and pipefix.at_head(root, new) is None:
        act = pipefix.begin(root, data, facts, found, rows, scope(root, facts.get("base"), slug)[0],
                            ids[0] if ids else None, label(branch, slug), names)
    if act is None:
        act = {"state": pstate, "lines": lines, "entry": None}
    elif not act["lines"] and not act.get("ask") and not act.get("agent"):
        act["lines"] = lines
    return _close(root, branch, facts, data, act, found, slug, ids,
                  [] if resumed else [("stage_start", "pipeline", {})])


def _close(root, branch, facts, data, act, found, slug, ids, sent):
    """Save the state file, send the events of this start, and give the action: a question, the fix agent, or
    the end of the start with stage_end."""
    pstate, entry = act["state"], act.get("entry")
    data["state"] = pstate
    save(root, branch, data)
    if entry is not None:
        sent.append(("repair", "pipeline", {"why": entry["kind"], "attempt": entry["attempt"],
                                            "check": entry["check"], "request": facts["id"]}))
    if found is None:  # after the fix agent: the list of the last start
        found = {int(n): tuple(v) for n, v in (data.get("items") or {}).items()} or items(root, facts, slug, ids)
    lines = act["lines"] or (["Answer the question below."] if act.get("ask") else
                             ["The fix agent repairs %s now (P%d)." % (entry["check"], entry["attempt"])]
                             if act.get("agent") else ["Run /temper:temper pipeline again."])
    if act.get("ask"):
        sent.append(("question", "pipeline", {"question": act["ask"]["id"]}))
    elif not act.get("agent"):
        source = source_sha(root, facts.get("base"))
        head = facts.get("head")
        sent.append(("stage_end", "pipeline", {
            "pipeline_state": pstate, "request": facts["id"], "head_sha": head, "source_sha": source,
            "pipeline_id": facts.get("pipeline"), "status": status(pstate, found, head, source)}))
    warn = _events(root, branch, facts, sent)
    show = "\n".join([summary(facts, found, pstate, lines, slug, ids)] + ([warn] if warn else []))
    if act.get("ask"):
        return {"show": show, "action": "ask", "ask": act["ask"]}
    if act.get("agent"):
        return {"show": show, "action": "agent", "agent": act["agent"]}
    return {"show": show, "action": "done"}


def _events(root, branch, facts, items):
    """Send the events of one start, with the run id of the request (None when no run of Temper made it) and the
    ticket key of the branch. Returns the warning line when the events command failed, else None: a failure never
    stops the step."""
    ids = run_ids(root, facts.get("base"))
    reason = events.direct(root, ids[0] if ids else None, items, repo.ticket_key(branch))
    return None if reason is None else ("Warning: the events command failed (%s). The step did not stop; the "
                                        "events of this start are lost. Check events.command." % reason)


QUESTIONS = (HEAD_ID, pipefix.PUSH_ID, pipefix.RESET_ID)


def answer(root, qid, number):
    """The answer to a question of the pipeline step, with no run active. Returns the line to print."""
    branch = repo.current_branch(root)
    data = load(root, branch) if branch else {}
    if qid not in QUESTIONS or data.get("asked") != qid:
        raise store.Stop("No question %s of the pipeline waits." % qid, 2)
    count = 3 if qid == pipefix.PUSH_ID else 2
    if number not in range(1, count + 1):
        raise store.Stop("Give an option from 1 to %d." % count, 2)
    data.pop("asked", None)
    sent, lines = [("answer", "pipeline", {"question": qid, "option": str(number)})], []
    if qid == HEAD_ID:
        if number == 1:
            data["head"], data["continue"] = data.pop("new_head", data.get("head")), True
        else:
            data.pop("new_head", None)
    elif qid == pipefix.RESET_ID:
        data.setdefault("log", []).append({"at": store.now(), "question": qid,
                                           "answer": "reset" if number == 1 else "stop"})
        if number == 1:
            data["attempts"], data["continue"] = {}, True
            lines.append("The counters of the repairs are 0 now.")
    else:
        data.setdefault("log", []).append({"at": store.now(), "question": qid,
                                           "answer": ("push", "keep", "stop")[number - 1]})
        sha = (data.get("repair") or {}).get("commit") or ""
        if number == 1:
            data["state"], line = pipefix.push(root, data)
        else:
            data["state"], line = NEEDS_HUMAN, ("The repair %s stays on this computer. Push it yourself, then run "
                                                "/temper:temper pipeline again." % sha[:12])
        data.pop("repair", None)
        lines.append(line)
        sent.append(("stage_end", "pipeline", {"pipeline_state": data["state"], "request": data.get("id"),
                                               "head_sha": sha or data.get("head")}))
    warn = _events(root, branch, {"base": data.get("base")}, sent)
    save(root, branch, data)
    return "\n".join(["Temper: the answer to %s is recorded." % qid] + lines + ([warn] if warn else []))


def agent_done(root, name):
    """agent-done with no run: the fix agent of a repair of the pipeline is done. Returns the line to print."""
    branch = repo.current_branch(root)
    data = load(root, branch) if branch else {}
    if name != "fix" or (data.get("repair") or {}).get("step") != "agent":
        raise store.Stop("No agent %s is running now." % name, 2)
    data["repair"]["step"] = "after"
    save(root, branch, data)
    return "Temper: the CLI checks the repair now."


def task(root, phase, ident, command):
    """`task red|green P<n>` with no run: the proof of a repair of a thread of a bot. Returns the exit code."""
    branch = repo.current_branch(root)
    data = load(root, branch) if branch else {}
    code, line = pipefix.task(root, data, phase, ident, command)
    save(root, branch, data)
    print(line)
    return code


def repairing(root):
    """True when the fix agent of a repair of the pipeline runs: agent-done goes to agent_done."""
    branch = repo.current_branch(root)
    return bool(branch and (load(root, branch).get("repair") or {}).get("step") == "agent")


def pending(root):
    """True when the next start goes on by itself: after the answer Continue or Reset, or after the fix agent."""
    branch = repo.current_branch(root)
    data = load(root, branch) if branch else {}
    return bool(data.get("continue") or (data.get("repair") or {}).get("step") == "after")
