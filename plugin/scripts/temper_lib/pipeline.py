"""The Pipeline stage (SPEC section 20): one start reads the request of the branch, gives the list of "ready",
writes the state file, and stops in one state. After Finish and push, or after a push of the stage, it waits for CI
with no question, for at most WATCH_TOTAL seconds.

The state file .temper/pipeline/<branch>.json stays after a run ends: it is not a file of store.RUN_FILES.
"""
import json
import os
import re
import time

from temper_lib import (config, events, packs, fix, host, hostread, pipefix, pipepropose, pipequality, pipeready, plan,
                         ready, repo, store,
                        terminal)

READY, WAITING, NEEDS_HUMAN, BOUND = "ready", "waiting", "needs-human", "bound-reached"
STATES = (READY, WAITING, NEEDS_HUMAN, BOUND)
WAIT_LINE = ("Temper waits for %s and reads it each %d s, then runs the Pipeline stage. Press Esc to stop: run "
             "/temper:temper pipeline later to go on.")


WAIT_FOR = {"ci": "CI of the request", "bot": "the review bot to read the head",
            "merge": "the host to compute the merge state"}


def wait_line(cause="ci"):
    """The line of a wait: what Temper waits for (cause ci, bot or merge)."""
    return WAIT_LINE % (WAIT_FOR.get(cause, WAIT_FOR["ci"]), WATCH_POLL)
WORKING = "working"  # only on the screen, while an agent of the stage works: the state file keeps the last state
BOUND_SIGNATURE, BOUND_REQUEST = pipefix.BOUND_SIGNATURE, pipefix.BOUND_REQUEST
HEAD_ID = "pipeline-head"
LATER = "Temper does not compute this item yet"
OLD_RUN = ("the run %s was made by Temper before 0.2.0, which writes no run.json: Temper cannot check this item, "
           "and it does not block")
AUTHOR_ID = "pipeline-author"
SHORT = {1: "open", 3: "CI green", 4: "no check waits", 5: "no conflict", 6: "base up to date",
         7: "no blocking finding", 8: "no open thread", 9: "description", 10: "check commands on the head",
         11: "overviews read", 12: "quality gate"}
QUOTE = 300  # the most characters of a thread in the output
WATCH_ID = "pipeline-watch"
WATCH_POLL, WATCH_CALL, WATCH_TOTAL, WATCH_SETTLE = 30, 480, 3600, 300  # s: one read of CI, one call (under the 10 min
# timeout of a command), the whole wait, and the time that a host can take to show the checks of a new head (a
# slow runner: 5 min, the owner, 2026-12-22)



def with_packs(root, agent):
    """The agent of the Pipeline stage with the project instructions (PRODUCT.md, DESIGN.md, docs/SECURITY.md, ...)
    and the packs whose stages hold `pipeline` (EP3), as the agents of a run."""
    found = packs.for_stage("pipeline", config.load(root)["packs"], config.pack_files(root))
    more = [line for line in (repo.instruction_line(root),) if line]
    if found:
        more.append("Read these packs, and obey their rules for the Pipeline stage: %s. %s" % (", ".join(found),
                                                                                          packs.ORDER))
    return dict(agent, prompt="\n".join([agent["prompt"]] + more)) if more else agent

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


def authors_path(root):
    return os.path.join(store.temper_dir(root), "pipeline", "authors.json")


def authors(root):
    """{"bots": [...], "people": [...]}: the answers of the person to pipeline-author, on this computer."""
    try:
        with open(authors_path(root), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    return {k: list(data.get(k) or []) for k in ("bots", "people")} if isinstance(data, dict) else \
        {"bots": [], "people": []}


def bot_names(root):
    """The bots: the config list pipeline.bot-authors and the answers of the person to pipeline-author."""
    try:
        names = tuple(config.load(root).get("pipeline.bot-authors") or ())
    except Exception:  # a config that does not load: no names, the mark of the host still counts
        names = ()
    return names + tuple(a for a in authors(root)["bots"] if a not in names)


def unknown_authors(root, facts, names):
    """The authors of open threads that are not a bot and that the person did not name a person, in order."""
    people, out = authors(root)["people"], []
    for t in (facts or {}).get("threads") or []:
        who = t.get("author")
        if not t["resolved"] and who and not ready.is_bot(t, names) and who not in people and who not in out:
            out.append(who)
    return out


def author_ask(who, facts):
    t = [x for x in facts.get("threads") or [] if x.get("author") == who and not x["resolved"]][0]
    return terminal.ask(AUTHOR_ID, terminal.question_text(
        "%s wrote an open thread %s, and pipeline.bot-authors does not name it.\nWhat to do: say if it is a review "
        "bot. Temper repairs the threads of a bot with a proof; it leaves the threads of a person to you." %
        (who, place(t) and "on " + place(t) or "on the request")),
        [("A review bot", "Temper adds %s to the bots of this computer. Add it to pipeline.bot-authors for your "
                          "team" % who),
         ("A person", "Temper leaves the threads of %s to you" % who)])


def place(t):
    return ("%s:%s" % (t["path"], t["line"]) if t.get("line") else t["path"]) if t.get("path") else ""


def open_threads(facts):
    return [t for t in (facts or {}).get("threads") or [] if not t["resolved"]]


def items(root, facts, slug, ids=(), ten=None, twelve=None):
    """{number: (state, why)} for the eleven items. ids: the run ids of the trailers of the branch. ten: item 10,
    from pipefix.item10."""
    out = ready.host_items(facts, hostread.head_time(root, (facts or {}).get("head")), bot_names(root), time.time())
    for n in (7, 9):
        out[n] = (ready.NOT_APPLICABLE, "no run of Temper made this request") if not ids else \
            (ready.NOT_APPLICABLE, OLD_RUN % ids[0]) if slug is None else (ready.NOT_MEASURED, LATER)
    if slug is not None and facts:
        out.update(run_items(root, facts, slug))
    out[10] = ten or (ready.NOT_MEASURED, "Temper did not run the check commands")
    out[12] = twelve or pipequality.item({}, config.load(root)["pipeline.quality-gate"], (facts or {}).get("head"))
    return out


def run_record(root, slug):
    """run.json of the run (finish.run_record), or None for a run before 0.2.0."""
    try:
        with open(os.path.join(store.spec_dir(root, slug), "run.json"), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) and data.get("run_id") else None
    except (OSError, ValueError):
        return None


def run_items(root, facts, slug):
    """Items 7 and 9 with a run of Temper: the open blocking findings of run.json, and the description that the
    host reads back. It must hold the run id, the mark of Temper: a template of the request or an edit of a person
    can change each other line."""
    record = run_record(root, slug)
    if record is None:
        why = OLD_RUN % slug
        return {7: (ready.NOT_APPLICABLE, why), 9: (ready.NOT_APPLICABLE, why)}
    blocking = record.get("blocking") or []
    out = {7: (ready.FAIL, "open blocking findings of the run: %s" % ", ".join("#%s" % n for n in blocking))
           if blocking else (ready.PASS, "no blocking finding is open")}
    back = host.read_back(root, facts.get("tool"), facts.get("branch") or repo.current_branch(root))
    if back is None:
        out[9] = (ready.NOT_MEASURED, "Temper could not read the description back")
    else:
        out[9] = (ready.FAIL, "the description does not hold the run id %s" % record["run_id"]) \
            if record["run_id"] not in back else (ready.PASS, "the run id")
    return out


def report_lines(data):
    """The section Pipeline of the report (SPEC 20.7): the list, each attempt with its files and commands, the
    answers of the person."""
    lines = ["## Pipeline", "", "- Request: %s" % data.get("url"), "- State: %s (%s)" % (data.get("state"),
                                                                                   data.get("at"))]
    lines += ["- Item %s, %s: %s, %s" % (n, ready.NAMES[int(n)], s, why) for n, (s, why) in
              sorted((data.get("items") or {}).items(), key=lambda kv: int(kv[0]))]
    for a in data.get("log") or []:
        if "answer" in a:
            lines.append("- %s: the answer to %s: %s" % (a["at"], a.get("question"), a["answer"]))
        else:
            lines.append("- %s: attempt %d, %s, %s: %s%s%s%s" % (
                a["at"], a["attempt"], a["kind"], a["signature"], a["result"],
                "; files %s" % ", ".join(a["files"]) if a.get("files") else "",
                "; commands %s" % " && ".join(a["commands"]) if a.get("commands") else "",
                "; commit %s" % a["commit"][:12] if a.get("commit") else ""))
    return lines


def write_report(root, branch, data):
    """The section Pipeline in report.md of the run, or in .temper/pipeline/<branch>.md with no run. The section is
    the last one of report.md: a new start replaces it."""
    body = "\n".join(report_lines(data)) + "\n"
    slug = data.get("slug")
    target = os.path.join(store.spec_dir(root, slug), "report.md") if slug else \
        os.path.join(store.temper_dir(root), "pipeline", branch + ".md")
    try:
        with open(target, encoding="utf-8") as f:
            old = f.read()
    except OSError:
        old = ""
    if slug:
        head = old.split("\n## Pipeline\n")[0].rstrip("\n")
        store.write_file(target, (head + "\n\n" if head else "") + body)
    else:
        store.write_file(target, "# Temper pipeline: %s\n\n%s" % (branch, body))


def item_line(n, why):
    """The line of Next for an item, in plain words (what it is about, then why)."""
    return "%s: %s." % (ready.TOPICS[n], why)


def causes(facts, found, names=(), numbers=None):
    """What the person does next, one line for each cause of needs-human. numbers: a dict that gets {number: line}
    for each item with its own line here, so the summary shows each item once."""
    lines = []
    if found[3][0] == ready.FAIL and found[10][0] == ready.PASS:
        lines.append("A check fails on the host and each check command passes on this computer. Read the log of the "
                     "check on the host.")
    elif found[3][0] == ready.FAIL and found[10][0] == ready.ACCEPTED:
        lines.append("A check fails on the host, and you accepted the check commands that fail on this computer for "
                     "this request. Read the log of the check on the host.")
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
        lines.append(item_line(n, found[n][1]))
        if numbers is not None:
            numbers[n] = lines[-1]
    if not lines and found[2][0] == ready.FAIL:
        lines.append("Each other item passes, and the request is a draft. Run /temper:temper pipeline in the "
                     "checkout of its head: Temper asks to mark it ready.")
    return lines


def decide(facts, found, names=(), numbers=None):
    """(state, lines): the state of this start and what to do next, before a repair. The bound comes only with a
    repair (pipefix.begin): a request that is ready is ready, also after many attempts. numbers: see causes."""
    condition = ready.waits(facts, found)
    if condition:
        return WAITING, ["Waits until %s." % condition]
    if all(s in ready.GOOD for n, (s, _) in found.items()):
        return READY, ["The request is ready for review. Temper does not merge it."]
    return NEEDS_HUMAN, causes(facts, found, names, numbers)


def summary(facts, found, state, lines, slug, ids=(), names=(), details=None, covered=()):
    """The output of one start: the state and its cause first, each open thread with its text, what to do, then the
    items in short. The list of the 12 items is in the section Pipeline of the report (details). covered: the numbers
    of the items that Next already shows: Not known does not show them again."""
    run = slug or (ids[0] if ids else "none: Temper did not make this request")
    rows = ["━━ Temper · Pipeline · %s ━━" % state,
            " Request   %s" % ((facts or {}).get("url") or "no request"), " Run       %s" % run]
    for t in open_threads(facts):
        who = "%s (%s)" % (t.get("author") or "someone", "a bot" if ready.is_bot(t, names) else "a person")
        text = " ".join(plain(t.get("body")).split())
        text = text if len(text) <= QUOTE else text[:QUOTE].rsplit(" ", 1)[0] + " ..."
        rows += terminal.row("Thread", terminal.wrap("%s%s: \"%s\"" % (who, place(t) and " on " + place(t), text), 2))
    rows += terminal.row("Next", lines)
    passed = [SHORT[n] for n, (st, _) in sorted(found.items()) if st == ready.PASS and n in SHORT]
    if passed:
        rows += terminal.row("Passes", terminal.wrap(" · ".join(passed), 2))
    rows += terminal.row("Accepted", [p for n, (st, why) in sorted(found.items()) if st == ready.ACCEPTED
                                      for p in terminal.wrap("%s: %s" % (ready.TOPICS[n], why), 2)])
    if found.get(2, (None,))[0] == ready.FAIL:
        rows += terminal.row("Draft", terminal.wrap("Temper asks to mark it ready when nothing else blocks", 2))
    rows += terminal.row("Not known", [p for n, (st, why) in sorted(found.items()) if st == ready.NOT_MEASURED
                                       and n not in covered  # one item, one time (a real run, 2026-12-24)
                                       for p in terminal.wrap("%s: %s" % (ready.TOPICS[n], why), 2)])
    rows.append(" State     %s" % state)
    if details:
        rows.append(" Details   the items: %s" % details)
    return "\n".join(rows)


def plain(text):
    """The text of a thread with no markup: no HTML comment (the hidden tags of a review bot) and no HTML tag."""
    text = re.sub(r"<!--.*?-->", " ", text or "", flags=re.S)
    return re.sub(r"</?[A-Za-z][^>]*>", "", text)


def head_ask(old, new):
    return terminal.ask(HEAD_ID, terminal.question_text(
        "The head of the request changed with no commit of Temper since the last start: %s was %s.\nWhat to do: "
        "continue when the new commit is yours or of your team. The counters of the repairs stay." % (new[:12], old[:12])),
        [("Continue with the new head", "Temper reads the request again with the new head"),
         ("Stop", "Temper stops here. Run /temper:temper pipeline again to read it")])


def label(branch, slug):
    """The scope of the message of a repair commit: the ticket key, like each commit of the run, else the slug of
    the run, else the branch."""
    return repo.ticket_key(branch) or slug or branch.split("/")[-1]


def start(root, accept_head=False):
    """One start of the pipeline step: the action for the command."""
    state = store.load_state(root)
    if state is not None:
        return {"show": "Finish the run %s first." % state["slug"], "action": "done"}
    branch = repo.current_branch(root)
    if branch is None:
        return {"show": "No branch is checked out. Check out the branch of the request, then run "
                        "/temper:temper pipeline again.", "action": "done"}
    first = load(root, branch)
    if first.get("watch_offer"):  # after Finish and push, or the push of a repair: the wait, with no question
        first.pop("watch_offer")
        start = [] if first.get("continue") else [("stage_start", "pipeline", {})]
        first["watch"], first["continue"] = {"since": time.time(), "head": pipefix.local_head(root)}, True
        first["empty_head"] = first["watch"]["head"]  # this wait gives a new head the time to show its checks
        save(root, branch, first)
        warn = _events(root, branch, {"base": first.get("base")}, start)
        return {"show": "\n".join([wait_line()] + ([warn] if warn else [])), "action": "show"}
    if first.get("watch"):
        act = watch(root, branch, first)
        if act is not None:
            return act
    facts = hostread.facts(root, branch)
    if facts is None:
        return {"show": summary(None, items(root, None, None), NEEDS_HUMAN, [
            "Temper cannot read a request of %s. Install gh or glab and log in, or open a request for the branch, "
            "then run /temper:temper pipeline again." % branch], None), "action": "done"}
    if facts.get("state") in (hostread.CLOSED, hostread.MERGED):
        return {"show": "The request of %s is %s. Temper has nothing to do." % (branch, facts["state"]),
                "action": "done"}
    data = load(root, branch)
    drop_question(data)
    slug, ids = run_slug(root, facts.get("base")), run_ids(root, facts.get("base"))
    if (data.get("repair") or {}).get("step") == "after":  # the fix agent is done
        act = pipefix.after_agent(root, data, scope(root, facts.get("base"), slug)[0], ids[0] if ids else None,
                                  label(branch, slug))
        rest = pipepropose.left(data, facts, bot_names(root)) if not act.get("ask") else []
        if act["state"] == NEEDS_HUMAN and rest:  # a thread that the repair could not answer: offer a proposal
            data["asked"], data["asked_thread"] = pipepropose.THREAD_ID, rest[0]
            act = dict(act, ask=pipepropose.thread_ask(rest[0], ready.is_bot(rest[0], bot_names(root))))
        return _close(root, branch, facts, data, act, None, slug, ids, [])
    proposal = (data.get("proposal") or {}).get("step")
    if proposal in pipepropose.STEPS:  # a proposal for a thread (pipepropose)
        names = bot_names(root)
        data.update(host=facts["tool"], id=facts["id"])
        act = pipepropose.begin(root, branch, data, facts.get("url")) if proposal == "start" else \
            pipepropose.after(root, branch, data) if proposal == "after" else \
            pipepropose.do(root, branch, data, facts.get("url")) if proposal == "do" else \
            pipepropose.changed(root, branch, data, ids[0] if ids else None, label(branch, slug), names) \
            if proposal == "changed" else pipepropose.send(root, branch, data) if proposal == "reply" else \
            pipepropose.drop(data)
        return _close(root, branch, facts, data, act, None, slug, ids, [])
    note = None
    if data.get("overview_step") == "after":  # the review agent wrote overview.json
        found_overviews, note = pipeready.read(root, branch, data.pop("overview_wait", {}))
        data.setdefault("overviews", {}).update(found_overviews)
        data.pop("overview_step")
    if data.get("quality_step") == "after":  # the review agent wrote quality.json
        data["quality"], qnote = pipequality.read(root, branch, data.pop("quality_head", None) or facts.get("head"))
        data.pop("quality_step")
        note = "; ".join(x for x in (note, qnote) if x) or None
    data["base"] = facts.get("base")  # before each question: its answer sends its event with the run of the base
    ask = (data.get("gate") or {}).pop("ask", None)
    if ask:  # the answer Type the project key, or Back at it: the question of typed text, or pipeline-gate again
        return gate_question(root, branch, data, facts, ask == "key")
    old, new = data.get("head"), facts.get("head")
    if old and new and old != new and new not in (data.get("own_heads") or []) and not accept_head:
        data["asked"] = HEAD_ID
        data["new_head"] = new
        save(root, branch, data)
        warn = _events(root, branch, facts, [("stage_start", "pipeline", {}),
                                             ("question", "pipeline", {"question": HEAD_ID})])
        return {"show": warn or "", "action": "ask", "ask": head_ask(old, new)}
    names = bot_names(root)
    unknown = unknown_authors(root, facts, names)
    if unknown:  # a bot that the config does not name is not a person: the person says which
        data["asked"], data["author"] = AUTHOR_ID, unknown[0]
        save(root, branch, data)
        start = [] if data.get("continue") else [("stage_start", "pipeline", {})]  # the first event of the stage
        warn = _events(root, branch, facts, start + [("question", "pipeline", {"question": AUTHOR_ID})])
        return {"show": warn or "", "action": "ask", "ask": author_ask(unknown[0], facts)}
    ten, rows = pipefix.item10(root, data, new, facts)
    gate = config.load(root)["pipeline.quality-gate"] or (data.get("gate") or {}).get("value")
    found = items(root, facts, slug, ids, ten, pipequality.item(data, gate, new))
    left = [c["name"] for c in facts.get("checks") or [] if c["state"] == hostread.FAIL
            and c["name"] in (data.get("gate_left") or [])]
    if left and found[3][0] == ready.FAIL:  # the answer Leave it: the reason stays in the report
        found[3] = (ready.FAIL, "%s; you left %s: Temper reads no quality gate with no pipeline.quality-gate" % (
            found[3][1], ", ".join(left)))
    mine = data.get("gate") or {}  # the answer Yes of the question pipeline-gate, with no config value
    if (mine.get("value") == pipequality.AUTO and not config.load(root)["pipeline.quality-gate"]
            and (data.get("quality") or {}).get("gate") == "no-project" and not mine.get("link_asked")):
        mine["link_asked"] = True  # Temper found no project by itself: the person pastes the link of its page
        return gate_question(root, branch, data, facts, True, missing=True)
    resumed = bool(data.get("continue"))  # the stage started at a question of the pipeline
    covered = {}  # {number: line} of the items that Next shows
    no_check = facts.get("checks") == [] and data.get("empty_head") != new  # a new head can show its checks late
    if no_check:  # one wait of at most WATCH_SETTLE s for this head; with no check after it, the project has no CI
        data["empty_head"] = new
        found[3] = found[4] = (ready.NOT_MEASURED, "the host shows no check of this head yet")
        pstate, lines, covered = WAITING, ["Waits until the host shows the checks of the head."], {3: None, 4: None}
    else:
        pstate, lines = decide(facts, found, names, covered)
    if found[12][0] == ready.FAIL:  # what fails, and the first issues, in place of the line of the item
        lines = pipequality.lines(data) + [l for l in lines if l != covered.get(12)]
    data.update({"host": facts["tool"], "id": facts["id"], "url": facts.get("url"), "head": new,
                 "base": facts.get("base"), "pipeline": facts.get("pipeline"), "slug": slug, "state": pstate,
                 "attempts": data.get("attempts") or {},
                 "at": store.now(), "items": {str(n): [s, why] for n, (s, why) in sorted(found.items())}})
    for key in ("asked", "new_head", "continue"):
        data.pop(key, None)
    act, sent = None, [] if resumed else [("stage_start", "pipeline", {})]
    if pstate != WAITING and pipequality.needed(data, gate, new):  # CI ended: the review agent reads the gate
        data["quality_step"], data["quality_head"] = "agent", new
        return _close(root, branch, facts, data, {
            "state": pstate, "entry": None, "lines": ["The review agent reads the quality gate now."],
            "agent": {"name": "review", "prompt": pipequality.prompt(root, branch, facts.get("url"), facts.get("id"),
                                                                     gate, new)}}, found, slug, ids, sent)
    fresh = pipeready.unread(data, facts, names) if pipeready.near(found) else {}
    if fresh:  # SPEC 20.6: the review agent reads each new overview of a bot first
        data["overview_step"] = "agent"
        data["overview_wait"] = {a: {"id": c["id"]} for a, c in fresh.items()}
        return _close(root, branch, facts, data, {
            "state": pstate, "entry": None, "lines": ["The review agent reads the overview of %s now."
                                                      % ", ".join(sorted(fresh))],
            "agent": {"name": "review", "prompt": pipeready.prompt(root, branch, facts.get("url"), fresh)}},
            found, slug, ids, sent)
    notes = []
    if pstate == NEEDS_HUMAN:  # before a repair: the checkout, a check that fails only here, a quality job
        act, notes = before_repair(root, branch, data, facts, found, rows, lines, covered.get(10))
        if act is not None:  # its first line says why item 10 is not known
            covered[10] = None
    if act is None and pstate == NEEDS_HUMAN and pipefix.at_head(root, new) is None:
        job = (data.get("gate") or {}).get("job") or (left[0] if left else None)
        act = pipefix.begin(root, data, dict(facts, threads=(facts.get("threads") or []) + pipeready.threads(data) +
                                             pipequality.threads(data), gate_job=job,
                                             request_files=scope(root, facts.get("base"), None)[0]),
                            found, rows, scope(root, facts.get("base"), slug)[0], ids[0] if ids else None,
                            label(branch, slug), names)
        row = (data.get("repair") or {}).get("row") or {}
        if act and act.get("agent") and str(row.get("id") or "").startswith((pipeready.OVERVIEW, pipequality.ISSUE)):
            data.setdefault("tried", []).append(row["id"])
    if act is None and pstate == NEEDS_HUMAN:  # no repair: the failed job can be the job of a quality gate
        act = gate_act(root, data, facts, found, lines, gate)
    rest = pipepropose.left(data, facts, names) if act is None and pstate == NEEDS_HUMAN else []
    if rest:  # a thread that Temper cannot repair by rule: the person chooses a proposal
        data["asked"], data["asked_thread"] = pipepropose.THREAD_ID, rest[0]
        act = {"state": pstate, "lines": lines, "entry": None,
               "ask": pipepropose.thread_ask(rest[0], ready.is_bot(rest[0], names))}
    done = pipepropose.answered(data, facts, names) if act is None and pstate == NEEDS_HUMAN else []
    if done:  # Temper posted its reply and the thread is still open: the person says what comes next
        data["asked"], data["asked_thread"] = pipepropose.ANSWERED_ID, done[0]
        act = {"state": pstate, "lines": lines, "entry": None, "ask": pipepropose.answered_ask(done[0])}
    if act is None and pstate == NEEDS_HUMAN and pipeready.near(found) and facts.get("draft"):
        data["asked"] = pipeready.READY_ID
        act = {"state": pstate, "lines": [], "entry": None, "ask": pipeready.ask(data)}
    if pstate == WAITING:  # the total of the wait counts from the first wait, so the loop always ends
        data.setdefault("waiting_since", time.time())
    else:
        data.pop("waiting_since", None)
    if act is None and pstate == WAITING:  # only time changes the list: Temper waits (no dead end, no question)
        cause = "ci" if no_check or any(c.get("state") == hostread.PENDING for c in facts.get("checks") or []) else \
            "bot" if found[11][0] == ready.FAIL else "merge"
        data["watch"], data["continue"] = {"since": data["waiting_since"], "cause": cause}, True
        act = {"state": pstate, "lines": lines + [wait_line(cause)], "entry": None, "again": True}
    if act is None:
        act = {"state": pstate, "lines": lines + (pipeready.concern_lines(data) if pstate == READY else []),
               "entry": None}
    elif not act["lines"] and not act.get("ask") and not act.get("agent"):
        act["lines"] = lines
    notes = (["Note: %s. Read the overview on the host." % note] if note else []) + notes
    return _close(root, branch, facts, data, act, found, slug, ids, sent, notes, covered)


def before_repair(root, branch, data, facts, found, rows, lines, ten):
    """(the action of a question before a repair, or None; the lines to add). The checkout must be at the head of the
    request with no change (pipeline-dirty, pipeline-checkout), and a check command that fails only on this computer
    starts no fix agent (pipeline-local). ten: the line of item 10 in lines, or None: the line of the question says
    it in its place."""
    head, rest = facts.get("head"), [l for l in lines if l != ten]
    problem = pipefix.head_problem(root, head)
    if problem and problem[0] == "dirty":
        data["asked"], data["dirty_paths"] = pipefix.DIRTY_ID, problem[1]
        return {"state": NEEDS_HUMAN, "entry": None, "lines": [pipefix.dirty_line(problem[1])] + rest,
                "ask": pipefix.dirty_ask(root, problem[1])}, []
    if problem:
        data["asked"], data["checkout"] = pipefix.CHECKOUT_ID, {"kind": problem[0], "head": head}
        return {"state": NEEDS_HUMAN, "entry": None,
                "lines": [pipefix.checkout_line(problem[0], problem[1], head, branch)] + rest,
                "ask": pipefix.checkout_ask(problem[0], problem[1], head, branch)}, []
    first, notes = pipefix.local_only(root, rows, facts, scope(root, facts.get("base"), None)[0], data)
    if first:
        row, line = first
        data["asked"], data["local"] = pipefix.LOCAL_ID, {"name": row["name"], "command": row["command"],
                                                          "why": line}
        return {"state": NEEDS_HUMAN, "entry": None, "lines": [line] + rest, "ask": pipefix.local_ask(row, line)}, []
    return None, notes


def gate_act(root, data, facts, found, lines, gate):
    """The question pipeline-gate when no repair could start: one failed job, no check command of this computer
    with its name, and no pipeline.quality-gate. Else None."""
    job = pipequality.candidate(facts, found, gate, [n for n, _ in pipefix.commands(root)], data.get("gate_left") or [])
    if not job:
        return None
    data["asked"], data["gate"] = pipequality.GATE_ID, {"job": job}
    return {"state": NEEDS_HUMAN, "entry": None, "lines": lines, "ask": pipequality.gate_ask(job)}


def gate_question(root, branch, data, facts, key, missing=False):
    """Ask pipeline-gate, or the question of typed text pipeline-gate-key (missing: Temper found no project)."""
    job = (data.get("gate") or {}).get("job")
    data["asked"] = pipequality.KEY_ID if key else pipequality.GATE_ID
    save(root, branch, data)
    warn = _events(root, branch, facts, [("question", "pipeline", {"question": data["asked"]})])
    return {"show": warn or "", "action": "ask",
            "ask": pipequality.key_ask(job, missing=missing) if key else pipequality.gate_ask(job)}


# The payload of each question: a question with no answer takes it away (drop_question)
PAYLOAD = {HEAD_ID: ("new_head",), AUTHOR_ID: ("author",), pipefix.PUSH_ID: ("after_push",),
           pipepropose.THREAD_ID: ("asked_thread",), pipepropose.ANSWERED_ID: ("asked_thread",),
           pipefix.DIRTY_ID: ("dirty_paths",), pipefix.CHECKOUT_ID: ("checkout",), pipefix.LOCAL_ID: ("local",)}


def drop_question(data):
    """A start while a question waits: the person left it with no answer. The question and its payload go, so no
    later answer uses them (an old reply of a proposal went out with a later push). The start asks again what is
    still true for the head."""
    qid = data.pop("asked", None)
    for key in PAYLOAD.get(qid, ()):
        data.pop(key, None)
    if qid == pipefix.PUSH_ID and (data.get("repair") or {}).get("step") == "push":
        data.pop("repair")  # the commit stays: the next start sees a checkout ahead of the request
    if qid == pipepropose.DECIDE_ID and (data.get("proposal") or {}).get("step") == "asked":
        data.pop("proposal")
    if qid in (pipequality.GATE_ID, pipequality.KEY_ID) and data.get("gate"):
        for key in ("ask", "link_asked"):
            data["gate"].pop(key, None)
        if "value" not in data["gate"]:
            data.pop("gate")


def _close(root, branch, facts, data, act, found, slug, ids, sent, notes=(), covered=()):
    """Save the state file, send the events of this start, and give the action: a question, the fix agent, or
    the end of the start with stage_end. notes: lines after the lines of the action; covered: see summary."""
    pstate, entry = act["state"], act.get("entry")
    data["state"] = pstate
    save(root, branch, data)
    write_report(root, branch, data)
    if entry is not None:
        sent.append(("repair", "pipeline", {"why": entry["kind"], "attempt": entry["attempt"],
                                            "check": entry["check"], "request": facts["id"]}))
    if found is None:  # after the fix agent: the list of the last start
        found = {int(n): tuple(v) for n, v in (data.get("items") or {}).items()} or items(root, facts, slug, ids)
    lines = act["lines"] or (["Answer the question below."] if act.get("ask") else
                             ["The fix agent repairs %s now (P%d)." % (entry["check"], entry["attempt"])]
                             if act.get("agent") else ["Run /temper:temper pipeline again."])
    lines = lines + list(notes)
    if act.get("ask"):
        sent.append(("question", "pipeline", {"question": act["ask"]["id"]}))
    elif not act.get("agent") and not act.get("again"):
        source = source_sha(root, facts.get("base"))
        head = facts.get("head")
        sent.append(("stage_end", "pipeline", {
            "pipeline_state": pstate, "request": facts["id"], "head_sha": head, "source_sha": source,
            "pipeline_id": facts.get("pipeline"), "status": status(pstate, found, head, source)}))
    warn = _events(root, branch, facts, sent)
    details = os.path.relpath(os.path.join(store.spec_dir(root, slug), "report.md") if slug else
                              os.path.join(store.temper_dir(root), "pipeline", branch + ".md"), root)
    shown = WORKING if act.get("agent") else pstate  # an agent works: the person waits for nothing
    show = "\n".join([summary(facts, found, shown, lines, slug, ids, bot_names(root), details, covered)] +
                     ([warn] if warn else []))
    if act.get("ask"):
        return {"show": show, "action": "ask", "ask": act["ask"]}
    if act.get("agent"):
        return {"show": show, "action": "agent", "agent": with_packs(root, act["agent"])}
    if act.get("again"):  # the wait for CI: the loop calls the command again
        return {"show": show, "action": "show"}
    return {"show": show, "action": "done"}


def _events(root, branch, facts, items):
    """Send the events of one start, with the run id of the request (None when no run of Temper made it) and the
    ticket key of the branch. Returns the warning line when the events command failed, else None: a failure never
    stops the step."""
    ids = run_ids(root, facts.get("base"))
    reason = events.direct(root, ids[0] if ids else None, items, repo.ticket_key(branch))
    return None if reason is None else ("Warning: the events command failed (%s). The step did not stop; the "
                                        "events of this start are lost. Check events.command." % reason)


QUESTIONS = (HEAD_ID, pipefix.PUSH_ID, pipefix.RESET_ID, pipeready.READY_ID, WATCH_ID, AUTHOR_ID,
             pipepropose.THREAD_ID, pipepropose.DECIDE_ID, pipepropose.ANSWERED_ID, pipefix.DIRTY_ID,
             pipefix.CHECKOUT_ID, pipefix.LOCAL_ID, pipequality.GATE_ID, pipequality.KEY_ID)
TYPED = (pipequality.KEY_ID,)  # the question that takes typed text: the link of the project, or its name


def answer(root, qid, number, text=None):
    """The answer to a question of the pipeline step, with no run active. Returns the line to print. text: the typed
    text of a question of TYPED (a number is then None)."""
    branch = repo.current_branch(root)
    data = load(root, branch) if branch else {}
    if qid not in QUESTIONS or data.get("asked") != qid:
        raise store.Stop("No question %s of the pipeline waits." % qid, 2)
    if text is not None and qid not in TYPED:
        raise store.Stop("Give one option number.", 2)
    if text is None and qid == pipequality.KEY_ID:
        raise store.Stop("Type the project key.", 2)
    count = 3 if qid in (pipefix.PUSH_ID, pipeready.READY_ID, pipepropose.ANSWERED_ID, pipefix.DIRTY_ID,
                         pipefix.LOCAL_ID, pipequality.GATE_ID) else \
        len((data.get("proposal") or {}).get("options") or [1, 2]) if qid == pipepropose.DECIDE_ID else 2
    if text is None and number not in range(1, count + 1):
        raise store.Stop("Give an option from 1 to %d." % count, 2)
    if text is not None and text.strip().lower() != "back":  # a link of the page, or the name of the project
        text, why = pipequality.from_link(text)
        why = why or pipequality.form_problem(text)
        if why:
            raise store.Stop("Temper: %s. The question waits." % why, 2)
    data.pop("asked", None)
    sent, lines = [("answer", "pipeline", {"question": qid, "option": "typed" if text is not None else str(number)})], []
    if qid in (pipefix.DIRTY_ID, pipefix.CHECKOUT_ID, pipefix.LOCAL_ID, pipequality.GATE_ID) + TYPED:
        lines = _before_answer(root, branch, data, qid, number, text)
        if data.get("state_end"):  # Stop: the stage ends with the state of the last start
            data.pop("state_end")
            sent.append(_answer_end(root, data, data.get("head")))
    elif qid == HEAD_ID:
        if number == 1:
            data["head"], data["continue"] = data.pop("new_head", data.get("head")), True
        else:
            data.pop("new_head", None)
    elif qid == pipepropose.THREAD_ID:
        t = data.pop("asked_thread", None) or {}
        data.setdefault("log", []).append({"at": store.now(), "question": qid, "answer": ("propose", "self")[number - 1]})
        if number == 2:
            data.setdefault("self_threads", []).append(t.get("id"))
            lines.append("The thread on %s is yours to answer." % pipepropose.where(t))
        else:
            data["proposal"], data["continue"] = {"step": "start", "thread": t}, True
    elif qid == pipepropose.ANSWERED_ID:
        t = data.pop("asked_thread", None) or {}
        data.setdefault("log", []).append({"at": store.now(), "question": qid,
                                           "answer": ("resolve", "change", "leave")[number - 1]})
        if number == 1:
            ok, last = host.resolve_thread(root, data.get("host"), data.get("id"), t.get("id"))
            lines.append("Temper resolved the thread on %s." % pipepropose.where(t) if ok else
                         "The host refused to resolve the thread (%s). Resolve it on the host." % last)
            data["continue"] = True
        elif number == 2:
            data["proposal"], data["continue"] = {"step": "start", "thread": t, "want": "change"}, True
        else:
            data.setdefault("left_open", []).append(t.get("id"))
            lines.append("The thread on %s stays open. Temper does not ask about it again." % pipepropose.where(t))
    elif qid == pipepropose.DECIDE_ID:
        chosen = pipepropose.choose(data, number)
        data.setdefault("log", []).append({"at": store.now(), "question": qid, "answer": chosen})
        data["continue"] = True
    elif qid == AUTHOR_ID:
        who, known = data.pop("author", None), authors(root)
        if who:
            known["bots" if number == 1 else "people"].append(who)
            store.write_file(authors_path(root), json.dumps(known, indent=1, sort_keys=True) + "\n")
            data.setdefault("log", []).append({"at": store.now(), "question": qid,
                                               "answer": ("bot", "person")[number - 1]})
            lines.append(("%s is a review bot on this computer. Add it to pipeline.bot-authors of "
                          ".claude/temper.config.yaml for your team." if number == 1 else
                          "%s is a person: Temper leaves the threads of %s to you.") % ((who,) * (1 if number == 1 else 2)))
        data["continue"] = True
    elif qid == WATCH_ID:  # a state file of an older version, which asked pipeline-watch
        data.pop("watch_offer", None)
        data.setdefault("log", []).append({"at": store.now(), "question": qid, "answer": ("wait", "end")[number - 1]})
        if number == 1:
            data["watch"] = {"since": time.time()}
            lines.append("Temper waits for CI of the request, then runs the Pipeline stage once.")
        else:
            lines.append("Run /temper:temper pipeline when CI of the request ends.")
            if data.get("state"):  # the stage ends here, with the state of the last start
                sent.append(_answer_end(root, data, data.get("head")))
    elif qid == pipefix.RESET_ID:
        data.setdefault("log", []).append({"at": store.now(), "question": qid,
                                           "answer": "reset" if number == 1 else "stop"})
        if number == 1:
            data["attempts"], data["continue"] = {}, True
            lines.append("The counters of the repairs are 0 now.")
    elif qid == pipeready.READY_ID:
        data.setdefault("log", []).append({"at": store.now(), "question": qid,
                                           "answer": ("mark", "keep", "stop")[number - 1]})
        data["state"], line = _mark(root, branch, data) if number == 1 else (
            NEEDS_HUMAN, "The request stays a draft. Run /temper:temper pipeline again when you want to mark it.")
        lines.append(line)
        sent.append(_answer_end(root, data, data.get("head")))
    else:
        data.setdefault("log", []).append({"at": store.now(), "question": qid,
                                           "answer": ("push", "keep", "stop")[number - 1]})
        sha = (data.get("repair") or {}).get("commit") or ""
        if number == 1:
            data["state"], line = pipefix.push(root, data)
            if data.get("after_push") and data["state"] == WAITING:  # the push succeeded
                lines += pipepropose.after_push(root, branch, data)
            if data["state"] == WAITING:  # the loop: the next start offers the wait for CI of the new head
                data["watch_offer"] = True
        if data.pop("after_push", None):  # Keep, Stop or a failed push: no later push posts this reply
            lines.append("Temper posted no reply and no description of the proposal. Post them yourself after the "
                         "push: they are in %s." % os.path.relpath(pipepropose.proposal_path(root, branch), root))
        if number != 1:
            data["state"], line = NEEDS_HUMAN, ("The repair %s stays on this computer. Push it yourself, then run "
                                                "/temper:temper pipeline again." % sha[:12])
        data.pop("repair", None)
        lines.append(line)
        sent.append(_answer_end(root, data, sha or data.get("head")))
    warn = _events(root, branch, {"base": data.get("base")}, sent)
    save(root, branch, data)
    write_report(root, branch, data)
    return "\n".join(["Temper: the answer to %s is recorded." % qid] + lines + ([warn] if warn else []))


def _before_answer(root, branch, data, qid, number, text):
    """The answers of the questions before a repair (before_repair). Returns the lines to print."""
    def log(answer):
        data.setdefault("log", []).append({"at": store.now(), "question": qid, "answer": answer})

    if number == (2 if qid == pipefix.CHECKOUT_ID else 3) and text is None and qid != pipequality.GATE_ID:  # Stop
        log("stop")
        for key in ("dirty_paths", "checkout", "local"):
            data.pop(key, None)
        data["state_end"] = True
        return ["Commit or stash them yourself, then run /temper:temper pipeline again." if qid == pipefix.DIRTY_ID
                else "Run /temper:temper pipeline again when you are ready."]
    if qid == pipefix.DIRTY_ID:
        paths = data.pop("dirty_paths", None) or []
        if number == 1:
            ok, last = pipefix.stash(root, paths)
            log("stash")
            data["continue"] = ok
            return ["Temper stashed %d files. git stash pop brings them back." % len(paths) if ok else
                    "git stash failed: %s. Stash or commit them yourself, then run /temper:temper pipeline again." % last]
        ids = run_ids(root, data.get("base"))
        log("commit and push")
        short, output = repo.commit(root, paths, pipefix.message(
            "chore(%s): the changes of the work tree" % label(branch, data.get("slug")), ids[0] if ids else None,
            "The person added them to the request in the Pipeline stage of Temper."))
        if short is None:
            return ["The commit failed: %s. Commit them yourself, then run /temper:temper pipeline again." % (
                ([x.strip() for x in output.splitlines() if x.strip()] or ["no output"])[-1])]
        return _push_line(root, branch, data, "the commit %s" % short)
    if qid == pipefix.CHECKOUT_ID:
        where = data.pop("checkout", None) or {}
        if where.get("kind") == "ahead":
            log("push")
            return _push_line(root, branch, data, "the commits of the checkout")
        if where.get("kind") in ("diverged", "no-head"):  # the person repaired it: Temper reads the request again
            log("read again")
            data["continue"] = True
            return ["Temper reads the request again."]
        ok, last = pipefix.to_head(root, branch, where.get("head") or data.get("head"))
        log("update")
        data["continue"] = ok
        return ["The checkout is at the head of the request now." if ok else
                "git could not update the checkout with no merge (%s). Run git pull origin %s, end any conflict, "
                "then run /temper:temper pipeline again." % (last, branch)]
    if qid == pipefix.LOCAL_ID:
        local = data.pop("local", None) or {}
        data["continue"] = True
        if number == 1:
            log("accept")
            data.setdefault("accepted", {})[local.get("name")] = {"head": data.get("head"),
                                                                  "why": local.get("why", "").rstrip(".")}
            return ["Temper counts %s as accepted for this head of the request, never as a pass: %s" % (
                local.get("name"), local.get("why"))]
        log("run again")
        row = pipefix.run(root, local.get("name"), local.get("command"))
        kept = data.get("checks") or {}
        kept["rows"] = [row if r["name"] == row["name"] else r for r in kept.get("rows") or []]
        return ["%s passes now." % row["name"] if row["exit"] == 0 else
                "%s fails again on this computer (exit %s)." % (row["name"], row["exit"])]
    gate = data.get("gate") or {}
    job, value = gate.get("job"), text.strip() if text is not None else None
    data["continue"] = True
    if value and value.lower() == "back":  # the question before: pipeline-gate
        data["gate"] = dict(gate, ask="gate")
        return []
    if value or number == 1:
        log("auto" if not value else "key")
        data["gate"] = {"value": value or pipequality.AUTO, "job": job}
        data.pop("quality", None)  # the gate of this head is read again, with the new value
        return ["Temper reads the quality gate of %s for this request now. %s" % (
            job, pipequality.keep_line(value or pipequality.AUTO))]
    if number == 2:
        log("type the key")
        data["gate"] = dict(gate, ask="key")
        return []
    log("leave")
    data.pop("gate", None)
    data.setdefault("gate_left", []).append(job)
    return ["The check %s stays failed, and Temper does not read its problems. Temper goes on with the other "
            "things." % job]


def _push_line(root, branch, data, what):
    """Push the branch after the answer of the person, then wait for CI of the new head. Returns the lines."""
    sha = pipefix.local_head(root)
    data.setdefault("own_heads", []).append(sha)  # the new head is not a change of the head outside Temper
    ok, output = repo.push(root, branch)
    if not ok:
        return ["The push of %s failed: %s. Push it yourself, then run /temper:temper pipeline again." % (
            what, ([x.strip() for x in output.splitlines() if x.strip()] or ["no output"])[-1])]
    data["watch_offer"] = True
    return ["Temper pushed %s (%s). Temper waits for CI of the new head." % (what, sha[:12])]


def _answer_end(root, data, head):
    """The stage_end of an answer, with the fields of the stage_end of a start."""
    found = {int(n): tuple(v) for n, v in (data.get("items") or {}).items()}
    found.setdefault(3, (None, None))
    source = source_sha(root, data.get("base"))
    return ("stage_end", "pipeline", {
        "pipeline_state": data["state"], "request": data.get("id"), "head_sha": head, "source_sha": source,
        "pipeline_id": data.get("pipeline"), "status": status(data["state"], found, head, source)})


def _mark(root, branch, data):
    """The answer Mark the request ready: the program of the host marks it, then Temper reads the draft field
    back. Returns (state, line)."""
    ok, last = host.mark_ready(root, data.get("host"), data.get("id"))
    facts = hostread.facts(root, branch) if ok else None
    if not ok or facts is None or facts.get("draft") is not False:
        return NEEDS_HUMAN, ("Temper could not mark the request ready (%s). Mark it on the host." % (
            last if not ok else "the host still says draft"))
    items = data.get("items") or {}
    items["2"] = [ready.PASS, "not a draft"]
    data["items"] = items
    return READY, "The request is ready for review. Temper does not merge it."


def agent_done(root, name):
    """agent-done with no run: the fix agent of a repair, or the review agent of an overview, is done. Returns the
    line to print."""
    branch = repo.current_branch(root)
    data = load(root, branch) if branch else {}
    step = (data.get("proposal") or {}).get("step")
    if (step, name) in (("agent", "review"), ("change-agent", "fix")):
        data["proposal"]["step"] = "after" if step == "agent" else "changed"
        save(root, branch, data)
        return "Temper: the CLI shows the proposal now."
    if name == "review" and data.get("quality_step") == "agent":
        data["quality_step"] = "after"
        save(root, branch, data)
        return "Temper: the CLI reads the quality gate now."
    if name == "review" and data.get("overview_step") == "agent":
        data["overview_step"] = "after"
        save(root, branch, data)
        return "Temper: the CLI reads the overview now."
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
    """True when an agent of the pipeline runs (the fix agent of a repair, or the review agent of an overview):
    agent-done goes to agent_done."""
    branch = repo.current_branch(root)
    data = load(root, branch) if branch else {}
    return bool(branch and ((data.get("repair") or {}).get("step") == "agent" or data.get("overview_step") == "agent"
                            or data.get("quality_step") == "agent"
                            or (data.get("proposal") or {}).get("step") in pipepropose.AGENT_STEPS))


def pending(root):
    """True when the next start goes on by itself: after the answer Continue or Reset, or after the fix agent."""
    branch = repo.current_branch(root)
    data = load(root, branch) if branch else {}
    return bool(data.get("continue") or (data.get("repair") or {}).get("step") == "after"
                or data.get("overview_step") == "after" or data.get("quality_step") == "after"
                or data.get("watch_offer") or data.get("watch")
                or (data.get("proposal") or {}).get("step") in pipepropose.STEPS)


# The wait for CI after Finish and push: no question, Esc stops it (the owner, 2026-12-22)
def offer(root, branch, base=None):
    """After Finish and push with gh or glab: the next start waits for CI with no question. base: the base branch
    of the run, so the events have the run id of the trailers."""
    data = load(root, branch)
    data["watch_offer"] = True
    if base and not data.get("base"):
        data["base"] = base
    save(root, branch, data)


def _running(facts, waited):
    """The names of the checks that still run; True when the host shows no check yet (a new head); a false value
    when CI ended or Temper cannot read it."""
    checks = (facts or {}).get("checks")
    if checks is None:
        return None
    if not checks:
        return waited < WATCH_SETTLE
    return [c["name"] for c in checks if c.get("state") == hostread.PENDING]


def watch(root, branch, data, clock=time.time, sleep=time.sleep):
    """One call of the wait: Temper reads CI each WATCH_POLL s for up to WATCH_CALL s. None when CI ended: the start
    goes on and gives the list of ready. Else the action: show (the loop calls next again), or done after
    WATCH_TOTAL s."""
    since, stop = data["watch"].setdefault("since", clock()), clock() + WATCH_CALL
    cause = data["watch"].get("cause")
    if cause in ("bot", "merge"):  # CI ended, a review bot or the merge state is late: one poll, then a start
        if clock() - since < WATCH_TOTAL:
            sleep(WATCH_POLL)
            data.pop("watch", None)
            save(root, branch, data)
            return None
        data.pop("watch", None)
        data.pop("waiting_since", None)
        save(root, branch, data)
        return {"show": "Temper · Pipeline · %s after %d min.\nRun /temper:temper pipeline later to go on." % (
            "the review bot did not read the head" if cause == "bot" else "the host did not compute the merge "
            "state", int((clock() - since) // 60)), "action": "done"}
    while True:
        facts = hostread.facts(root, branch)
        if facts is not None:
            data["watch"]["read"] = True
        # a failed read after a good one: read again; a host that never answers ends the wait at once. The host
        # shows an older head than the push for a while: its checks are not the checks of the push
        pushed = data["watch"].get("head")
        left = (["no answer of the host"] if data["watch"].get("read") else None) if facts is None else \
            ["the pushed commit %s" % pushed[:12]] if pushed and facts.get("head") != pushed else \
            _running(facts, clock() - since)
        if not left:
            data.pop("watch", None)
            save(root, branch, data)
            return None
        names = ", ".join(left[:3]) if isinstance(left, list) else "no check yet"
        minutes = int((clock() - since) // 60)
        if clock() - since >= WATCH_TOTAL:
            data.pop("watch", None)
            save(root, branch, data)
            return {"show": "Temper · Pipeline · CI still runs after %d min: %s.\nRun /temper:temper pipeline when "
                            "CI ends." % (minutes, names), "action": "done"}
        if clock() + WATCH_POLL > stop:
            return {"show": "Temper · Pipeline · waits for CI, %d min: %s. Temper reads it again." % (minutes, names),
                    "action": "show"}
        sleep(WATCH_POLL)
