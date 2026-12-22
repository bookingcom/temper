"""A proposal for a thread that Temper cannot repair by rule: a thread of a person, or a thread of a bot whose repair
stopped (the guards refused it, or the fix agent changed no file). Temper reads first, then the person decides (the
owner, 2026-12-21: "I don't know if a code needs to change or just a comment in the PR").

1. pipeline-thread: Let Temper propose an answer / I answer it myself.
2. The review agent reads the thread, the code and the documents, and writes <branch>.proposal.json: what the thread
   asks, the files to change, the new description of the request, the reply, and why. Temper reads its fields only.
3. pipeline-proposal: Do it / Reply only / I answer it myself (Post the reply / I answer it myself when nothing
   changes). Do it: the fix agent changes only the listed files; Temper runs each check command, commits, and asks
   pipeline-push. The description and the reply go out after the push. Temper never closes the thread of a person.
4. pipeline-answered: a thread of a bot that is still open after the reply of Temper: Resolve the thread / Change
   the code (a proposal that must change files) / Leave it open.

The steps of data["proposal"]: start, agent, after, asked, do, change-agent, changed, reply, drop.
"""
import json
import os

from temper_lib import host, pipefix, ready, repo, store, terminal

THREAD_ID, DECIDE_ID, ANSWERED_ID = "pipeline-thread", "pipeline-proposal", "pipeline-answered"
RESOLVE, CHANGE, LEAVE = "Resolve the thread", "Change the code", "Leave it open"
QUOTE = 300
PROPOSE, SELF = "Let Temper propose an answer", "I answer it myself"
DO, REPLY_ONLY, POST = "Do it", "Reply only", "Post the reply"
STEPS = ("start", "after", "do", "changed", "reply", "drop")  # a start of the pipeline goes on by itself
AGENT_STEPS = ("agent", "change-agent")


def where(t):
    return ("%s:%s" % (t["path"], t["line"]) if t.get("line") else t["path"]) if t.get("path") else "the request"


def quote(t, size=QUOTE):
    text = " ".join((t.get("body") or "").split())
    return text if len(text) <= size else text[:size].rsplit(" ", 1)[0] + " ..."


def left(data, facts, names):
    """The open threads that Temper leaves to the person and that the person did not take: a thread of a person,
    or a thread of a bot whose repair stopped."""
    taken, stopped = set(data.get("self_threads") or []), set(data.get("stopped_threads") or [])
    return [t for t in (facts or {}).get("threads") or [] if not t["resolved"] and t.get("id") not in taken
            and (not ready.is_bot(t, names) or t.get("id") in stopped)]


def thread_ask(t, bot):
    return terminal.ask(THREAD_ID, terminal.question_text(
        "%s (%s) wrote on %s: \"%s\"\nWhat to do: let Temper propose an answer. The review agent reads the thread, "
        "the code and the documents, and says what is needed: a change of files, of the description, or a reply "
        "only, and why. Nothing changes before your yes." %
        (t.get("author") or "someone", "a bot" if bot else "a person", where(t), quote(t))),
        [(PROPOSE, "Temper reads first, then shows you what is needed and why"),
         (SELF, "Temper leaves this thread to you")])


def answered(data, facts, names):
    """The open threads of a bot where Temper posted its reply and the person did not choose Leave it open: the
    person says what comes next (pipeline-answered). Never a thread of a person: its author closes it."""
    replied, left = set(data.get("replied") or []), set(data.get("left_open") or [])
    return [t for t in (facts or {}).get("threads") or [] if not t["resolved"] and ready.is_bot(t, names)
            and t.get("id") in replied and t.get("id") not in left]


def answered_ask(t):
    return terminal.ask(ANSWERED_ID, terminal.question_text(
        "Temper posted its reply on the thread of %s on %s, and the thread is still open: \"%s\"\nWhat to do: "
        "choose Resolve when you accept the reply. Choose Change the code when the thread is right and the code must "
        "change." % (t.get("author") or "a bot", where(t), quote(t, 160))),
        [(RESOLVE, "Temper resolves the thread on the host with gh or glab"),
         (CHANGE, "The review agent proposes a change of files; nothing changes before your yes"),
         (LEAVE, "The thread stays open, and Temper does not ask about it again")])


def _file(root, branch, name):
    return os.path.join(store.temper_dir(root), "pipeline", "%s.%s" % (branch, name))


def proposal_path(root, branch):
    return _file(root, branch, "proposal.json")


def prompt(root, branch, url, t, description, want=None):
    return (("The person read the reply on this thread. The person wants a change of files: propose the change of the "
             "code that the thread asks for, with its tests.\n\n" if want == "change" else "") +"A thread on the request %s, by %s, on %s, says:\n\n%s\n\nThe description of the request now:\n\n%s\n\n"
            "Read the thread, the code and the documents of the branch (git diff against the base). Decide what the "
            "thread needs: a change of files of the branch (code, tests, a document such as a decision record), a new "
            "description of the request, a reply on the thread, or a mix. Change no file. Write the file %s, one JSON "
            "object with these fields:\n"
            "- asks: what the thread asks, in one line\n"
            "- files: the paths of the branch to change, relative to the root (an empty list when no file changes)\n"
            "- change: what to change in these files, in a few lines (empty when no file changes)\n"
            "- description: the full new description of the request (an empty string when it stays)\n"
            "- reply: the reply for the thread, at most 8 lines, plain text\n"
            "- why: why this is what the thread needs, in one or two lines\n"
            % (url, t.get("author") or "someone", where(t), (t.get("body") or "").strip(),
               (description or "").strip() or "(empty)", proposal_path(root, branch)))


def read(root, branch):
    """The proposal file, checked: (the proposal, None) or (None, the reason)."""
    try:
        with open(proposal_path(root, branch), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        return None, "the file %s is missing or is not JSON (%s)" % (os.path.basename(proposal_path(root, branch)),
                                                                     type(e).__name__)
    if not isinstance(data, dict):
        return None, "the proposal is not one JSON object"
    texts = {k: data.get(k) if isinstance(data.get(k), str) else "" for k in ("asks", "change", "description",
                                                                             "reply", "why")}
    files = data.get("files") if isinstance(data.get("files"), list) else []
    bad = [f for f in files if not isinstance(f, str) or not f or os.path.isabs(f) or ".." in f.split("/")]
    if bad or not texts["reply"].strip():
        return None, "a path of files is not a path of the branch" if bad else "the proposal has no reply"
    return dict(texts, files=sorted(set(files))), None


def shown(p):
    lines = ["Asks:    %s" % p["asks"]]
    if p["files"]:
        lines.append("Change:  %s" % ", ".join(p["files"]))
        lines += ["         %s" % x for x in p["change"].strip().splitlines()[:6]]
    if p["description"].strip():
        lines.append("Description: a new description of the request")
    if not p["files"] and not p["description"].strip():
        lines.append("Change:  no file and no description: a reply only")
    lines.append("Reply:   %s" % " ".join(p["reply"].split()))
    lines.append("Why:     %s" % " ".join(p["why"].split()))
    return "\n".join(lines)


def options(p):
    if p["files"] or p["description"].strip():
        return [(DO, "The fix agent changes the listed files; Temper runs the checks, commits, and asks to push. "
                     "The description and the reply go out after the push"),
                (REPLY_ONLY, "Temper posts the reply and changes nothing else"),
                (SELF, "Temper leaves this thread to you")]
    return [(POST, "Temper posts the reply on the thread. It does not close the thread"),
            (SELF, "Temper leaves this thread to you")]


def decide_ask(p):
    return terminal.ask(DECIDE_ID, terminal.question_text(
        "The review agent proposes this answer for the thread:\n%s\nWhat to do: choose Do it when it is right. Read "
        "the proposal file for the whole proposal." % shown(p)), options(p))


def begin(root, branch, data, url):
    """The step start: the review agent reads and writes the proposal."""
    p = data["proposal"]
    p["step"] = "agent"
    try:
        os.remove(proposal_path(root, branch))
    except OSError:
        pass
    back = host.read_back(root, data.get("host"), branch) if data.get("host") else None
    return {"state": "needs-human", "entry": None, "lines": ["The review agent reads the thread and proposes an "
                                                             "answer now."],
            "agent": {"name": "review", "prompt": prompt(root, branch, url, p["thread"], back, p.get("want"))}}


def _stop(lines):
    return {"state": "needs-human", "entry": None, "lines": lines}


def after(root, branch, data):
    """The review agent is done: show the proposal and ask pipeline-proposal."""
    p = data["proposal"]
    found, why = read(root, branch)
    if found is None:
        data.pop("proposal")
        data.setdefault("self_threads", []).append(p["thread"].get("id"))
        return _stop(["Temper has no proposal: %s. Answer the thread on %s yourself." % (why, where(p["thread"]))])
    p.update(found=found, step="asked", options=[label for label, _ in options(found)])
    data["asked"] = DECIDE_ID
    return {"state": "needs-human", "entry": None, "lines": [], "ask": decide_ask(found)}


def choose(data, number):
    """The answer to pipeline-proposal: the next step. Returns the label."""
    p = data["proposal"]
    label = p["options"][number - 1]
    p["step"] = {DO: "do", REPLY_ONLY: "reply", POST: "reply"}.get(label, "drop")
    return label


def do(root, branch, data, url):
    """Do it: with files, the fix agent changes them; with only a description, the description and the reply wait
    for no commit."""
    p = data["proposal"]
    f = p["found"]
    if not f["files"]:
        return send(root, branch, data, description=True)
    p["step"], p["before"] = "change-agent", pipefix.local_head(root)
    return {"state": "needs-human", "entry": None, "lines": ["The fix agent makes the change of the proposal now."],
            "agent": {"name": "fix", "prompt": (
                "A repair of the pipeline that the person approved. A thread on the request %s says:\n\n%s\n\nChange "
                "only these files: %s. The change: %s\nMake no commit: Temper runs the checks and commits. A "
                "decision record may change here, because the person approved it." %
                (url, (p["thread"].get("body") or "").strip(), ", ".join(f["files"]), f["change"].strip()))}}


def changed(root, branch, data, run_id, label, names):
    """The fix agent is done: only the listed files, each check command, one commit, then pipeline-push. The
    description and the reply wait for the push."""
    p = data["proposal"]
    f, t = p["found"], p["thread"]
    if pipefix.local_head(root) != p.get("before"):
        data.pop("proposal")
        return _stop(["The fix agent made a commit, and only Temper commits. Read it, then undo or push it yourself."])
    paths = sorted(repo.dirty(root))
    other = [x for x in paths if x not in f["files"]]
    if not paths or other:
        data.pop("proposal")
        return _stop(["The change stays on this computer, with no commit: the fix agent changed %s." %
                      ("no file" if not paths else "files that the proposal does not list: %s" % ", ".join(other))])
    rows = [pipefix.run(root, n, c) for n, c in pipefix.commands(root)]
    failed = [r for r in rows if r["exit"] != 0]
    if failed:
        data.pop("proposal")
        return _stop(["The change stays on this computer, with no commit: the command %s fails on it (%s). Its "
                      "output: %s." % (failed[0]["name"], failed[0]["command"], failed[0]["log"])])
    asks = " ".join(f["asks"].split()).rstrip(".")
    short, output = repo.commit(root, paths, pipefix.message(
        "%s(%s): %s" % ("docs" if all(repo.is_record(x) or x.endswith(".md") for x in paths) else "fix", label,
                        asks[:60].rsplit(" ", 1)[0] if len(asks) > 60 else asks),
        run_id, "%s\nThe thread of %s on %s. The person approved this proposal." %
        (" ".join(f["why"].split()), t.get("author") or "a reviewer", where(t))))
    if short is None:
        last = ([x.strip() for x in output.splitlines() if x.strip()] or ["no output"])[-1]
        data.pop("proposal")
        return _stop(["The commit of the proposal failed: %s. The change stays on this computer." % last])
    sha = pipefix.local_head(root)
    data.setdefault("own_heads", []).append(sha)
    data["checks"] = {"head": sha, "rows": rows}
    data["after_push"] = {"thread": t.get("id"), "reply": f["reply"], "description": f["description"]}
    # thread None: the push does not close a thread that a proposal answers, of a bot too; its author closes it
    data["asked"], data["repair"] = pipefix.PUSH_ID, {"step": "push", "commit": sha, "thread": None}
    data.setdefault("self_threads", []).append(t.get("id"))
    data.pop("proposal")
    return {"state": "needs-human", "entry": None, "lines": [], "ask": pipefix.push_ask(sha, "the thread")}


def send(root, branch, data, description=False):
    """Post the reply, and with description the new description (read back). Returns the action."""
    p = data.pop("proposal")
    f, t = p["found"], p["thread"]
    lines = _post(root, branch, data, t.get("id"), f["reply"], f["description"] if description else "")
    data.setdefault("self_threads", []).append(t.get("id"))
    return _stop(lines)


def _post(root, branch, data, thread, reply, description):
    lines = []
    if description.strip():
        line, _ = host.describe(root, branch, None, "", description, True)
        lines.append("The description: %s." % line)
    ok, last = host.reply_thread(root, data.get("host"), data.get("id"), thread, reply)
    if ok:  # the thread can stay open: then pipeline-answered asks what comes next
        data.setdefault("replied", []).append(thread)
    lines.append("Temper posted the reply. The thread stays open: its author closes it." if ok else
                 "The host refused the reply (%s). It is in the proposal file: post it yourself." % last)
    return lines


def after_push(root, branch, data):
    """After the push of a proposal: its description and its reply. Returns the lines."""
    a = data.pop("after_push", None)
    if not a:
        return []
    return _post(root, branch, data, a["thread"], a["reply"], a["description"])


def drop(data):
    p = data.pop("proposal")
    data.setdefault("self_threads", []).append(p["thread"].get("id"))
    return _stop(["The thread on %s is yours to answer." % where(p["thread"])])
