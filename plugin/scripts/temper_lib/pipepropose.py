"""A proposal for a thread that Temper cannot repair by rule: a thread of a person, or a thread of a bot whose repair
stopped (for example at a decision record). The person chooses: the fix agent proposes a change, the review agent
proposes a reply, or the person answers it. Temper commits the change or posts the reply only after a second answer
of the person, and it never closes the thread of a person (the owner, 2026-12-21).

The steps of data["proposal"]: start (the agent starts at the next start), agent, after (the agent is done: Temper
asks pipeline-proposal), commit, post or drop (the answer; the next start does it).
"""
import os

from temper_lib import host, pipefix, ready, repo, store, terminal

THREAD_ID, DECIDE_ID = "pipeline-thread", "pipeline-proposal"
QUOTE = 300
CHANGE, REPLY, SELF = "Propose a change", "Propose a reply", "I answer it myself"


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
        "%s (%s) wrote on %s: \"%s\"\nWhat to do: Temper cannot repair this thread by rule. Choose a proposal: "
        "Temper writes it and shows it to you; nothing is committed or posted without your yes." %
        (t.get("author") or "someone", "a bot" if bot else "a person", where(t), quote(t))),
        [(CHANGE, "The fix agent changes the files for this thread, with no commit. You read the change first"),
         (REPLY, "The review agent writes a reply. You read it before Temper posts it"),
         (SELF, "Temper leaves this thread to you")])


def reply_path(root, branch):
    return os.path.join(store.temper_dir(root), "pipeline", branch + ".reply.md")


def prompt(root, branch, url, t, kind):
    head = ("A thread on the request %s, by %s, on %s, asks:\n\n%s\n\n" %
            (url, t.get("author") or "someone", where(t), (t.get("body") or "").strip()))
    if kind == "change":
        return head + ("A repair of the pipeline, a proposal for the person. Change the files of the branch to "
                       "answer this thread, and nothing else. Make no commit: Temper shows your change to the "
                       "person. A decision record may change only when the thread asks for it. When a test can "
                       "prove the change, add or change the test too.")
    return head + ("Write a short reply for this thread into the file %s: plain text, at most 8 lines, no code fence. "
                   "Say what the branch does about it, or why no change comes, from the code and the documents of "
                   "the branch. Change no other file." % reply_path(root, branch))


def decide_ask(kind, shown):
    if kind == "change":
        return terminal.ask(DECIDE_ID, terminal.question_text(
            "The fix agent proposes this change for the thread:\n%s\nWhat to do: read it with git diff. Commit it "
            "when it is right: Temper runs each check command first." % shown),
            [("Commit the change", "Temper runs the check commands, makes one commit, then asks to push it"),
             ("Drop the change", "Temper undoes the change. The thread stays open for you")])
    return terminal.ask(DECIDE_ID, terminal.question_text(
        "The review agent proposes this reply for the thread:\n%s\nWhat to do: post it when it says what you mean. "
        "Temper does not close the thread." % shown),
        [("Post the reply", "Temper posts the reply on the thread with gh or glab"),
         ("Drop the reply", "Temper posts nothing. The thread stays open for you")])


def begin(root, branch, data, url):
    """The step start: the action of the agent."""
    p = data["proposal"]
    p["step"], p["before"] = "agent", pipefix.local_head(root)
    name = "fix" if p["kind"] == "change" else "review"
    return {"state": "needs-human", "entry": None, "lines": ["The %s agent writes a proposal for the thread now."
                                                             % name],
            "agent": {"name": name, "prompt": prompt(root, branch, url, p["thread"], p["kind"])}}


def after(root, branch, data):
    """The agent is done: show the proposal and ask pipeline-proposal, or say that nothing came."""
    p = data["proposal"]
    if p["kind"] == "change":
        if pipefix.local_head(root) != p.get("before"):
            data.pop("proposal")
            return _stop(["The fix agent made a commit, and a proposal must not commit. Read it, then undo or push "
                          "it yourself."])
        paths = sorted(repo.dirty(root))
        if not paths:
            data.pop("proposal")
            return _stop(["The fix agent changed no file. The thread stays open for you."])
        p["paths"], p["step"] = paths, "asked"
        data["asked"] = DECIDE_ID
        return {"state": "needs-human", "entry": None, "lines": [],
                "ask": decide_ask("change", "\n".join("  " + x for x in paths))}
    try:
        with open(reply_path(root, branch), encoding="utf-8") as f:
            text = f.read().strip()
    except OSError:
        text = ""
    if not text:
        data.pop("proposal")
        return _stop(["The review agent wrote no reply. The thread stays open for you."])
    p["text"], p["step"] = text, "asked"
    data["asked"] = DECIDE_ID
    return {"state": "needs-human", "entry": None, "lines": [], "ask": decide_ask("reply", text)}


def _stop(lines):
    return {"state": "needs-human", "entry": None, "lines": lines}


def _drop(root, paths):
    """Undo the proposed change: each changed file back to HEAD, each new file removed."""
    for path in paths:
        known = repo.git(root, "cat-file", "-e", "HEAD:%s" % path).returncode == 0
        if known:
            repo.git(root, "checkout", "HEAD", "--", path)
        elif os.path.exists(os.path.join(root, path)):
            os.remove(os.path.join(root, path))


def act(root, branch, data, facts, run_id, label, names):
    """The step commit, post or drop, after the answer of the person."""
    p = data.pop("proposal")
    t = p["thread"]
    if p["step"] == "drop":
        if p["kind"] == "change":
            _drop(root, p.get("paths") or [])
        data.setdefault("self_threads", []).append(t.get("id"))
        return _stop(["Temper dropped the proposal. Answer the thread on %s yourself." % where(t)])
    if p["step"] == "post":
        ok, last = host.reply_thread(root, facts.get("tool"), facts.get("id"), t.get("id"), p["text"])
        data.setdefault("self_threads", []).append(t.get("id"))
        return _stop(["Temper posted the reply on %s. The thread stays open: its author closes it." % where(t)]
                     if ok else ["The host refused the reply (%s). It is in %s: post it yourself." %
                                 (last, os.path.relpath(reply_path(root, branch), root))])
    rows = [pipefix.run(root, n, c) for n, c in pipefix.commands(root)]
    failed = [r for r in rows if r["exit"] != 0]
    if failed:
        return _stop(["The change stays on this computer, with no commit: the command %s fails on it (%s). Its "
                      "output: %s." % (failed[0]["name"], failed[0]["command"], failed[0]["log"])])
    short, output = repo.commit(root, p["paths"], pipefix.message("fix(%s): pipeline thread" % label, run_id))
    if short is None:
        last = ([x.strip() for x in output.splitlines() if x.strip()] or ["no output"])[-1]
        return _stop(["The commit of the proposal failed: %s. The change stays on this computer." % last])
    sha = pipefix.local_head(root)
    data.setdefault("own_heads", []).append(sha)
    data["checks"] = {"head": sha, "rows": rows}
    bot = ready.is_bot(t, names)
    data["asked"], data["repair"] = pipefix.PUSH_ID, {"step": "push", "commit": sha,
                                                      "thread": t.get("id") if bot else None}
    data.setdefault("self_threads", []).append(t.get("id"))
    return {"state": "needs-human", "entry": None, "lines": [], "ask": pipefix.push_ask(sha, "the thread")}
