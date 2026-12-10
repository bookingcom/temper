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
    write_file(state_path(root), json.dumps(state, indent=2, ensure_ascii=False) + "\n")


def stamp(state, event):
    state.setdefault("times", []).append({"event": event, "at": now(), "epoch": time.time()})


def waits(state, end=None):
    """The spans (from, to) that wait for the person: from a question to its answer. A Stop does not end the
    wait: the run waits until the next answer."""
    spans, asked = [], None
    for t in state.get("times") or []:
        if t["event"].startswith("asked ") and asked is None:
            asked = t["epoch"]
        elif t["event"].startswith("answer ") and asked is not None:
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


def run_active(root):
    return os.path.exists(state_path(root)) or os.path.exists(lock_path(root))


def begin_run(root, request, slug, facts, route="full"):
    """facts: branch, base, default_branch, test_command. route: full, lite or bug."""
    if run_active(root):
        state = load_state(root)
        if state is None:
            raise Stop("The file .temper/lock is there, but .temper/state.json is missing. "
                       "Temper cannot read the run.")
        raise Stop("A run is active in this checkout: %s." % state["slug"])
    write_file(os.path.join(temper_dir(root), ".gitignore"), GITIGNORE)
    write_file(lock_path(root), "%d %s\n" % (os.getpid(), now()))
    first = "rca" if route == "bug" else "intent"
    state = {"slug": slug, "request": request, "route": route, "stage": first, "step": first + "-agent",
             "waiting": None, "hold": True, "attempts": 0, "times": [], "answers": []}
    state.update(facts)
    state.update({"groups": [], "tasks": [], "allowed": [], "findings": []})
    stamp(state, "start")
    save_state(root, state)
    return state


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


def ask_path(root):
    return os.path.join(temper_dir(root), "ask.json")


def keep_ask(root, action):
    """The question that waits, for the hook that holds its words; no file when none waits."""
    if action.get("action") == "ask":
        write_file(ask_path(root), json.dumps(action["ask"], ensure_ascii=False) + "\n")
    elif os.path.exists(ask_path(root)):
        os.remove(ask_path(root))


def keep_show(root, action):
    """The last show that is not empty, for the hook that shows it in place of the line [temper show]."""
    if action.get("show"):
        write_file(os.path.join(temper_dir(root), "show.txt"), action["show"])


def end_run(root):
    for path in (state_path(root), lock_path(root), ask_path(root)):
        if os.path.exists(path):
            os.remove(path)


def digest(path):
    """The sha256 of a file, or None when it is not a file."""
    if not os.path.isfile(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def record_commit(state, sha, message):
    """Each commit of the CLI, in the order that it made them, with its title (the report lists them, 6.8)."""
    state.setdefault("commits", []).append({"commit": sha, "title": message.splitlines()[0]})
