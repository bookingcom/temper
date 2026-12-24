"""The Finish stage: report.md, approval 3, the push.

The CLI writes report.md and prints it. Approval 3 has the summary of Check in its question. Finish makes no
commit of its own: the documents of the run stay in .temper/, which git ignores. Then the run ends and the lock
goes.
"""
import json
import os
import re
import time

from temper_lib import (check, config, detect, events, gates, host, intent, ledger, picture, plan, planreview, repo, review,
                        stack, store,
                        terminal, verify, words)

QUESTIONS = ("approval-3", "approval-3-more", "approval-3-change", "approval-3-push", "push-failed")
FINISH, PUSH, CHANGE, MORE, TEACH = "Finish", "Finish and push", "Change", "More", "Teach me"
BACK = "Back to the approval"
AGAIN, NO_PUSH = "Push again", "Finish with no push"
ONE, STACKED = "One branch", "One branch for each group"
TEXT = "merge-request.md"  # the text of the merge request, not committed
BODY = "merge-request-body.md"  # the text of the request agent in the form of the template, with no footer
OWN = "Use the text of Temper"  # at agent-failed of the request agent: the text of Temper, no agent starts
MR_TEMPLATES = "." + "git" + "lab/merge_request_templates"  # the folder of the merge request templates (R2: the
# name of the host is not written whole in the repository)
TEMPLATES = (MR_TEMPLATES + "/Default.md", ".github/pull_request_template.md",
             ".github/PULL_REQUEST_TEMPLATE.md", "docs/pull_request_template.md")  # exact paths only
OUTPUT_LINES = 12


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
        fixed = c and not (c["implemented"] and c["test_proves_it"]) and review.criterion_repair(state, ident)
        if fixed:
            seen = "implemented, and the test proves it, after %s" % fixed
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


def _checks(root, stages=None):
    lines = []
    for r in [r for r in gates.rows(root) if stages is None or r["stage"] in stages]:
        stage = r["stage"][0].upper() + r["stage"][1:]
        lines.append("- [%s] %s: %s%s" % (r["result"], stage, r["check"], " (accepted by you)"
                                            if r["accepted"] and r["result"] == "fail" else ""))
    return lines


def _findings(root, state):
    levels = review._levels(root)
    return ["- %s: %s" % (" ".join(review.finding_line(f).split()).rstrip("."), review._status(f, levels))
            for f in state["findings"]]


def _stage_of(repair):
    """Review or Check: the stage of a repair of the findings (a real run, 2026-12-16: a repair of Check showed as
    a repair of Review)."""
    return "Check" if repair.get("stage") == "check" else "Review"


def _short(f):
    """#n [level] and the title of a finding (or its claim, cut at a word): the line of a repair."""
    if f is None:
        return "?"
    level = "check" if f.get("source") == "check" else f.get("level")
    mark = {"proven": ", proven", "confirmed": ", confirmed", "not-confirmed": ", not confirmed"}.get(f.get("verify"), "")
    where = "%s:%s " % (f["file"], f["line"]) if f.get("file") and f.get("line") else ("%s " % f["file"] if f.get("file")
                                                                                   else "")
    return "#%d [%s%s] %s%s" % (f["number"], level, mark, where, terminal.short(f.get("title") or f.get("claim") or "", 90))


def _repairs(state):
    lines, count = [], {}
    for r in state.get("repairs") or []:
        count[r["unit"]] = count.get(r["unit"], 0) + 1
        lines.append("- Build, %s repair %d (%s): %s" % (r["unit"], count[r["unit"]], r["why"], r["reason"]))
    for before, r in [(True, r) for r in state.get("replanned_repairs") or []] + [
            (False, r) for r in state.get("review_repairs") or []]:
        claims = "; ".join(_short(review._find(state, k)) for k in r["for"])  # the full text is in Findings
        lines.append("- %s%s, repair %d (%s, %s): %s" % (_stage_of(r), " before the new plan" if before else "", r["n"],
                                                       r["commit"] or "no commit", _plural(r["files"], "file"), claims))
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
                            ("; red passed first, then failed" if build.red_passed_first(records, t["id"]) else "")
                            + ("; " + build.RECOVERED[4:] if t.get("red_recovered")
                               and (t.get("how") or "red-green") == "red-green" else ""))
            for t in state["tasks"]]


def _commits(root, state):
    """The commits of the CLI in the order that it made them, with their titles, as git log has them."""
    lines = ["- %s %s" % (c["commit"], c["title"]) for c in state.get("commits") or []]
    return lines + ["- no commit of the record: this report and the documents of the run stay in %s, not committed"
                    % os.path.relpath(store.spec_dir(root, state["slug"]), root)]


def loop_lines(state):
    """Each loop of the run, counted from the state, with no model: each start of an agent again after a failed
    check (at most 2 starts, then a question), each repair, and each move back to an earlier stage."""
    lines = ["%s: %s %s" % (agent, _plural(n, "start"), "to prove the blocking findings" if agent == "verify"
                            else "again after a failed check") for agent, n in sorted((state.get("loops") or {}).items())]
    if state.get("repairs"):
        lines.append("Build: %s" % _plural(len(state["repairs"]), "repair"))
    of_check = [r for r in state.get("review_repairs") or [] if _stage_of(r) == "Check"]
    of_review = len(state.get("review_repairs") or []) - len(of_check) + len(state.get("replanned_repairs") or [])
    if of_review:
        lines.append("Review: %s" % _plural(of_review, "repair"))
    if of_check:
        lines.append("Check: %s" % _plural(len(of_check), "repair"))
    again = len([r for r in state.get("plan_reviews") or [] if r.get("round", 1) > 1])
    if again:
        lines.append("Plan: %s again after the review of the plan" % _plural(again, "start"))
    if state.get("replans"):
        lines.append("back to Plan: %s (your answer)" % _plural(state["replans"], "time"))
    if state.get("changes"):
        lines.append("back to Build at approval 3: %s (your answer)" % _plural(len(state["changes"]), "change"))
    return lines


def _plan_reviews(state):
    """Each review of the plan, with each of its findings whole: the person read them at the approval of the plan."""
    out = []
    for r in state.get("plan_reviews") or []:
        out.append("- Review %d of the plan%s: %s" % (r["n"], " (you asked for it at the approval of the plan)"
                                                     if r.get("asked") else "", _plural(len(r["findings"]), "finding")))
        out += ["  - %s: %s" % (planreview.line(f), f["claim"]) for f in r["findings"]]
    if state.get("plan_review_skipped"):
        out.append("- The review of the plan did %s." % state["plan_review_skipped"])
    return out


def choices(state):
    """How often the person chose each option, by question: the label up to its first colon. A typed text, a path,
    a finding and the answer of an intent question do not leave the report."""
    counts = {}
    for a in state.get("answers") or []:
        label, kind = a["answer"], a.get("kind")
        choice = ("typed" if kind == "typed" else "answered" if a["id"] == "intent-question"
                  else "finding" if kind == "finding" else re.sub(r"[^a-z0-9]+", "-", label.split(":")[0].lower()))
        key = "%s/%s" % (a["id"], choice.strip("-"))
        counts[key] = counts.get(key, 0) + 1
    return ",".join("%s:%d" % (k, n) for k, n in sorted(counts.items())) or "none"


def tests_changed(state):
    """Each acceptance test that the acceptance agent wrote again in Build, with the reason that the person typed."""
    return ["- %s: written again in %s, for the reason of the person: %s"
            % (c["path"], c["group"], " ".join((c.get("why") or "").split())) for c in state.get("acceptance_changes")
            or []]


def _changed_files(root, state):
    out = repo.git(root, "diff", "--name-only", "--diff-filter=d", "%s..HEAD" % state.get("base"))
    return out.stdout.split() if out.returncode == 0 and state.get("base") else []


def risk_lines(root, state):
    """The section Risk, from the state, git and the config, with no model: the changed files of
    autonomy.park-on-touch, the changed files that are not a test that this run knows (the acceptance tests, the
    proof tests, a test file that a report names), the open and accepted
    findings, the checks that were not measured, and the acceptance tests that changed."""
    changed = _changed_files(root, state)
    known = {e["path"] for e in state.get("acceptance") or []} | {f["proof"]["path"] for f in state.get("findings")
                                                                    or [] if f.get("proof")}
    known |= {p for r in ledger.records(root) for p in r.get("files") or []}
    # Known tests: the acceptance tests, the proofs and each file that a test report names. Temper does not guess a
    # test from the words of a test command.
    by = lambda status: ", ".join("%s %d" % (l, n) for l, n in ((l, len([f for f in state.get("findings") or [] if (  # noqa: E731
        f["status"], f.get("level")) == (status, l)])) for l in LEVELS) if n)
    items = [("Changed files of autonomy.park-on-touch", ", ".join(plan.protected(root, changed))),
             ("Changed files that are not a test that this run knows", "%d of %d" % (
                 len([p for p in changed if p not in known]), len(changed)) if set(changed) - known else ""),
             ("Findings", "; ".join(w for w in ("open " + by("open") if by("open") else "",
                                                "accepted " + by("accepted") if by("accepted") else "") if w)),
             ("Checks that were not measured", ", ".join(r["name"] for r in state.get("check_results") or []
                                                         if r["result"] == "not measured")),
             ("Acceptance tests that changed", ", ".join(c["path"] for c in state.get("acceptance_changes") or []))]
    if not any(v for _, v in items):
        return ["- Temper sees no risk: the run changed no file of autonomy.park-on-touch and no file that is not a "
                "test, no finding is open or accepted, each check was measured, and no acceptance test changed."]
    return ["- %s: %s" % (k, v or "none") for k, v in items]


def confirm_lines(state):
    """Each intent question that the person answered Not known yet: to confirm before the merge."""
    return ["%s (the run took: %s)" % (c["question"], c["took"]) for c in state.get("confirm") or []]


def _stage_seconds(state, name):
    return store.stage_seconds(state, name)


def flow(root, state, end=None):
    """(stage, what it did, seconds or None) for each stage of the run. The time of a stage is the time of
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
    commits = [c for c in state.get("commits") or [] if c.get("kind") == "group"]
    repairs, changes = state.get("review_repairs") or [], state.get("changes") or []
    results = state.get("check_results") or []
    ran = [r for r in results if r["exit"] is not None]
    failed = [r for r in results if r["result"] == "fail" and not r.get("guard")]  # a failed command
    rows_failed = [r for r in results if r["result"] == "fail" and r.get("guard")]  # a failed row of git and reports
    check_repairs = [r for r in repairs if _stage_of(r) == "Check"]
    repairs = [r for r in repairs if _stage_of(r) != "Check"]
    check_seconds = _stage_seconds(state, "check")
    rows = [("Intent", _plural(len(criteria), "criterion").replace("criterions", "criteria")) + of("intent"),
            ("Plan", "%s, %s" % (_plural(len(found["groups"]), "group"), _plural(len(plan.tasks(found)), "task")))
            + of("plan"),
            ("Build", "%s, %s" % (_plural(len(commits), "commit"), _plural(len(state.get("acceptance") or []),
                                                                         "acceptance test"))) + of("build")]
    if state.get("route") == "lite":
        rows.pop(1)  # no plan
    if state.get("route") == "bug":
        from temper_lib import fix  # fix reads the rows of build
        text = _read(os.path.join(spec, "rca.md")) or ""
        rows = [("Root cause", _plural(len(fix.files(text)), "file")) + of("rca"),
                ("Fix", "%s, %s" % (_plural(1 if state.get("fix_commit") else 0, "commit"),
                                    _plural(len(state.get("repairs") or []), "repair"))) + of("fix")]
    found = [f for f in state["findings"] if f["source"] != "check"]  # Check has its own row
    rows += [("Review", "%s, %s" % (_plural(len(found), "finding"), _plural(len(repairs), "repair")))
             + of("review"),
             ("Check", "%d of 4 commands, %s%s%s" % (
                 len(ran), "%d failed" % len(failed) if failed else "passed",
                 ", %s failed" % _plural(len(rows_failed), "row") if rows_failed else "",
                 ", %s" % _plural(len(check_repairs), "repair") if check_repairs else ""), check_seconds)]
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
    """The route of the run for the report; lite says "lite: no plan"."""
    if state["route"] == "lite":
        return "lite: no plan"
    return "full (it started as lite: Make a plan)" if state.get("from_lite") else state["route"]


def source_lines(root):
    """The line of the report that names the file of each key that the user file may hold (B6): nothing hidden."""
    found = config.sources(root)
    return ["- Config of the person: %s" % "; ".join("%s from the %s" % (k, v) for k, v in sorted(found.items()))] \
        if found else []


def report(root, state, status):
    worked, waited = words.times(state)
    lines = ["# Temper report: %s" % state["slug"], "",
             "- Request: %s" % state["request"].splitlines()[0],
             "- Date: %s" % time.strftime("%Y-%m-%d"),
             "- Status: %s" % status,
             "- Route: %s" % route(state),
             "- Branch: %s" % state.get("branch"),
             "- Review guidelines: %s" % (", ".join(state.get("guidelines") or []) or "none"),
             "- Time worked: %d min. Time waited: %d min." % (worked, waited)]
    lines += source_lines(root) + ["- " + w for w in [events.report_line(state)] if w]
    lines += ["- No picture: %s" % state["no_picture"]] if state.get("no_picture") else []
    lines += ["- Labels of %s: %s" % (d["branch"], d["labels"]) for d in state.get("described") or [] if d.get("labels")]
    gap = words.gap_line(state, ledger.records(root))
    if gap:
        lines.append(gap)
    allowed = ["- %s: %s in %s (your answer)" % (d["path"], "allowed" if d["answer"] == "allowed"
                                                 else "the change was removed", d["group"])
               for d in state.get("decisions") or []]
    answers = ["- %s %s: %s" % (a["at"], a["id"], a["answer"]) for a in state.get("answers") or []]
    rows = flow(root, state)
    flow_lines = ["- " + line for line in _flow_lines(rows)]
    criteria = _criteria(root, state) if state.get("route") != "bug" else [
        "The bug run has no criteria: Review judged the fix against %s." % os.path.relpath(
            os.path.join(store.spec_dir(root, state["slug"]), "rca.md"), root)]
    unset = check.unset_names(state)
    measured = (["", "Not measured: " + " ".join(detect.how_to_set(root, unset)[:1])] +
                ["", "How to measure it:", ""] + ["    " + line for line in detect.how_to_set(root, unset)[1:]]
                if unset else [])
    for title, body in (("Flow", flow_lines), ("Time", words.time_table(state, ledger.records(root))),
                        ("Criteria", criteria), ("Checks", _checks(root) + measured),
                        ("Review of the plan", _plan_reviews(state)),
                        ("Risk", risk_lines(root, state)),
                        ("Findings", _findings(root, state) + verify.report_lines(state)), ("Repairs", _repairs(state)),
                        ("Loops", ["- " + line for line in loop_lines(state)]), ("Files that you allowed", allowed),
                        ("Acceptance tests written again", tests_changed(state)), ("Tasks", _tasks(state, ledger.records(root))),
                        ("Answers of the person", answers), ("Commits", _commits(root, state))):
        lines += ["", "## " + title, ""] + (body or ["None."])
        if title == "Flow" and status == "finished":
            lines += ["", "## For the merge request", "", "- Its text: %s (not committed: copy it)"
                      % os.path.relpath(os.path.join(store.spec_dir(root, state["slug"]), TEXT), root)]
        if title == "Flow" and confirm_lines(state):  # a reviewer reads it first
            lines += ["", "## To confirm before the merge", ""] + ["- " + c for c in confirm_lines(state)]
    return "\n".join(lines) + "\n"


def report_step(root, state):
    """After Check: report.md and merge-request.md, so that the person reads both at approval 3. With a template of
    the project, the request agent first writes merge-request.md in its form. The report is printed after Finish."""
    store.write_file(path(root, state), report(root, state, "waits for your approval of the result"))
    store.write_file(text_path(root, state), merge_text(root, state))
    state["templated"] = False
    step = "request-agent" if template(root) else "approval-3"
    # Finish starts here, before the request agent and approval 3: a reader of the events sees the question of
    # approval 3 inside Finish (a real bridge, 2026-12-21: stage_start of finish came after the answer).
    store.stamp(state, "finish-start")
    state.update({"stage": "finish", "step": step, "summary_pending": True, "show_next": [], "attempts": 0,
                  "agent_started": False, "agent_note": None})


# The text of the request in the form of the template of the project

def text_path(root, state):
    return os.path.join(store.spec_dir(root, state["slug"]), TEXT)


def _exact(root, rel):
    """True when the file is there with this exact name: a disk that ignores case finds another name too."""
    folder, name = os.path.split(os.path.join(root, rel))
    return os.path.isdir(folder) and name in os.listdir(folder) and os.path.isfile(os.path.join(folder, name))


def template(root):
    """The template of the request of the project, by exact path only, or None: Default.md of MR_TEMPLATES, else the
    one file of that folder; then the GitHub paths."""
    if _exact(root, TEMPLATES[0]):
        return TEMPLATES[0]
    folder = os.path.join(root, MR_TEMPLATES)
    files = sorted(f for f in os.listdir(folder) if os.path.isfile(os.path.join(folder, f))) \
        if os.path.isdir(folder) else []
    if len(files) == 1:
        return os.path.join(MR_TEMPLATES, files[0])
    return next((rel for rel in TEMPLATES[1:] if _exact(root, rel)), None)


def _heading(line):
    return re.match(r"^#{1,6}\s+\S", line.strip()) is not None


def template_problems(template_text, text):
    """The form of merge-request.md against the template: each heading line of the template is in the text, in its
    order; no other line of the template stays as it is (a placeholder, a comment, a check box). A line with no
    letter or digit (a rule) and a table row (its header) may stay."""
    body = [line.strip() for line in text.splitlines()]
    lines = [line.strip() for line in template_text.splitlines() if line.strip()]
    problems, at = [], 0
    for h in [line for line in lines if _heading(line)]:
        if h in body[at:]:
            at = body.index(h, at) + 1
        else:
            problems.append('the heading line "%s" of the template is not in merge-request.md, in its order' % h)
    kept = set(body)
    left = []
    for line in lines:
        if not _heading(line) and not line.startswith("|") and re.search(r"\w", line) and line in kept \
                and line not in left:
            left.append(line)
    problems += ['the line "%s" of the template stays as it is: write the fact of the run in its place' % line
                 for line in left]
    return problems


def _footer(line):
    return "Made with [Temper]" in line or line.startswith("<!-- temper ")


def request_prompt(root, state, head, tail):
    spec = store.spec_dir(root, state["slug"])
    doc = os.path.join(spec, "intent.md" if state.get("route") != "bug" else "rca.md")
    lines = head + ["Your work: write the text of the merge request of the run in the form of the template of the "
                    "project.",
                    "The template: %s. Keep each heading line of it, as it is and in its order. In place of each "
                    "other line (a placeholder, a comment, a check box) write the facts of the run. Leave out a part "
                    "that has no fact, but keep its heading." % os.path.join(root, template(root)),
                    "The facts: the report %s, %s, and the text of Temper %s. Its section How it is proved lists the "
                    "runs of the ledger: each acceptance test and the test command, with the count of tests and the "
                    "result. Put them in the part of the template about tests. Use only facts of these files." % (
                        path(root, state), doc, text_path(root, state)),
                    "Write the file %s in place of the text of Temper. Write no footer and no section How it "
                    "works: Temper adds the picture of the change, its line Made with Temper and the facts of the run. "
                    "Change no other file." % text_path(root, state)]
    return "\n".join(lines + tail)


def agent_action(root, state, head, tail):
    if not state.get("agent_started"):
        state["agent_started"] = True
        store.stamp(state, "request-start")
        store.save_state(root, state)
    where = "Finish · the text of the request in the form of %s" % template(root)
    return {"show": terminal.start_line(where, "request", terminal.model("request"), state=state),
            "action": "agent", "agent": {"name": "request", "prompt": request_prompt(root, state, head, tail)}}


def request_done(root, state):
    """The reasons that merge-request.md does not follow the template, or []. With none: its text, with no footer,
    is the body, and the CLI adds its own footer; then approval 3."""
    state["agent_started"] = False
    rel = template(root)
    text = _read(text_path(root, state))
    if rel is None:  # the template is gone: the text of Temper
        use_own(root, state)
        return []
    if not text:
        return ["merge-request.md does not exist: write it in the form of %s" % rel]
    problems = template_problems(_read(os.path.join(root, rel)) or "", text)
    if problems:
        return problems
    body = "\n".join(line for line in text.rstrip("\n").splitlines() if not _footer(line)).rstrip()
    body = re.sub(r"\n---\s*$", "", body)  # the rule of a footer that the agent wrote
    store.write_file(os.path.join(store.spec_dir(root, state["slug"]), BODY), body + "\n")
    state["templated"] = True
    store.stamp(state, "request-done")
    store.write_file(text_path(root, state), request_text(root, state))
    state.update({"step": "approval-3", "attempts": 0, "agent_note": None})
    return []


def use_own(root, state):
    """Use the text of Temper, at agent-failed of the request agent: merge-request.md in the form of Temper."""
    state["templated"] = False
    store.write_file(text_path(root, state), merge_text(root, state))
    for key in ("failed_reasons", "failed_agent", "failed_what"):
        state.pop(key, None)
    state.update({"stage": "finish", "step": "approval-3", "attempts": 0, "agent_started": False,
                  "agent_note": None, "summary_pending": True})


def request_text(root, state):
    """The text of the request: the body of the request agent with the footer of the CLI, or the text of Temper."""
    body = _read(os.path.join(store.spec_dir(root, state["slug"]), BODY)) if state.get("templated") else None
    if not body:
        return merge_text(root, state)
    return "\n".join([body.rstrip("\n")] + picture.section(root, state) + [""] + attribution(root, state)) + "\n"


# Approval 3

_ask = terminal.ask


def red_suite(state):
    """`fail on this branch (make test, exit 2): accepted by you` when the person accepted a failed test command of
    Check; else None."""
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
            (TEACH, "A walk through the finished change. Then this question comes again."),
            (BACK, "The approval of the result comes again. Nothing changes."), stop])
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
        where = "The commits of the run are on the branch %s." % branch
        what = state.get("push_what") or "git push"
        head = ("git push -u origin %s failed. %s The output of git:" % (branch, where) if what == "git push"
                else "The push of %s stopped at %s. %s" % (branch, what, where))
        return _ask("approval-3", "\n".join([head] + ["  " + line for line in output]), [
            (AGAIN, "Make the parts and their builds again, then run git push -u origin %s." % branch
             if state.get("stacked") else "Run git push -u origin %s one more time." % branch),
            (NO_PUSH, "The run ends. No new commit: the commits stay on %s." % branch), stop])
    lines = ["Approve the result of %s?" % state["slug"], "The report: %s" % os.path.relpath(path(root, state), root),
             "The text of the request: %s%s" % (os.path.relpath(text_path(root, state), root),
                                                " (in the form of %s)" % template(root) if state.get("templated")
                                                else ""),
             "Nothing is pushed without your click."]  # short lines: a dialog cuts a long one
    lines += review.protected_lines(state, ("change",))
    if red_suite(state):
        lines.append("The tests of your project %s." % red_suite(state))
    if review.by_hand_line(state.get("by_hand")):
        lines.append(review.by_hand_line(state["by_hand"]))
    lines += ["Confirm before the merge: %s" % c for c in confirm_lines(state)]
    if state.get("finish_note"):
        lines.append(state["finish_note"])
    record = {"bug": "the root cause and the report", "lite": "the intent and the report"}.get(
        state.get("route"), "the intent, the plan and the report")
    keep = "The record of the run (%s) stays in .temper/, not committed. Then the run ends." % record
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
        state["step"] = "approval-3" if label == BACK else "teach-me"
    elif state["step"] == "push-failed":
        state["step"] = "push" if label == AGAIN else "end"
        if label == NO_PUSH:
            state["push_result"] = "not pushed: you chose Finish with no push"
            _end(root, state)
    elif state["step"] == "approval-3-push":
        state["step"], state["push"], state["stacked"] = "finish", True, label == STACKED
    elif label == MORE:
        state["step"] = "approval-3-more"
    elif label == CHANGE:
        state["step"] = "approval-3-change"
    elif label == PUSH and len(parts(root, state)) > 1:  # stacked merge requests can be asked
        state["step"] = "approval-3-push"
    elif label in (FINISH, PUSH):
        state["step"], state["push"] = "finish", label == PUSH


def change(state, text):
    """The typed text goes to the build agent as one more task. Its commit is fix(<slug>): change <n>."""
    changes = state.setdefault("changes", [])
    changes.append({"n": len(changes) + 1, "text": text.strip(), "commit": None, "files": 0})
    state.update({"stage": "review", "step": "change-agent", "last_fix": "change", "summary_pending": False,
                  "finish_note": None, "agent_started": False, "agent_note": None, "attempts": 0, "show_next": []})


# The end

def finish_step(root, state):
    """The summary of Finish, after the push when the person chose it; then the run ends. Finish makes no commit:
    the documents of the run stay in .temper/, which git ignores."""
    store.write_file(path(root, state), report(root, state, "finished"))
    if state.get("push"):
        _prepare(root, state)
    else:
        _end(root, state)


def _failed_push(state, what, lines):
    state["push_output"], state["push_what"], state["step"] = "\n".join(lines), what, "push-failed"


def _prepare(root, state):
    """Before the push: the text of each request, then for stacked requests the parts (made again when a repair
    changed a file of an earlier group), and one build of each part alone, one part at each step."""
    state.pop("push_parts", None)
    store.write_file(text_path(root, state), request_text(root, state))
    found = parts(root, state) if state.get("stacked") else []
    if found and stack.needed(root, state, found):
        found, reason = stack.rebuild(root, state, found)
        if found is None:
            _failed_push(state, "the parts", ["Temper could not make one part for each group: %s." % reason,
                                              "Choose Push again after a repair, or Finish with no push."])
            return
    for p in found:
        p["of"] = len(found)
        store.write_file(_part_text(root, state, p), merge_text(root, state, p))
    state["push_parts"], state["part_queue"] = found, [p["n"] for p in found[:-1]]
    state["part_lines"] = []
    state["step"] = "part-build" if state["part_queue"] else "push-now"


def _part_text(root, state, p):
    return os.path.join(store.spec_dir(root, state["slug"]), "merge-request-part-%d.md" % p["n"])


def part_build_step(root, state):
    """Build the next part alone in a clean worktree. The text of the step, for the person."""
    n = state["part_queue"].pop(0)
    p = [x for x in state["push_parts"] if x["n"] == n][0]
    ok, lines = stack.build(root, state, p)
    if not ok:
        _failed_push(state, "the build of part %d" % n, lines + [
            "Nothing is pushed. A file that the part needs is in a later part, or in no commit. Repair it on the "
            "branch, then choose Push again; or choose Finish with no push."])
        return "Temper · Finish · " + lines[0]
    state["part_lines"] = state.get("part_lines", []) + lines
    if not state["part_queue"]:
        state["step"] = "push-now"
    return "Temper · Finish · " + lines[0]


def push_now(root, state):
    _push(root, state)


def draft_options(title, target):
    """The push options that ask the server to open the request as a draft. A server that does not know
    them refuses them, and the push runs again with none: git only, no tool of a host (principle 4)."""
    options = ["merge_request.create", "merge_request.draft", "merge_request.title=%s" % " ".join(title.split())]
    return options + (["merge_request.target=%s" % target] if target else [])


def _push_draft(root, branch, title, target):
    """(ok, the output, drafted): the push with the draft options; when it fails, the push with none, and its
    exit code decides. Temper does not read the words of git: a server that refuses the options and a push that
    fails for another reason both get the plain push, and a second failure is the result."""
    ok, output = repo.push(root, branch, draft_options(title, target))
    if not ok:
        ok, output = repo.push(root, branch)
        return ok, output, False
    return ok, output, ok


def _push(root, state):
    """git push of the branch; with stacked, first each part at its commit. Each request is a draft by default,
    and gets its text as its description when the program of the host is there (host.py)."""
    found = state.get("push_parts") or []
    title = "%s: %s" % (repo.scope(state), _title(root, state))
    results = []
    for p in found[:-1]:
        made = repo.git(root, "branch", "-f", p["branch"], p["commit"])
        ok, output, drafted = (_push_draft(root, p["branch"], "%s (part %d of %d)" % (title, p["n"], len(found)),
                                           p["base"] if p["n"] > 1 else None)
                               if made.returncode == 0 else (False, made.stderr.strip(), False))
        if not ok:
            _failed_push(state, "git push", output.splitlines())
            return
        results.append((p, output, drafted))
    last = found[-1] if found else None
    ok, output, drafted = _push_draft(root, state["branch"], "%s (part %d of %d)" % (title, last["n"], len(found))
                                      if last else title, last["base"] if last else None)
    if not ok:
        _failed_push(state, "git push", output.splitlines())
        return
    state["push_drafted"] = drafted
    if not found:
        line, made = _describe(root, state, state["branch"], None, title, TEXT, drafted)
        state["push_result"] = "\n".join([pushed_lines(state["branch"], output)] + _with(line, made) +
                                         label_lines(state, state["branch"]))
    else:
        results.append((last, output, drafted))
        out = []
        for p, text, d in results:
            line, made = _describe(root, state, p["branch"], p["base"] if p["n"] > 1 else None,
                                   "%s (part %d of %d)" % (title, p["n"], len(found)),
                                   os.path.basename(_part_text(root, state, p)), d)
            out.append("part %d of %d, base %s: %s" % (p["n"], len(found), p["base"],
                                                         "\n".join([pushed_lines(p["branch"], text)]
                                                                   + _with(line, made) + label_lines(state, p["branch"]))))
        state["push_result"] = "\n".join(out)
    state["watch_offer"] = bool(host.program(root))  # the next start asks pipeline-watch (the wait for CI)
    _end(root, state)


def label_lines(state, branch):
    """The line of the labels of request.labels for the request of branch, or []."""
    return ["labels: %s" % d["labels"] for d in state.get("described") or [] if d["branch"] == branch and d.get("labels")]


def _with(line, made):
    """The line of the description, and the request as the program of the host gives it (draft or not)."""
    return ["description: %s" % line] + (["%s: %s" % ("draft" if made["draft"] else "request", made["url"])]
                                         if made else [])


def _describe(root, state, branch, base, title, name, drafted):
    """Give the request of branch its text, with the program of the host. (the line, the request or None). After a
    push with the draft options, the program of the host says if a request is open (its JSON), not the push text."""
    text = _read(os.path.join(store.spec_dir(root, state["slug"]), name)) or ""
    opened = drafted and host.request_after_push(root, branch) is not None
    line, made = host.describe(root, branch, base, title, text, opened)
    labels = host.label(root, branch, config.load(root, rules=False)["request.labels"], made)
    state.setdefault("described", []).append(dict({"branch": branch, "line": line,
                                                   "verified": bool(made and made.get("verified"))},
                                                  **({"labels": labels} if labels else {})))
    if made:
        state.setdefault("requests", []).append({"branch": branch, "url": made["url"], "draft": made["draft"]})
        store.milestone(state, "review-ready", request=store.request_number(state))
    return line, made


def parts(root, state):
    """The parts of stacked merge requests: one for each group with a commit, in the order of the commits. Part k
    is <branch>-part-<k> at the commit that ended group k; the last part is the branch itself. [] when a group has
    no commit, or a group ended after a later one."""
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


def pushed_lines(branch, output):
    """The lines of a push that passed: where it went, then each link that the remote printed, as it printed it,
    for the person to read. Temper decides nothing from these links."""
    links = []
    for line in output.splitlines():
        found = re.search(r"https?://\S+", line) if line.strip().startswith("remote:") else None
        if found and found.group(0) not in links:
            links.append(found.group(0))
    return "\n".join(["pushed to origin/%s" % branch] + links)


def has_draft(state):
    """True when the program of the host says that a request of the push is a draft."""
    return any(r.get("draft") for r in state.get("requests") or [])


def merge_link(state):
    """The link of the request of the branch, as the program of the host gives it; else None."""
    found = [r["url"] for r in state.get("requests") or [] if r.get("branch") == state.get("branch")]
    return found[-1] if found else None


def push_step(root, state):
    """Push again, after a push that failed: the parts and their builds again, then the push."""
    _prepare(root, state)


def run_record(root, state):
    """run.json in the folder of the run: the facts that /temper:temper pipeline reads after the run ends (items 7
    and 9 of SPEC 20.2). Ids, numbers and the summary lines that the request text holds: no reading of prose."""
    doc = _read(os.path.join(store.spec_dir(root, state["slug"]), "intent.md" if state.get("route") != "bug"
                             else "rca.md")) or ""
    summary = [l.strip() for l in intent.section(doc, "Summary") or [] if l.strip()] \
        if state.get("route") != "bug" else [
            "- %s: %s" % (name, " ".join(l.strip() for l in intent.section(doc, name) or [] if l.strip()))
            for name in ("Symptom", "Root cause", "Proposed fix") if intent.section(doc, name)]
    return {"format": 1, "run_id": store.run_id(state), "slug": state["slug"], "route": state.get("route"),
            "blocking": [f["number"] for f in review.blocking(dict(state, findings=state.get("findings") or [], stage=state.get("stage")), config.load(root)["review.block-on"]) if "number" in f],
            "summary": summary}


def _end(root, state):
    """The summary of Finish, with the flow and the path of report.md."""
    store.stamp(state, "finish-done")
    store.write_file(os.path.join(store.spec_dir(root, state["slug"]), "run.json"),
                     json.dumps(run_record(root, state), ensure_ascii=False, indent=1) + "\n")
    if any(d.get("labels") for d in state.get("described") or []):  # the labels come after the push
        store.write_file(path(root, state), report(root, state, "finished"))
    text = os.path.join(store.spec_dir(root, state["slug"]), TEXT)
    if not (state.get("push") and os.path.exists(text)):  # after a push, the text stays the text that the server got
        store.write_file(text, request_text(root, state))
    store.mark_reported(root)  # the stopped runs are in this text: the next one does not count them again
    state["end_text"], state["step"] = summary(root, state), "end"
    events.end(root, state, "finished")


def _title(root, state):
    return store.title(root, state)


def merge_text(root, state, part=None):
    """The text of the merge request, written from the documents of the run before the push: the description of
    the draft request (host.py), or a text to copy. part: one part of stacked requests."""
    spec = store.spec_dir(root, state["slug"])
    doc = _read(os.path.join(spec, "intent.md" if state.get("route") != "bug" else "rca.md")) or ""
    if state.get("route") == "bug":
        summary_lines = ["- %s: %s" % (name, " ".join(l.strip() for l in intent.section(doc, name) or [] if l.strip()))
                         for name in ("Symptom", "Root cause", "Proposed fix") if intent.section(doc, name)]
    else:
        summary_lines = [l for l in intent.section(doc, "Summary") or [] if l.strip()]
    record = "on this computer, not committed"
    lines = ["# %s: %s" % (repo.scope(state), _title(root, state)), "",
             "- Request: %s" % state["request"].splitlines()[0],
             "- Branch: %s" % state.get("branch"),
             "- The record of the run: %s (%s)" % (os.path.relpath(spec, root), record), "",
             "## Summary", ""] + (summary_lines or ["None."])
    if part is not None:
        lines[1:1] = ["", "Part %d of %d: %s %s. It targets %s. Merge the parts in their order." % (
            part["n"], part.get("of", 0), part["group"], part["title"], part["base"])]
    found = state.get("push_parts") or (parts(root, state) if state.get("stacked") else [])
    if found:
        lines += ["", "## Parts", "", "Open one merge request for each part, in this order. Each one targets the part "
                  "before it.", ""]
        lines += ["- Part %d of %d: %s, target %s: %s %s" % (p["n"], len(found), p["branch"], p["base"], p["group"],
                                                            p["title"]) for p in found]
    lines += ["", "## Changes", ""] + ["- %s" % c["title"] for c in state.get("commits") or []]
    criteria = _criteria(root, state) if state.get("route") != "bug" else [
        "Review judged the fix against the root cause, and its test fails without the fix."]
    lines += ["", "## How it is proved", ""] + criteria + verify.proved_lines(state)
    if ledger_lines(root, state):
        lines += ["", "The runs of the ledger:", ""] + ledger_lines(root, state)
    lines += ["", "## Risk", ""] + risk_lines(root, state)
    if confirm_lines(state):
        lines += ["", "## To confirm before the merge", ""] + ["- " + c for c in confirm_lines(state)]
    if tests_changed(state):  # a reviewer checks that each criterion is still tested
        lines += ["", "## Acceptance tests that changed", ""] + tests_changed(state)
    left = [f for f in state.get("findings") or [] if f["status"] in ("open", "accepted")]
    lines += ["", "## Open points", ""] + (["- #%d [%s] %s: %s" % (
        f["number"], f["level"], f["claim"], "accepted: %s" % f["reason"] if f["status"] == "accepted"
        else "left open") for f in left] or ["None."])
    records = state.get("review_decisions") or []
    if records:
        lines += ["", "## Decision records", ""] + ["- %s: %s, %s" % (d.get("file"), "obeyed" if d.get("obeyed")
                                                                     else "NOT obeyed", d.get("reason"))
                                                     for d in records]
    lines += ["", "## Tests", ""] + (_checks(root, ("check",)) or ["None."])
    unset = check.unset_names(state)
    if unset:
        lines += ["", "Not measured: %s. The config of Temper in this repository has no command for %s, so Temper "
                  "did not run %s." % (", ".join(unset), "it" if len(unset) == 1 else "them",
                                       "it" if len(unset) == 1 else "them")]
    return "\n".join(lines + picture.section(root, state) + [""] + attribution(root, state, part)) + "\n"


def _run_line(r):
    """`make test: 1912 tests passed`, from one record of the ledger."""
    n, failed = r.get("tests") or 0, len(r.get("failed") or [])
    if r.get("no_test"):
        result = "ran no test"
    elif r.get("exit") == 0:
        result = "%s passed" % _plural(n, "test") if n else "passed (exit 0)"
    elif failed:
        result = "%s failed of %d (exit %s)" % (_plural(failed, "test"), n, r.get("exit"))
    else:
        result = "failed (exit %s)" % r.get("exit")
    return "%s: %s" % (r["command"], result)


def ledger_lines(root, state):
    """The last run of each acceptance test and of the test command of the run, from the ledger of the run: what
    ran, the count of tests, and the result (a real review asked which integration tests ran)."""
    records = [r for r in ledger.records(root) if r.get("run") == state["slug"]]
    lines = []
    for e in state.get("acceptance") or []:
        runs = [r for r in records if r["kind"] == "acceptance" and r["id"] == e["path"]]
        if runs:
            lines.append("- Acceptance test %s: %s" % (e["path"], _run_line(runs[-1])))
    suite = [r for r in records if r["kind"] == "repair-test" or (r["kind"] == "check" and r["id"] == "test")]
    if suite:
        lines.append("- The test command: %s" % _run_line(suite[-1]))
    return lines


HOMEPAGE = "https://github.com/bookingcom/temper"
LEVELS = ("critical", "high", "medium", "low")


def _minutes(seconds):
    return "%dm" % int(round((seconds or 0) / 60.0))


def facts(root, state, part=None):
    """The facts of the run for the line of facts: counts and times only. No name, no text of the person, no code,
    no path. A new format only adds fields."""
    spec = store.spec_dir(root, state["slug"])
    found = [f for f in state.get("findings") or [] if f.get("source") != "check"]
    results = state.get("check_results") or []
    worked, waited = words.seconds(state)
    stages = ",".join("%s:%s" % (stage.lower().replace(" ", "-"), _minutes(sec))
                      for stage, _, sec in flow(root, state) if sec is not None)
    stopped = store.stopped_runs(root)
    out = [("format", "1"), ("v", store.version()), ("run", store.run_id(state)), ("route", state.get("route")),
           ("complexity", (intent.complexity(_read(os.path.join(spec, "intent.md")) or "")[0] or "unknown")
            .replace(" ", "-") if state.get("route") != "bug" else "bug"),
           ("result", "finished"), ("worked", _minutes(worked)), ("waited", _minutes(waited)), ("stages", stages),
           ("criteria", len(intent.criteria(_read(os.path.join(spec, "intent.md")) or ""))),
           ("acceptance", len(state.get("acceptance") or [])),
           ("groups", len(plan.parse(_read(os.path.join(spec, "plan.md")) or "")["groups"]))]
    if part is not None:
        out.append(("part", "%d/%d" % (part["n"], part.get("of", 0))))
    out += [("commits", len(state.get("commits") or [])),
            ("findings", ",".join("%s%d" % (l[0], len([f for f in found if f.get("level") == l])) for l in LEVELS)),
            ("accepted", len([f for f in found if f.get("status") == "accepted"])),
            ("repaired", len([f for f in found if f.get("status") == "repaired"])),
            ("repairs", len(state.get("review_repairs") or []) + len(state.get("replanned_repairs") or [])), ("changes", len(state.get("changes") or [])),
            ("parks", len(plan.protected(root, _changed_files(root, state)))),
            ("plan-review", len(state.get("plan_reviews") or [])), ("plan-review-start", planreview.start(state)),
            ("plan-findings", ",".join("%s%d" % (l[0], len([f for r in state.get("plan_reviews") or []
                                                             for f in r["findings"] if f.get("level") == l]))
                                       for l in LEVELS)),
            ("large-tasks", len([t for t in plan.tasks(plan.parse(_read(os.path.join(spec, "plan.md")) or ""))
                                 if plan.large(t)])),
            ("acceptance-changes", len(state.get("acceptance_changes") or [])),
            ("choices", choices(state)),
            ("loops", ",".join("%s:%d" % a for a in sorted((state.get("loops") or {}).items())) or "none"),
            ("verify", verify.facts(state)),
            ("accepted-not-confirmed", "none" if verify.facts(state) == "none" else len(
                [f for f in found if f.get("status") == "accepted" and f.get("verify") == "not-confirmed"])),
            ("repair-new", repair_new(state)),
            ("tasks", len(state.get("tasks") or [])), ("first-pass", first_pass(root, state)),
            ("agents", store.agent_starts(state)),
            ("guidelines", len(state.get("guidelines") or []) or "none"),
            ("agent-failures", len([t for t in state.get("times") or []
                                    if (t.get("event"), t.get("id")) == ("asked", "agent-failed")])),
            ("check", "failed" if any(r["result"] == "fail" for r in results) else
             "passed" if any(r["exit"] is not None for r in results) else "not-measured"),
            ("push", "stack" if state.get("push") and state.get("stacked") else "one" if state.get("push") else "none"),
            ("stopped", len(stopped))]
    if state.get("route") == "bug":
        out.append(("fixes-temper", fixes_temper(root, state)))
    if stopped:
        out.append(("stopped-at", ",".join("%s:%s" % (r.get("stage"), r.get("end") + ("-" + r["question"] if r.get(
            "question") else "")) for r in stopped)))
    return out


def repair_new(state):
    """The new findings and failed checks of the Review and the Check right after each repair by rule: the highest
    level and the count (high:2), 0, or none when no repair started by rule."""
    repairs, found = state.get("review_repairs") or [], state.get("findings") or []
    if not any(r.get("rule") for r in repairs):
        return "none"
    ends = [r.get("before") for r in repairs[1:]] + [None]
    new = [f for r, end in zip(repairs, ends) if r.get("rule") for f in found[r.get("before", len(found)):end]]
    top = next((l for l in LEVELS if any(f.get("level") == l for f in new)), None)
    return "%s:%d" % (top, len(new)) if new else "0"


def first_pass(root, state):
    """yes when each acceptance test passed at the end of its group and Build repaired no task or group; none with
    no acceptance test."""
    tests = [e["path"] for e in state.get("acceptance") or []]
    passed = {r["id"] for r in ledger.records(root) if r["kind"] == "acceptance" and r["exit"] == 0 and not r.get("failed")}
    return "none" if not tests else "no" if state.get("repairs") or not set(tests) <= passed else "yes"


def fixes_temper(root, state):
    """For a bug run: yes when a line that the fix changes was last changed by a commit with a Temper-Run trailer
    (git blame on the parent of the fix), else no."""
    sha, old, found = (state.get("fix_commit") or {}).get("commit"), None, set()
    for line in repo.git(root, "diff", "-U0", "--no-color", "%s^" % sha, str(sha)).stdout.splitlines() if sha else []:
        if line.startswith("--- "):
            old = line[6:] if line.startswith("--- a/") else None
        hunk = re.match(r"@@ -(\d+)(?:,(\d+))? ", line)
        if old and hunk and hunk.group(2) != "0":
            blame = repo.git(root, "blame", "--porcelain", "-L", "%s,+%s" % (hunk.group(1), hunk.group(2) or 1),
                             "%s^" % sha, "--", old).stdout
            found |= set(re.findall(r"^([0-9a-f]{40}) ", blame, re.M))
    return "yes" if any("\nTemper-Run: " in repo.git(root, "show", "-s", "--format=%B", c).stdout for c in found) else "no"


def attribution(root, state, part=None):
    """The end of the text of a merge request: a rule, the line "Made with Temper", and the facts of the run in an
    HTML comment, so that a person who reads the request sees one line."""
    return ["---", "\U0001F528 Made with [Temper](%s) %s" % (HOMEPAGE, store.version()),
            "<!-- temper %s -->" % " ".join("%s=%s" % (k, v) for k, v in facts(root, state, part))]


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
    unset = check.unset_names(state)
    if unset:
        details.append(("Not run", [p for line in detect.how_to_set(root, unset) for p in terminal.wrap(line, 2)]))
    details.append(("Report", terminal.wrap(os.path.relpath(path(root, state), root), 0)))
    spec = os.path.relpath(store.spec_dir(root, state["slug"]), root)
    made = "no commit: the record of the run stays in %s/, not committed" % spec
    made = terminal.wrap(made, 0)  # a long path goes on the next line
    text = os.path.relpath(os.path.join(store.spec_dir(root, state["slug"]), TEXT), root)
    if state.get("stacked") and has_draft(state):
        after = ("Each part is a draft request. Mark each one ready for review in the order of Push. Their text: %s"
                 % text)
    elif state.get("stacked"):
        after = "Open one merge request for each part, as a draft, in the order of Push. Their text: %s" % text
    elif has_draft(state) and merge_link(state):
        after = "The merge request is a draft. Mark it ready for review when you want a reviewer. Its text: %s" % text
    elif merge_link(state):
        after = "The merge request is open: %s\nIts text: %s" % (merge_link(state), text)
    elif state.get("push_drafted") and not host.program(root):
        after = ("The push asked the remote for a draft request. With no gh or glab, Temper cannot read the request: "
                 "see the links of the remote in Push. Its text: %s" % text)
    elif state.get("push_drafted"):
        after = ("The push asked the remote for a draft request, and %s could not read it. See the links of the "
                 "remote in Push. Its text: %s" % (host.kind(root), text))
    else:
        after = "Open a merge request as a draft, with the text in %s" % text
    described = state.get("described") or []
    if described and all(d.get("verified") for d in described):
        after = after.split(" Their text:")[0].split(" Its text:")[0] + \
            " The description of each request is set from %s." % text
    if confirm_lines(state):
        after = "Confirm the answers above before the merge.\n" + after
    return terminal.summary("Finish", *(terminal.stage_number(state, "finish") + (None, None)), _seconds(state), made, [], details,
                            after)
