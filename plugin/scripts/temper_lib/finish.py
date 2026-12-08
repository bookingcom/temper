"""The Finish stage (SPEC 6.8): report.md, approval 3, the record commit.

The CLI writes report.md and prints it. Approval 3 has the summary of Check in its question. Finish commits the
documents of the run as `docs(<slug>): the Temper record`, then the run ends and the lock goes.
"""
import os
import re
import time

from temper_lib import gates, intent, ledger, plan, repo, review, store, terminal, words

QUESTIONS = ("approval-3", "approval-3-more", "approval-3-change", "approval-3-push", "push-failed", "record-failed")
FINISH, PUSH, CHANGE, MORE, TEACH = "Finish", "Finish and push", "Change", "More", "Teach me"
AGAIN, NO_PUSH = "Push again", "Finish with no push"
ONE, STACKED = "One branch", "One branch for each group"
TEXT = "merge-request.md"  # the text of the merge request, not committed (6.8)
NO_RECORD = "Finish with no record commit"
OUTPUT_LINES = 12
DOCUMENTS = ("intent.md", "plan.md", "rca.md", "report.md")


def path(root, state):
    return os.path.join(store.spec_dir(root, state["slug"]), "report.md")


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def _plural(n, word):
    return "%d %s" % (n, word if n == 1 else word + "s")


# report.md

def _criteria(root, state):
    """Each criterion with its words; then its proof, one line for the criteria with the same test and Review."""
    words_of = {(True, True): "implemented, and the test proves it",
                (True, False): "implemented, but the test does not prove it"}
    entries = dict((c["id"], c) for c in state.get("review_criteria") or [])
    text = _read(os.path.join(store.spec_dir(root, state["slug"]), "intent.md")) or ""
    lines, proofs = [], []
    for ident, validation, words_, _, reason in intent.criterion_words(text):
        if not ident:
            continue
        lines.append("- %s %s (%s)" % (ident, words_, validation))
        if validation == "by hand":
            test = "checked by hand, no test (%s)" % reason if reason else "checked by hand, no test"
        else:
            tests = ["%s (%s)" % (e["path"], "already true before the code" if e["result"] != "red"
                                  else "red before the code, then passed")
                     for e in state.get("acceptance") or [] if ident in e["criteria"]]
            test = "acceptance test " + ", ".join(tests) if tests else "no acceptance test"
        c = entries.get(ident)
        seen = words_of.get((c["implemented"], c["test_proves_it"]), "not implemented") if c else "no entry"
        key = "%s. Review: %s." % (test, seen)
        same = [p for p in proofs if p[0] == key]
        if same:
            same[0][1].append(ident)
        else:
            proofs.append((key, [ident]))
    if proofs:
        lines += ["", "How each criterion is proved:", ""]
        lines += ["- %s: %s" % (terminal.id_list(ids), key) for key, ids in proofs]
    return lines


def _checks(root):
    lines = []
    for r in gates.rows(root):
        stage = r["stage"][0].upper() + r["stage"][1:]
        lines.append("- [%s] %s: %s%s" % (r["result"], stage, r["check"], " (accepted by you)"
                                            if r["accepted"] and r["result"] == "fail" else ""))
    return lines


def _findings(root, state):
    levels = review._levels(root)
    return ["- %s: %s" % (" ".join(review.finding_line(f).split()).rstrip("."), review._status(f, levels))
            for f in state["findings"]]


def _repairs(state):
    lines, count = [], {}
    for r in state.get("repairs") or []:
        count[r["unit"]] = count.get(r["unit"], 0) + 1
        lines.append("- Build, %s repair %d (%s): %s" % (r["unit"], count[r["unit"]], r["why"], r["reason"]))
    for r in state.get("review_repairs") or []:
        claims = "; ".join(" ".join(review.finding_line(review._find(state, k)).split()).rstrip(".") for k in r["for"])
        lines.append("- Review, repair %d (%s, %s): %s" % (r["n"], r["commit"] or "no commit",
                                                           _plural(r["files"], "file"), claims))
    for c in state.get("changes") or []:
        lines.append("- Finish, change %d (%s, %s): %s" % (c["n"], c["commit"] or "no commit",
                                                           _plural(c["files"], "file"), " ".join(c["text"].split())))
    return lines


def _tasks(state, records=()):
    how = {"red-green": "red, then green", "earlier": "done: its test passed on the work of an earlier attempt",
           "accepted": "accepted as done by you (an earlier task built it)", "guard": "guard",
           "already-true": "each acceptance test was already true: no agent start",
           "before-plan": "done before the plan (its test passed at task red, on the code of lite)"}
    from temper_lib import build  # build reads the rows of review
    return ["- %s: %s%s" % (t["id"], "guard: %s" % t.get("guard") if t.get("how") == "guard" and t.get("guard")
                            else how.get(t.get("how") or "red-green", t.get("how")),
                            "; red passed first, then failed" if build.red_passed_first(records, t["id"]) else "")
            for t in state["tasks"]]


def _commits(root, state):
    """The commits of the CLI in the order that it made them, with their titles, as git log has them."""
    lines = ["- %s %s" % (c["commit"], c["title"]) for c in state.get("commits") or []]
    if record_ignored(root, state):
        return lines + ["- no record commit: your project ignores .temper/, so this report stays in %s"
                        % os.path.relpath(store.spec_dir(root, state["slug"]), root)]
    return lines + ["- then the record commit: docs(%s): the Temper record (it holds this report)" % repo.scope(state)]


def record_ignored(root, state):
    """True when git ignores the documents of the run: then Finish makes no record commit (6.8)."""
    return repo.ignored(root, os.path.relpath(path(root, state), root))


def confirm_lines(state):
    """Each intent question that the person answered Not known yet: to confirm before the merge (6.2, 6.8)."""
    return ["%s (the run took: %s)" % (c["question"], c["took"]) for c in state.get("confirm") or []]


def _stage_seconds(state, name):
    return store.stage_seconds(state, name)


def flow(root, state, end=None):
    """(stage, what it did, seconds or None) for each stage of the run (6.8). The time of a stage is the time of
    its summary: from each start of the stage to its end, less the waits for an answer; for a change, the time of
    its agents. The last row is the total time of the run."""
    agents = state.get("agents") or []

    def of(stage):
        if stage == "finish":
            return (sum(a["seconds"] for a in agents if a["stage"] == stage),)
        return (_stage_seconds(state, stage),)

    spec = store.spec_dir(root, state["slug"])
    criteria = [i for i, _, _ in intent.criteria(_read(os.path.join(spec, "intent.md")) or "") if i]
    found = plan.parse(_read(os.path.join(spec, "plan.md")) or "")
    commits = [c for c in state.get("commits") or [] if c["title"].startswith("feat(")]
    repairs, changes = state.get("review_repairs") or [], state.get("changes") or []
    results = state.get("check_results") or []
    ran = [r for r in results if r["exit"] is not None]
    failed = [r for r in results if r["result"] == "fail"]
    check_seconds = _stage_seconds(state, "check")
    rows = [("Intent", _plural(len(criteria), "criterion").replace("criterions", "criteria")) + of("intent"),
            ("Plan", "%s, %s" % (_plural(len(found["groups"]), "group"), _plural(len(plan.tasks(found)), "task")))
            + of("plan"),
            ("Build", "%s, %s" % (_plural(len(commits), "commit"), _plural(len(state.get("acceptance") or []),
                                                                         "acceptance test"))) + of("build")]
    if state.get("route") == "lite":
        rows.pop(1)  # no plan (SPEC 9)
    if state.get("route") == "bug":
        from temper_lib import fix  # fix reads the rows of build
        text = _read(os.path.join(spec, "rca.md")) or ""
        rows = [("Root cause", _plural(len(fix.files(text)), "file")) + of("rca"),
                ("Fix", "%s, %s" % (_plural(1 if state.get("fix_commit") else 0, "commit"),
                                    _plural(len(state.get("repairs") or []), "repair"))) + of("fix")]
    found = [f for f in state["findings"] if f["source"] != "check"]  # Check has its own row
    rows += [("Review", "%s, %s" % (_plural(len(found), "finding"), _plural(len(repairs), "repair")))
             + of("review"),
             ("Check", "%d of 4 commands, %s" % (len(ran), "%d failed" % len(failed) if failed else "passed"),
             check_seconds)]
    if changes:
        rows.append(("Change", _plural(len(changes), "change")) + of("finish"))
    _, waited = words.times(state, end)
    rows.append(("You", "%s, waited %d min" % (_plural(len(state.get("answers") or []), "answer"), waited), None))
    worked, waited = words.seconds(state, end)
    rows.append(("Total", "%s: Temper worked %s, you answered in %s" % (
        terminal.duration(worked + waited), terminal.duration(worked), terminal.duration(waited)), None))
    return rows


def _width(rows):
    """The width of the stage names of the flow: 7, or the longest name (Root cause)."""
    return max([7] + [len(stage) for stage, _, _ in rows])


def _flow_lines(rows):
    lines = []
    for stage, what, seconds in rows:
        parts = [what] + ([terminal.duration(seconds)] if seconds is not None else [])
        lines.append("%-*s %s" % (_width(rows), stage, ", ".join(parts)))
    return lines


def route(state):
    """The route of the run for the report; lite says "lite: no plan" (SPEC 9)."""
    if state["route"] == "lite":
        return "lite: no plan"
    return "full (it started as lite: Make a plan)" if state.get("from_lite") else state["route"]


def report(root, state, status):
    worked, waited = words.times(state)
    lines = ["# Temper report: %s" % state["slug"], "",
             "- Request: %s" % state["request"].splitlines()[0],
             "- Date: %s" % time.strftime("%Y-%m-%d"),
             "- Status: %s" % status,
             "- Route: %s" % route(state),
             "- Branch: %s" % state.get("branch"),
             "- Time worked: %d min. Time waited: %d min." % (worked, waited)]
    allowed = ["- %s: %s in %s (your answer)" % (d["path"], "allowed" if d["answer"] == "allowed"
                                                 else "the change was removed", d["group"])
               for d in state.get("decisions") or []]
    answers = ["- %s %s: %s" % (a["at"], a["id"], a["answer"]) for a in state.get("answers") or []]
    rows = flow(root, state)
    flow_lines = ["- " + line for line in _flow_lines(rows)]
    criteria = _criteria(root, state) if state.get("route") != "bug" else [
        "The bug run has no criteria: Review judged the fix against %s." % os.path.relpath(
            os.path.join(store.spec_dir(root, state["slug"]), "rca.md"), root)]
    for title, body in (("Flow", flow_lines), ("Criteria", criteria), ("Checks", _checks(root)),
                        ("Findings", _findings(root, state)), ("Repairs", _repairs(state)),
                        ("Files that you allowed", allowed), ("Tasks", _tasks(state, ledger.records(root))),
                        ("Answers of the person", answers), ("Commits", _commits(root, state))):
        lines += ["", "## " + title, ""] + (body or ["None."])
        if title == "Flow" and status == "finished":
            lines += ["", "## For the merge request", "", "- Its text: %s (not committed: copy it)"
                      % os.path.relpath(os.path.join(store.spec_dir(root, state["slug"]), TEXT), root)]
        if title == "Flow" and confirm_lines(state):  # a reviewer reads it first (6.8)
            lines += ["", "## To confirm before the merge", ""] + ["- " + c for c in confirm_lines(state)]
    return "\n".join(lines) + "\n"


def report_step(root, state):
    """After Check: report.md, then approval 3 with its path and the summary of Check (6.8). The report is
    printed after Finish."""
    store.write_file(path(root, state), report(root, state, "waits for your approval of the result"))
    state.update({"stage": "finish", "step": "approval-3", "summary_pending": True, "show_next": []})


# Approval 3

def _ask(qid, question, options=None):
    if options is None:
        return {"id": qid, "header": "Temper", "question": question, "free_text": True}
    return {"id": qid, "header": "Temper", "question": question,
            "options": [{"label": l, "description": d} for l, d in options], "free_text": False}


def red_suite(state):
    """`fail on this branch (make test, exit 2): accepted by you` when the person accepted a failed test command of
    Check (6.8); else None."""
    for r in state.get("check_results") or []:
        found = [f for f in state["findings"] if f["source"] == "check" and f.get("check") == "test"
                 and f["status"] == "accepted"]
        if r["name"] == "test" and r["result"] == "fail" and found:
            return "fail on this branch (%s, exit %s): accepted by you" % (r["command"], r["exit"])
    return None


def current_ask(root, state):
    stop = ("Stop", "Save the run and stop. Nothing is removed.")
    if state["step"] == "approval-3-change":
        return _ask("approval-3", "What must change in the result of %s? Type it." % state["slug"])
    if state["step"] == "approval-3-more":
        return _ask("approval-3", "More for the result of %s" % state["slug"], [
            (TEACH, "A walk through the finished change. Then this question comes again."), stop])
    branch = state["branch"]
    if state["step"] == "approval-3-push":
        found = parts(root, state)
        return _ask("approval-3", "How do you push %s? Its %d groups can be one merge request, or one stacked merge "
                                  "request for each group." % (branch, len(found)), [
            (ONE, "git push -u origin %s: one merge request with each group." % branch),
            (STACKED, "Temper makes %s at the commit that ended each group, and pushes each one with %s. You open "
                      "one merge request for each part, each on top of the part before it." % (
                          ", ".join(p["branch"] for p in found[:-1]), branch)), stop])
    if state["step"] == "push-failed":
        output = state["push_output"].splitlines()[-OUTPUT_LINES:] or ["no output"]
        where = ("The record commit %s is on the branch %s." % (state["record"]["commit"], branch)
                 if state.get("record") else "The commits of the run are on the branch %s." % branch)
        return _ask("approval-3", "\n".join(["git push -u origin %s failed. %s The output of git:" % (branch, where)]
                                             + ["  " + line for line in output]), [
            (AGAIN, "Run git push -u origin %s one more time." % branch),
            (NO_PUSH, "The run ends. No new commit: the %s on %s." % (
                "record commit stays" if state.get("record") else "commits stay", branch)), stop])
    if state["step"] == "record-failed":  # the same question with no change is not asked again (6.8)
        return _ask("approval-3", "\n".join([state["finish_note"], "The commits of the run stay on the branch %s. "
                                              "The documents of the run are not committed." % branch]), [
            (NO_RECORD, "The run ends. The documents of the run stay in .temper/, not committed."), stop])
    lines = ["Approve the result of %s?" % state["slug"], "The report: %s" % os.path.relpath(path(root, state), root),
             "Nothing is pushed without your click."]  # short lines: a dialog cuts a long one
    lines += [line for line in review.protected_lines(state) if line.startswith("Change ")]
    if red_suite(state):
        lines.append("The tests of your project %s." % red_suite(state))
    if review.by_hand_line(state.get("by_hand")):
        lines.append(review.by_hand_line(state["by_hand"]))
    lines += ["Confirm before the merge: %s" % c for c in confirm_lines(state)]
    if record_ignored(root, state):
        lines.append("Your project ignores .temper/: the record of the run stays there, not committed.")
    if state.get("finish_note"):
        lines.append(state["finish_note"])
    record = {"bug": "the root cause and the report", "lite": "the intent and the report"}.get(
        state.get("route"), "the intent, the plan and the report")
    keep = ("Your project ignores .temper/, so the record of the run (%s) stays there, not committed. Then the run "
            "ends." % record if record_ignored(root, state)
            else "Temper commits the record of the run (%s), then the run ends." % record)
    options = [(FINISH, "The commits stay on the branch %s. %s" % (branch, keep)),
               (CHANGE, "Type what must change. The build agent does it as one more task; then the checks of Build, "
                        "Review and Check run again, and this question comes again."),
               (MORE, "Teach me / Stop")]
    if repo.has_origin(root):
        options.insert(1, (PUSH, "Finish, then git push -u origin %s. Temper shows the output of git, with the link "
                                 "of the remote." % branch))
    return _ask("approval-3", "\n".join(lines), options)


def choose(root, state, label):
    state["summary_pending"] = False
    if state["step"] == "approval-3-more":
        state["step"] = "teach-me"
    elif state["step"] == "push-failed":
        state["step"] = "push" if label == AGAIN else "end"
        if label == NO_PUSH:
            state["push_result"] = "not pushed: you chose Finish with no push"
            _end(root, state)
    elif state["step"] == "record-failed":
        state["record"] = None
        _end(root, state)
    elif state["step"] == "approval-3-push":
        store.stamp(state, "finish-start")
        state["step"], state["push"], state["stacked"] = "finish", True, label == STACKED
    elif label == MORE:
        state["step"] = "approval-3-more"
    elif label == CHANGE:
        state["step"] = "approval-3-change"
    elif label == PUSH and len(parts(root, state)) > 1:  # stacked merge requests can be asked (6.8)
        state["step"] = "approval-3-push"
    elif label in (FINISH, PUSH):
        store.stamp(state, "finish-start")
        state["step"], state["push"] = "finish", label == PUSH


def change(state, text):
    """The typed text goes to the build agent as one more task (6.8). Its commit is fix(<slug>): change <n>."""
    changes = state.setdefault("changes", [])
    changes.append({"n": len(changes) + 1, "text": text.strip(), "commit": None, "files": 0})
    state.update({"stage": "review", "step": "change-agent", "last_fix": "change", "summary_pending": False,
                  "finish_note": None, "agent_started": False, "agent_note": None, "attempts": 0, "show_next": []})


# The end

def finish_step(root, state):
    """The record commit; then the summary of Finish, and the run ends. A project that ignores .temper/ gets no
    record commit: the documents stay there (6.8)."""
    store.write_file(path(root, state), report(root, state, "finished"))
    if record_ignored(root, state):
        state["record"], state["record_ignored"] = None, True
        if state.get("push"):
            _push(root, state)
        else:
            _end(root, state)
        return
    spec = store.spec_dir(root, state["slug"])
    paths = [os.path.relpath(os.path.join(spec, n), root) for n in DOCUMENTS if os.path.exists(os.path.join(spec, n))]
    sha, output = repo.commit(root, paths, "docs(%s): the Temper record" % repo.scope(state))
    if sha is None:
        store.write_file(path(root, state), report(root, state, "the record commit failed; waits for your answer"))
        state["finish_note"] = "The record commit failed: %s" % git_line(output)
        state["step"], state["summary_pending"] = "record-failed", False
        return
    state["record"] = {"commit": sha, "files": len(paths)}
    if state.get("push"):
        _push(root, state)
    else:
        _end(root, state)


def git_line(output):
    """The line of git that says why: the first with error: or fatal:, else the last that is not a hint: (6.8)."""
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    found = [line for line in lines if line.startswith(("error:", "fatal:"))]
    plain = [line for line in lines if not line.startswith("hint:")]
    return (found or plain[-1:] or ["no output"])[0]


def draft_options(title, target):
    """The push options that ask the server to open the request as a draft (6.8). A server that does not know
    them refuses them, and the push runs again with none: git only, no tool of a host (principle 4)."""
    options = ["merge_request.create", "merge_request.draft", "merge_request.title=%s" % " ".join(title.split())]
    return options + (["merge_request.target=%s" % target] if target else [])


def options_refused(output):
    return "does not support push options" in output


def _push_draft(root, branch, title, target):
    """(ok, the output, drafted): the push with the draft options, else the push with none."""
    ok, output = repo.push(root, branch, draft_options(title, target))
    if not ok and options_refused(output):
        ok, output = repo.push(root, branch)
        return ok, output, False
    return ok, output, ok


def _push(root, state):
    """git push of the branch; with stacked, first each part at the commit that ended its group (6.8). Each
    request is a draft by default (the owner, 2026-12-08)."""
    found = parts(root, state) if state.get("stacked") else []
    title = "%s: %s" % (repo.scope(state), _title(root, state))
    results = []
    for p in found[:-1]:
        made = repo.git(root, "branch", "-f", p["branch"], p["commit"])
        ok, output, drafted = (_push_draft(root, p["branch"], "%s (part %d of %d)" % (title, p["n"], len(found)),
                                           p["base"] if p["n"] > 1 else None)
                               if made.returncode == 0 else (False, made.stderr.strip(), False))
        if not ok:
            state["push_output"], state["step"] = output, "push-failed"
            return
        results.append((p, output, drafted))
    last = found[-1] if found else None
    ok, output, drafted = _push_draft(root, state["branch"], "%s (part %d of %d)" % (title, last["n"], len(found))
                                      if last else title, last["base"] if last else None)
    if not ok:
        state["push_output"], state["step"] = output, "push-failed"
        return
    state["drafted"] = drafted
    if not found:
        state["push_result"] = pushed_lines(state["branch"], output, drafted)
    else:
        results.append((last, output, drafted))
        state["push_result"] = "\n".join("part %d of %d, base %s: %s" % (
            p["n"], len(found), p["base"], pushed_lines(p["branch"], out, d)) for p, out, d in results)
    _end(root, state)


def parts(root, state):
    """The parts of stacked merge requests: one for each group with a commit, in the order of the commits. Part k
    is <branch>-part-<k> at the commit that ended group k; the last part is the branch itself. [] when a group has
    no commit, or a group ended after a later one (6.8)."""
    groups = [g for g in state.get("groups") or [] if g.get("commit")]
    order = [c["commit"] for c in state.get("commits") or []]
    if len(groups) < 2 or state.get("route") in ("lite", "bug") or any(g["commit"] not in order for g in groups):
        return []
    places = [order.index(g["commit"]) for g in groups]
    if places != sorted(places):
        return []
    out, base = [], repo.default_branch(root)
    for n, g in enumerate(groups, 1):
        last = n == len(groups)
        name = state["branch"] if last else "%s-part-%d" % (state["branch"], n)
        out.append({"n": n, "group": g["id"], "title": g.get("title") or "", "commit": g["commit"], "branch": name,
                    "base": base})
        base = name
    return out


def pushed_lines(branch, output, drafted=False):
    """The lines of a push that passed: where it went, then each link of the remote, with no prefix of git (6.8).
    After a push that opened a draft, a link that is not a link to open a new request is `draft: <link>`."""
    links = []
    for line in output.splitlines():
        found = re.search(r"https?://\S+", line) if line.strip().startswith("remote:") else None
        if found and found.group(0) not in links:
            links.append(found.group(0))
    links = ["draft: " + l if drafted and not re.search(r"/new\b", l) else l for l in links]
    return "\n".join(["pushed to origin/%s" % branch] + links)


def merge_link(state):
    """The link of the remote to open a merge request or a pull request, from the output of the push; else None."""
    for line in (state.get("push_result") or "").splitlines():
        if line.startswith("draft: http"):
            return line[len("draft: "):]
        if line.startswith("http") and ("/merge_requests/new" in line or "/pull/new/" in line):
            return line
    return None


def push_step(root, state):
    """Push again, after a push that failed."""
    _push(root, state)


def _end(root, state):
    """The summary of Finish, with the flow and the path of report.md (6.8)."""
    store.stamp(state, "finish-done")
    store.write_file(os.path.join(store.spec_dir(root, state["slug"]), TEXT), merge_text(root, state))
    state["end_text"], state["step"] = summary(root, state), "end"


def _title(root, state):
    """The title of the run: the level 1 heading of intent.md (with no `Intent:`) or of rca.md."""
    spec = store.spec_dir(root, state["slug"])
    for name in ("intent.md", "rca.md"):
        for line in (_read(os.path.join(spec, name)) or "").splitlines():
            if line.startswith("# "):
                return re.sub(r"^Intent:\s*", "", line[2:].strip())
    return state["slug"]


def merge_text(root, state):
    """The text of the merge request (6.8): written from the documents of the run, for the person to copy."""
    spec = store.spec_dir(root, state["slug"])
    doc = _read(os.path.join(spec, "intent.md" if state.get("route") != "bug" else "rca.md")) or ""
    if state.get("route") == "bug":
        summary_lines = ["- %s: %s" % (name, " ".join(l.strip() for l in intent.section(doc, name) or [] if l.strip()))
                         for name in ("Symptom", "Root cause", "Proposed fix") if intent.section(doc, name)]
    else:
        summary_lines = [l for l in intent.section(doc, "Summary") or [] if l.strip()]
    record = ("committed in %s" % state["record"]["commit"] if state.get("record") else "not committed")
    lines = ["# %s: %s" % (repo.scope(state), _title(root, state)), "",
             "- Request: %s" % state["request"].splitlines()[0],
             "- Branch: %s" % state.get("branch"),
             "- The record of the run: %s (%s)" % (os.path.relpath(spec, root), record), "",
             "## Summary", ""] + (summary_lines or ["None."])
    found = parts(root, state) if state.get("stacked") else []
    if found:
        lines += ["", "## Parts", "", "Open one merge request for each part, in this order. Each one targets the part "
                  "before it.", ""]
        lines += ["- Part %d of %d: %s, target %s: %s %s" % (p["n"], len(found), p["branch"], p["base"], p["group"],
                                                            p["title"]) for p in found]
    lines += ["", "## Changes", ""] + ["- %s" % c["title"] for c in state.get("commits") or []]
    criteria = _criteria(root, state) if state.get("route") != "bug" else [
        "Review judged the fix against the root cause, and its test fails without the fix."]
    lines += ["", "## How it is proved", ""] + criteria
    if confirm_lines(state):
        lines += ["", "## To confirm before the merge", ""] + ["- " + c for c in confirm_lines(state)]
    left = [f for f in state.get("findings") or [] if f["status"] in ("open", "accepted")]
    lines += ["", "## Open points", ""] + (["- #%d [%s] %s: %s" % (
        f["number"], f["level"], f["claim"], "accepted: %s" % f["reason"] if f["status"] == "accepted"
        else "left open") for f in left] or ["None."])
    lines += ["", "## Tests", ""] + ([l for l in _checks(root) if l.startswith("- [") and "] Check: " in l]
                                     or ["None."])
    return "\n".join(lines) + "\n"


def _seconds(state):
    return store.stage_seconds(state, "finish", last=True)


def summary(root, state):
    rows = flow(root, state)
    details = [("Flow", [p for line in _flow_lines(rows) for p in terminal.wrap(line, _width(rows) + 1)]),
               ("Branch", [state["branch"]])]
    if red_suite(state):
        details.append(("Tests", terminal.wrap(red_suite(state), 0)))
    if state.get("push_result"):
        details.append(("Push", [p for line in state["push_result"].splitlines()[-OUTPUT_LINES:]  # a link stays whole
                                 for p in ([line] if "://" in line else terminal.wrap(line, 2))]))
    if confirm_lines(state):
        details.append(("Confirm", [p for c in confirm_lines(state) for p in terminal.wrap(c, 0)]))
    details.append(("Report", terminal.wrap(os.path.relpath(path(root, state), root), 0)))
    spec = os.path.relpath(store.spec_dir(root, state["slug"]), root)
    made = ("commit %s: the Temper record (%s)" % (state["record"]["commit"], _plural(state["record"]["files"], "file"))
            if state.get("record") else "no record commit: your project ignores .temper/, so the record stays in "
            "%s/" % spec if state.get("record_ignored") else "no record commit: you chose Finish with no record commit")
    made = terminal.wrap(made, 0)  # a long path goes on the next line
    text = os.path.relpath(os.path.join(store.spec_dir(root, state["slug"]), TEXT), root)
    if state.get("stacked") and state.get("drafted"):
        after = ("Each part is a draft request. Mark each one ready for review in the order of Push. Their text: %s"
                 % text)
    elif state.get("stacked"):
        after = "Open one merge request for each part, as a draft, in the order of Push. Their text: %s" % text
    elif state.get("drafted") and merge_link(state):
        after = "The merge request is a draft. Mark it ready for review when you want a reviewer. Its text: %s" % text
    elif merge_link(state):
        after = "Open the merge request as a draft:\n%s\nIts text: %s" % (merge_link(state), text)
    else:
        after = "Open a merge request as a draft, with the text in %s" % text
    if confirm_lines(state):
        after = "Confirm the answers above before the merge.\n" + after
    return terminal.summary("Finish", *(terminal.stage_number(state, "finish") + (None, None)), _seconds(state), made, [], details,
                            after)
