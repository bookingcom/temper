"""The files of a run in .temper/: state.json and the lock."""
import hashlib
import json
import os
import re
import time

GITIGNORE = "*\n"  # git ignores all of .temper/, this file too: no file of Temper goes into a commit


class Stop(Exception):
    """The CLI stops with one clear line."""

    def __init__(self, line, code=1):
        Exception.__init__(self, line)
        self.line = line
        self.code = code


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def temper_dir(root):
    return os.path.join(root, ".temper")


def state_path(root):
    return os.path.join(temper_dir(root), "state.json")


def lock_path(root):
    return os.path.join(temper_dir(root), "lock")


def spec_dir(root, slug):
    return os.path.join(temper_dir(root), "specs", slug)


def title(root, state):
    """The title of the run: the level 1 heading of intent.md (with no `Intent:`) or of rca.md, else the slug."""
    spec = spec_dir(root, state["slug"])
    for name in ("intent.md", "rca.md"):
        path = os.path.join(spec, name)
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                for line in f.read().splitlines():
                    if line.startswith("# "):
                        return re.sub(r"^Intent:\s*", "", line[2:].strip())
    return state["slug"]


def write_file(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def load_state(root):
    path = state_path(root)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            state = json.load(f)
        if not isinstance(state, dict) or "step" not in state:
            raise ValueError("no step")
        return state
    except (OSError, ValueError):
        raise Stop("The file .temper/state.json is broken. Temper cannot read the run.")


def save_state(root, state):
    from temper_lib import events  # events reads this module
    events.flush(root, state)  # the events command, when the config has one: each new time event, in order
    write_file(state_path(root), json.dumps(state, indent=2, ensure_ascii=False) + "\n")


def stamp(state, event, ident=None, **fields):
    """One time event: {event, id} for a question (asked, answer, stopped and the id of the question), else
    {event} (start, <stage>-start, <stage>-done). Temper reads the fields, not the words of an event. The end of
    a stage counts one time: a second `<stage>-done` with no start between moves the end that is there (a real
    run, 2026-12-15: plan-done came twice, and the times of the stage moved by one pair)."""
    times = state.setdefault("times", [])
    if event.endswith("-done"):
        name = event[:-len("-done")]
        last = next((t for t in reversed(times) if t["event"] in (name + "-start", name + "-done")), None)
        if last is not None and last["event"] == event:
            last.update({"at": now(), "epoch": time.time()})
            return
    fields.setdefault("stage", state.get("stage"))  # the stage at the stamp: the events command reads it
    times.append(dict({"event": event, "at": now(), "epoch": time.time()}, **({"id": ident} if ident else {}),
                      **fields))


def waits(state, end=None):
    """The spans (from, to) that wait for the person: from a question to its answer. A Stop does not end the
    wait: the run waits until the next answer."""
    spans, asked = [], None
    for t in state.get("times") or []:
        if t["event"] == "asked" and asked is None:
            asked = t["epoch"]
        elif t["event"] == "answer" and asked is not None:
            spans.append((asked, t["epoch"]))
            asked = None
    if asked is not None:
        spans.append((asked, end if end is not None else time.time()))
    return spans


def stage_seconds(state, name, last=False):
    """The time of the summary of a stage: from each start of the stage to its end, less each wait for an answer
    in it. last: only the last start."""
    starts = [t["epoch"] for t in state.get("times") or [] if t["event"] == "%s-start" % name]
    ends = [t["epoch"] for t in state.get("times") or [] if t["event"] == "%s-done" % name]
    pairs = list(zip(starts, ends))[-1:] if last else list(zip(starts, ends))
    spans = waits(state)
    total = 0
    for b, e in pairs:
        total += (e - b) - sum(max(min(e, w2) - max(b, w1), 0) for w1, w2 in spans)
    return max(total, 0)


def stage_span(state, name):
    """The time of a stage from its first start to its last end, with the waits for an answer: an update after the
    answers starts the stage again, so the wait is between two starts (a real run, 2026-12-15)."""
    starts = [t["epoch"] for t in state.get("times") or [] if t["event"] == "%s-start" % name]
    ends = [t["epoch"] for t in state.get("times") or [] if t["event"] == "%s-done" % name]
    return max(ends[-1] - starts[0], 0) if starts and ends else 0


PLUGIN_JSON = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                           ".claude-plugin", "plugin.json")


def version():
    """The version of Temper, from plugin.json."""
    try:
        with open(PLUGIN_JSON, encoding="utf-8") as f:
            return json.load(f).get("version") or "unknown"
    except (OSError, ValueError):
        return "unknown"


def new_run_id():
    """A random id of a run. It holds nothing of the request, so it can go into a commit and a merge request."""
    return "t-" + os.urandom(4).hex()


def run_id(state):
    """The id of the run; a run of an earlier version gets one the first time it is needed."""
    if not state.get("run_id"):
        state["run_id"] = new_run_id()
    return state["run_id"]


def begin_run(root, request, slug, facts, route="full"):
    """facts: branch, base, default_branch, test_command. route: full, lite or bug."""
    if os.path.exists(state_path(root)) or os.path.exists(lock_path(root)):
        state = load_state(root)
        if state is None:
            raise Stop("The file .temper/lock is there, but .temper/state.json is missing. "
                       "Temper cannot read the run.")
        raise Stop("A run is active in this checkout: %s." % state["slug"])
    write_file(os.path.join(temper_dir(root), ".gitignore"), GITIGNORE)
    write_file(lock_path(root), "%d %s\n" % (os.getpid(), now()))
    _clear_last_run(root)
    first = "rca" if route == "bug" else "intent"
    state = {"slug": slug, "request": request, "route": route, "stage": first, "step": first + "-agent",
             "waiting": None, "hold": True, "attempts": 0, "times": [], "answers": [], "run_id": new_run_id(),
             "proof_required": True}  # 0.2.0 FB: each criterion of this run has a line Proved by
    state.update(facts)
    from temper_lib import repo  # repo reads this module
    state.update({"groups": [], "tasks": [], "allowed": [], "findings": [], "key": repo.key_of(request)})
    stamp(state, "start")
    save_state(root, state)
    return state


# A finished run keeps them for its report; a new run starts clean.
LAST_RUN_FILES = ("gates.json", "acceptance", "reasons")


def _clear_last_run(root):
    """The checks and the acceptance tests of the last run: they are not the checks of this run."""
    import shutil
    for name in LAST_RUN_FILES:
        path = os.path.join(temper_dir(root), name)
        if os.path.isdir(path):
            shutil.rmtree(path)
        elif os.path.exists(path):
            os.remove(path)


RUN_FILES = ("state.json", "ledger.jsonl", "gates.json", "baseline.json", "ask.json", "saved", "acceptance", "lock")


def abandon(root):
    """Remove the state files and the lock. No commit, branch or project file is removed."""
    import shutil
    for name in RUN_FILES:
        path = os.path.join(temper_dir(root), name)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        elif os.path.lexists(path):
            os.remove(path)


RUNS = "runs.jsonl"  # one line for each run that ended before Finish: its stage and how it ended, nothing more


def how_it_ended(state):
    """How a run that did not reach Finish ended: stop (at a named question), agent-failure, check-failed, or
    left (the person went away at a question or an agent)."""
    if state.get("handed_off"):
        return "handoff", None
    events = [t for t in state.get("times") or [] if t.get("id") not in ("abandon", "handoff", "second-start")]
    last = events[-1] if events else {}
    if last.get("event") == "stopped":
        return "stop", last.get("id")
    asked = next((t.get("id") for t in reversed(events) if t.get("event") == "asked"), None)
    seen = (state.get("ended_at"), state.get("step"), state.get("waiting"), state.get("resume"), asked)
    if "agent-failed" in seen:
        return "agent-failure", None
    if state.get("stage") == "check" and "findings" in seen:
        return "check-failed", None
    return "left", None


def record_end(root, state):
    """At abandon: one line in .temper/runs.jsonl, so that the next run that finishes counts this one."""
    end, question = how_it_ended(state)
    line = {"run": run_id(state), "stage": state.get("stage"), "end": end, "question": question, "at": now(),
            "reported": False, "tasks": len(state.get("tasks") or []), "agents": agent_starts(state),
            "loops": ",".join("%s:%d" % a for a in sorted((state.get("loops") or {}).items())) or "none"}
    with open(os.path.join(temper_dir(root), RUNS), "a", encoding="utf-8") as f:
        f.write(json.dumps(line, sort_keys=True) + "\n")


def agent_starts(state):
    """The runs of each agent with the model of its file (build-sonnet:9,review-opus:2), or none."""
    from temper_lib import terminal
    names = [a["name"] for a in state.get("agents") or []]
    return ",".join("%s-%s:%d" % (n, terminal.model(n) or "default", names.count(n)) for n in sorted(set(names))) or "none"


def _runs(root):
    try:
        with open(os.path.join(temper_dir(root), RUNS), encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]
    except (OSError, ValueError):
        return []


def stopped_runs(root):
    """The runs that ended before Finish and that no merge request counted yet."""
    return [r for r in _runs(root) if not r.get("reported")]


def mark_reported(root):
    """At the end of a finished run: the stopped runs are counted, so the next merge request does not count them."""
    runs = _runs(root)
    if any(not r.get("reported") for r in runs):
        write_file(os.path.join(temper_dir(root), RUNS),
                   "".join(json.dumps(dict(r, reported=True), sort_keys=True) + "\n" for r in runs))


def ask_path(root):
    return os.path.join(temper_dir(root), "ask.json")


def keep_ask(root, action):
    """The question that waits, for the hook that holds its words; no file when none waits."""
    if action.get("action") == "ask":
        write_file(ask_path(root), json.dumps(action["ask"], ensure_ascii=False) + "\n")
    elif os.path.exists(ask_path(root)):
        os.remove(ask_path(root))


def keep_show(root, action, where=None):
    """The last show that is not empty, for the hook that shows it in place of the line [temper show]. The rows of
    where (where the run is) come under it, on the screen only."""
    if action.get("show"):
        write_file(os.path.join(temper_dir(root), "show.txt"), "\n".join([action["show"]] + list(where or [])))
    elif action.get("action") == "ask" and where:  # a question with no new text: the line of the wait, then where
        write_file(os.path.join(temper_dir(root), "show.txt"), "\n".join(where))


REASON_LIMIT = 300  # the characters of the reason of an agent that a question shows


def keep_prompt(root, name, text):
    """Write the prompt of an agent to .temper/prompts/<name>-<digest>.md; return its absolute path. The same prompt
    (a next again before agent-done) is the same file."""
    key = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    path = os.path.join(temper_dir(root), "prompts", "%s-%s.md" % (re.sub(r"[^\w.-]", "_", name), key))
    write_file(path, text + "\n")
    return path


def reason_text(root, text, name):
    """The reason of an agent for a question: the whole text when it is short. Else the text up to the last space
    before REASON_LIMIT, then "…" and the path of a file under .temper/reasons/ that holds the whole text."""
    if len(text) <= REASON_LIMIT:
        return text
    folder = os.path.join(temper_dir(root), "reasons")
    n = len(os.listdir(folder)) + 1 if os.path.isdir(folder) else 1
    rel = os.path.join(".temper", "reasons", "%s-%d.txt" % (re.sub(r"[^\w.-]", "_", name), n))
    write_file(os.path.join(root, rel), text + "\n")
    cut = text[:REASON_LIMIT + 1]
    space = max(cut.rfind(" "), cut.rfind("\n"))
    return (cut[:space] if space > 0 else text[:REASON_LIMIT]).rstrip() + "… (the full text: %s)" % rel


def end_run(root):
    for path in (state_path(root), lock_path(root), ask_path(root)):
        if os.path.exists(path):
            os.remove(path)


def show_running(root, where, command):
    """Before a long command of the CLI: one line in show.txt, so the screen shows the command that runs now and
    not the start line of the last agent."""
    write_file(os.path.join(temper_dir(root), "show.txt"),
               "Temper · %s · %s · started %s\n" % (where, command, time.strftime("%H:%M")))


def digest(path):
    """The sha256 of a file, or None when it is not a file."""
    if not os.path.isfile(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def milestone(state, name, **fields):
    """A milestone of the run, one time each: spec-approved, review-ready. An event of the events command."""
    done = state.setdefault("milestones", [])
    if name in done:
        return
    done.append(name)
    stamp(state, "milestone", name=name, **fields)


def request_number(state):
    """The number of the newest request of the run on the host, from its url, or None."""
    found = [r.get("url") or "" for r in state.get("requests") or []]
    tail = found[-1].rstrip("/").rsplit("/", 1)[-1] if found else ""
    return int(tail) if tail.isdigit() else None


def stamps(paths):
    """{path: [mtime_ns, size]} of each file of paths that is there. A report file that a command wrote or changed
    has a new stamp: Temper compares stamps, not times, so no time window decides."""
    out = {}
    for p in paths:
        try:
            s = os.stat(p)
        except OSError:
            continue
        out[p] = [s.st_mtime_ns, s.st_size]
    return out


def record_commit(state, sha, message, kind):
    """Each commit of the CLI, in the order that it made them, with its title (the report lists them, 6.8) and its
    kind: group, lite, fix, repair or change."""
    state.setdefault("commits", []).append({"commit": sha, "title": message.splitlines()[0], "kind": kind})
