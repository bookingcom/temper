"""plan.md: its groups, tasks and scenarios, and the four checks of Plan."""
import re
import textwrap

from temper_lib.intent import record_form_problems, record_tags, section, without_section

ROW_TASKS = "each task has files and a test command"
ROW_CRITERIA = "each criterion has a scenario and a group"
ROW_FILES = "each file is in one group"
ROW_CHECK = "each group has a check command"
ROWS = (ROW_TASKS, ROW_CRITERIA, ROW_FILES, ROW_CHECK)
ROW_SOURCES = "each source of the plan is confirmed"
ROW_RECORDS = "each decision record of the plan has its tag and its task"
# A record that the plan changes and the intent only obeys: the person decides at approval 2, the plan agent does
# not start again (a real run, 2026-12-14: the plan amended ADR 0009 that the intent obeyed, and every row passed).
ROW_CHANGED = "each decision record that the plan changes, the intent changes too"
# Each line of Sources and of Choices has a closed tag: Temper reads the tag, never the words of the line.
SOURCE_LINE = re.compile(r"^-\s+(.+?)\s+\[(confirmed|unconfirmed)\]:\s*\S")
CHOICE_KINDS = ("design", "record", "cost", "note")
SHOWN_KINDS = ("design", "record", "cost")  # the row Decide of the Plan summary; a note stays in plan.md
CHOICE_LINE = re.compile(r"^-\s+\[(%s)\]:\s*(\S.*)$" % "|".join(CHOICE_KINDS))
SECTIONS = ("Request", "Groups", "Scenarios")
OPTIONAL = ("Design", "Choices", "Decision records", "Other repositories", "Sources")
BY_HAND = "by hand"

GROUP = re.compile(r"^###\s+(G\d+)\s*[:.]?\s*(.*)$")
TASK = re.compile(r"^####\s+(T\d+)\s*[:.]?\s*(.*)$")
CRITERION = re.compile(r"^###\s+(AC-\d+)\b(.*)$")
SCENARIO = re.compile(r"^-\s+(S\d+)\s*[:.]?\s*(.*)$")
FIELD = re.compile(r"^\s*-\s+(Files|Checks|Check|Test|Then|Guard|Removes|Replaces)\s*:\s*(.*)$", re.I)
# ``- Replaces: `<Class>.<method>`: <why>``: a test that the task replaces on purpose (the behaviour changes). The
# guard of lost tests accepts that name; a free sentence in the plan is not read (a real run, 2026-12-16)
REPLACES = re.compile(r"^`([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)+)`\s*:\s*(\S.*)$")

LARGE_TASK_FILES = 12  # a task with more files is large: the summary marks it, and plan.review auto runs


def _command(text):
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] == "`":
        text = text[1:-1].strip()
    return text


def _paths(text):
    quoted = re.findall(r"`([^`]+)`", text)
    found = quoted if quoted else [p.strip() for p in text.split(",")]
    return [p.strip() for p in found if p.strip()]


def parse(text):
    """{"groups": [{id, title, files, check, tasks: [{id, title, files, test, guard, removes}]}],
    "criteria": {AC id: {"group": G id or None, "scenarios": [{id, name, then, test}]}}}"""
    groups, criteria = [], {}
    group = task = None
    for line in section(text or "", "Groups") or []:
        match = GROUP.match(line)
        if match:
            group = {"id": match.group(1), "title": match.group(2).strip(), "files": [], "check": None,
                     "tasks": []}
            groups.append(group)
            task = None
            continue
        match = TASK.match(line)
        if match and group is not None:
            task = {"id": match.group(1), "title": match.group(2).strip(), "files": [], "test": None,
                    "guard": None, "removes": [], "replaces": [], "bad_replaces": [], "checks": []}
            group["tasks"].append(task)
            continue
        match = FIELD.match(line)
        if not match or group is None:
            continue
        name, value = match.group(1).lower(), match.group(2)
        owner = task if task is not None else group
        if name == "files":
            owner["files"] = _paths(value)
        elif name == "test" and task is not None:
            task["test"] = _command(value) or None
        elif name == "check" and task is None:
            group["check"] = _command(value) or None
        elif name == "guard" and task is not None:
            task["guard"] = value.strip() or None
        elif name == "checks" and task is not None:  # the test cases that the task says its test checks
            task["checks"] += [c.strip(" `") for c in value.split(",") if c.strip(" `")]
        elif name == "removes" and task is not None:
            task["removes"] = _paths(value)
        elif name == "replaces" and task is not None:
            match = REPLACES.match(value.strip())
            if match:
                task["replaces"].append((match.group(1), match.group(2).strip()))
            else:
                task["bad_replaces"].append(value.strip())
    current = scenario = None
    for line in section(text or "", "Scenarios") or []:
        match = CRITERION.match(line)
        if match:
            named = re.search(r"\b(G\d+)\b", match.group(2))
            current = criteria.setdefault(match.group(1), {"group": None, "scenarios": []})
            current["group"] = named.group(1) if named else None
            scenario = None
            continue
        match = SCENARIO.match(line)
        if match and current is not None:
            scenario = {"id": match.group(1), "name": match.group(2).strip(), "then": None, "test": None}
            current["scenarios"].append(scenario)
            continue
        match = FIELD.match(line)
        if match and scenario is not None and match.group(1).lower() in ("then", "test"):
            scenario[match.group(1).lower()] = _command(match.group(2)) or None
    return {"groups": groups, "criteria": criteria}


def files(found):
    """Each file of the groups, in the order of the plan, one time."""
    out = []
    for group in found["groups"]:
        out += [f for f in group["files"] if f not in out]
    return out


def tasks(found):
    return [t for g in found["groups"] for t in g["tasks"]]


def replaced(found):
    """[(the task, the test name, why)] of each line `- Replaces:` of the plan."""
    return [(t["id"], name, why) for t in tasks(found) for name, why in t.get("replaces") or []]


def removed(found):
    """Each file that a task of the plan removes (its line `- Removes:`), in the order of the plan."""
    out = []
    for t in tasks(found):
        out += [p for p in t.get("removes") or [] if p not in out]
    return out


def form_problems(text):
    """What `agent-done plan` needs: the file, its sections, and groups, tasks and scenarios it can read."""
    if text is None:
        return ["plan.md does not exist"]
    out = []
    missing = [s for s in SECTIONS if section(text, s) is None]
    if missing:
        out.append("plan.md has no section: %s" % ", ".join(missing))
    found = parse(text)
    if not found["groups"]:
        out.append("plan.md has no group (### G1: <title>)")
    for group in found["groups"]:
        if not group["tasks"]:
            out.append("%s has no task (#### T1: <title>)" % group["id"])
    if section(text, "Scenarios") is not None and not any(c["scenarios"] for c in found["criteria"].values()):
        out.append("plan.md has no scenario (### AC-01: completed by G<n>, then - S1: <name>)")
    return out + tag_problems(text)


def _lines(text, name):
    return [line.strip() for line in section(text, name) or [] if line.strip() and not line.startswith((" ", "\t"))]


def tag_problems(text):
    """Each line of Decision records, Sources and Choices with no closed tag or another tag."""
    out = record_form_problems(text, "Decision records", "plan.md")
    out += ["the line \"%s\" of the section Sources of plan.md is not in the form - <source> "
            "[confirmed|unconfirmed]: <what for>" % line for line in _lines(text, "Sources")
            if not SOURCE_LINE.match(line)]
    out += ["the line \"%s\" of the section Choices of plan.md is not in the form - [%s]: <the choice and its "
            "reason>" % (line, "|".join(CHOICE_KINDS)) for line in _lines(text, "Choices")
            if not CHOICE_LINE.match(line) and line.rstrip(".").lower() != "none"]
    return out


def problems(found, criteria, entries=(), acceptance_paths=()):
    """The failed rows: [(row, reason)]. criteria: [(id, validation)] of intent.md; entries: its entry points,
    [(name, file, new)]: the file of each new one is in a group. acceptance_paths: the acceptance tests of the run
    (a plan again in Build): no task file is one of them, and no task file has the name of an acceptance test."""
    from temper_lib.acceptance import is_acceptance_name  # acceptance reads the ledger: not at import
    out = []
    files = {path for g in found["groups"] for path in g["files"]}
    for name, path, new in entries:
        if new and path and path not in files:
            out.append((ROW_FILES, "the new entry point %s of the intent is in %s, a file that is in no group"
                        % (name, path)))
    for group in found["groups"]:
        for task in group["tasks"]:
            if not task["files"]:
                out.append((ROW_TASKS, "%s has no files (- Files: ...)" % task["id"]))
            if not task["test"]:
                out.append((ROW_TASKS, "%s has no test command (- Test: ...)" % task["id"]))
            for path in task["files"]:
                if path not in group["files"]:
                    out.append((ROW_TASKS, "%s names %s, a file that is not a file of its group %s"
                                % (task["id"], path, group["id"])))
            for path in task["files"]:
                if path in acceptance_paths:
                    out.append((ROW_TASKS, "%s names %s, an acceptance test of this run: no task changes it"
                                % (task["id"], path)))
                elif is_acceptance_name(path):
                    out.append((ROW_TASKS, "%s names %s, a file with the name of an acceptance test: only the "
                                "acceptance agent writes such a file; give the task file another name"
                                % (task["id"], path)))
            for path in task.get("removes") or []:
                if path not in task["files"]:
                    out.append((ROW_TASKS, "%s removes %s, a file that is not a file of the task (- Files: ...)"
                                % (task["id"], path)))
            for value in task.get("bad_replaces") or []:
                out.append((ROW_TASKS, "%s has the line - Replaces: %s; the form is ``- Replaces: `<Class>.<method>`: "
                            "<why>``, one line for each test that the task replaces on purpose" % (task["id"], value)))
            if task.get("removes") and task["guard"]:
                out.append((ROW_TASKS, "%s is a guard task, so it writes no code and cannot remove %s: make it a "
                            "task with a red run and a green run, with no line - Guard:"
                            % (task["id"], ", ".join(task["removes"]))))
        if not group["check"]:
            out.append((ROW_CHECK, "%s has no check command (- Check: ...)" % group["id"]))
    groups = [g["id"] for g in found["groups"]]
    for ident, validation in criteria:
        entry = found["criteria"].get(ident)
        if entry is None or not entry["scenarios"]:
            out.append((ROW_CRITERIA, "%s has no scenario (### %s: completed by G<n>)" % (ident, ident)))
            continue
        if entry["group"] not in groups:
            out.append((ROW_CRITERIA, "%s names no group of the plan that completes it" % ident))
        for s in entry["scenarios"]:
            if not s["then"]:
                out.append((ROW_CRITERIA, "%s %s has no then line (- Then: ...)" % (ident, s["id"])))
            if validation == BY_HAND and (s["test"] or "").lower() != BY_HAND:
                out.append((ROW_CRITERIA, "%s %s is a criterion by hand: its test line is 'by hand'"
                            % (ident, s["id"])))
            elif validation != BY_HAND and (not s["test"] or s["test"].lower() == BY_HAND):
                out.append((ROW_CRITERIA, "%s %s has no test command (- Test: ...)" % (ident, s["id"])))
    known = [i for i, _ in criteria]
    for ident in found["criteria"]:
        if ident not in known:
            out.append((ROW_CRITERIA, "%s is not a criterion of intent.md" % ident))
    seen = {}
    for group in found["groups"]:
        for path in group["files"]:
            seen.setdefault(path, [])
            if group["id"] not in seen[path]:
                seen[path].append(group["id"])
    for path, owners in seen.items():
        if len(owners) > 1:
            out.append((ROW_FILES, "%s is in more than one group: %s" % (path, ", ".join(owners))))
    return out


def rows(found, criteria, entries=(), acceptance_paths=()):
    failed = {row for row, _ in problems(found, criteria, entries, acceptance_paths)}
    return [("fail" if row in failed else "pass", row) for row in ROWS]


def text_problems(text, found, new_records, folders, records=()):
    """The failed rows of the text of the plan: a source tagged unconfirmed (code built on a guess about a
    contract), a new decision record of the intent with no task that writes it in a decision folder, and a record
    of the project that a group edits with no tag changes or supersedes in the section Decision records of the
    plan."""
    out = []
    for line in _lines(text or "", "Sources"):
        match = SOURCE_LINE.match(line)
        if match and match.group(2) == "unconfirmed":
            out.append((ROW_SOURCES, "Sources has a source that is not confirmed: \"%s\". Code may not rest on a "
                        "guess about a contract: give its source (a file, a link, a sample), or take it out of the plan "
                        "and ask the person to answer it in the intent" % match.group(1)))
    tags = record_tags(text or "")
    for path in files(found):
        if path in records and tags.get(path) not in ("changes", "supersedes"):
            out.append((ROW_RECORDS, "a group edits the decision record %s: tag it `[changes]` or `[supersedes]` in "
                        "the section Decision records of plan.md" % path))
    places = [f for f in files(found) if any(f.startswith(d + "/") for d in folders) and f not in records]
    if len(places) < len(new_records):
        out.append((ROW_RECORDS, "the intent asks for %d new decision record(s) (%s), and the groups have %d file(s) "
                    "in a decision folder (%s)" % (len(new_records), "; ".join(new_records), len(places),
                                                  ", ".join(folders))))
    return out


def changed_records(text, intent_text):
    """The decision records that the plan tags changes or supersedes, and that the intent does not tag so: the
    two documents declare it, and Temper compares the tags (a real run, 2026-12-15: a plan that superseded a
    record that the intent obeyed passed, because the plan edited no file of that record)."""
    wanted = ("changes", "supersedes")
    intent_tags = record_tags(intent_text or "")
    return [p for p, tag in record_tags(text or "").items() if tag in wanted and intent_tags.get(p) not in wanted]


def text_rows(problems_found):
    failed = {row for row, _ in problems_found}
    return [("fail" if row in failed else "pass", row) for row in (ROW_SOURCES, ROW_RECORDS)]


def mergeable(found):
    """[(task id, the task that holds each of its files)]: each task whose files are all in the Files of another
    task of the same group. Each task is one agent start, which reads the project again (a real run, 2026-12-16:
    one enum value cost a start of about 1M tokens). Temper reads the Files lines, no text of a task."""
    out = []
    for g in found["groups"]:
        for t in g["tasks"]:
            if t.get("guard") or t.get("removes"):
                continue
            bigger = [o["id"] for o in g["tasks"] if o is not t and set(t["files"]) <= set(o["files"])
                      and (len(o["files"]) > len(t["files"]) or o["id"] < t["id"])]
            if t["files"] and bigger:
                out.append((t["id"], bigger[0]))
    return out


def completes(found):
    """{group id: [criterion ids]}: the criteria that each group completes."""
    out = dict((g["id"], []) for g in found["groups"])
    for ident, entry in sorted(found["criteria"].items()):
        if entry["group"] in out:
            out[entry["group"]].append(ident)
    return out


def _plural(n, word):
    return "%d %s" % (n, word if n == 1 else word + "s")


def _wrap(text, width, first, rest):
    return textwrap.wrap(text, width, initial_indent=first, subsequent_indent=rest, break_long_words=False,
                         break_on_hyphens=False) or [first.rstrip()]


def large(task):
    """True for a task with more files than one build start does well; the summary of Plan always shows it."""
    return len(task["files"]) > LARGE_TASK_FILES


def flow(found, width=60, most=4):
    """The groups in sequence with arrows; below each, its tasks (title and number of files), its check command
    and the criteria that it completes. A large task shows also after the first `most` tasks."""
    done, lines = completes(found), []
    groups = found["groups"]
    for n, g in enumerate(groups):
        bar = "   " if n == len(groups) - 1 else "\u2502  "
        lines += _wrap("%s %s" % (g["id"], g["title"]), width, "", "   ")
        shown = [t for i, t in enumerate(g["tasks"]) if i < most or large(t)]
        for t in shown:
            lines += _wrap("%s %s (%s%s%s)" % (t["id"], t["title"], _plural(len(t["files"]), "file"),
                                               ", guard" if t.get("guard") else "",
                                               ", large" if large(t) else ""), width, bar, bar + "   ")
        if len(g["tasks"]) > len(shown):
            lines.append(bar + "and %s" % _plural(len(g["tasks"]) - len(shown), "more task"))
        if g["check"]:
            lines += _wrap("check: %s" % g["check"], width, bar, bar + "   ")
        if done[g["id"]]:
            lines += _wrap("completes %s" % ", ".join(done[g["id"]]), width, bar, bar + "   ")
        if bar.strip():
            lines.append("\u25bc")
    return [line.rstrip() for line in lines]


def proves(found):
    scenarios = [s for c in found["criteria"].values() for s in c["scenarios"]]
    by_hand = sum(1 for s in scenarios if (s["test"] or "").lower() == BY_HAND)
    return "%s for %s, %d by hand" % (_plural(len(scenarios), "scenario"), _plural(len(found["criteria"]),
                                                                                   "criterion").replace(
        "criterions", "criteria"), by_hand)


def design(text, most=2):
    """The first items of the section Design, then how many more."""
    items, takes = [], False  # an item that ends with ":" takes its nested items, so the row does not stop at ":"
    for line in section(text or "", "Design") or []:
        if line.startswith("- "):
            items.append(line[2:].strip())
            takes = items[-1].endswith(":")
        elif takes and line.strip().startswith("- "):
            items[-1] += ("" if items[-1].endswith((":", ".", ";")) else ";") + " " + line.strip()[2:]
    items = [i.rstrip(":") for i in items]
    if not items:
        items = [line.strip() for line in section(text or "", "Design") or [] if line.strip()][:1]
    return items[:most] + (["and %d more in plan.md" % (len(items) - most)] if len(items) > most else [])


def choices(text, kinds=SHOWN_KINDS):
    """The choices of the section Choices of the kinds asked: each choice of the plan that the intent does not make.
    A note (the order of the build, a hint) stays in plan.md."""
    found = (CHOICE_LINE.match(line) for line in _lines(text or "", "Choices"))
    return [m.group(2).strip() for m in found if m and m.group(1) in kinds]


def mermaid(found):
    """The same flow as a Mermaid flowchart: a box for each group with its tasks, and the criteria."""
    label = lambda t: t.replace('"', "'").replace("`", "")  # noqa: E731
    lines = ["flowchart TD"]
    groups = found["groups"]
    for g in groups:
        lines.append('  subgraph %s["%s %s"]' % (g["id"], g["id"], label(g["title"])))
        lines += ['    %s["%s %s"]' % (t["id"], t["id"], label(t["title"])) for t in g["tasks"]]
        lines.append("  end")
    lines += ["  %s --> %s" % (a["id"], b["id"]) for a, b in zip(groups, groups[1:])]
    for gid, crits in completes(found).items():
        lines += ["  %s -.-> %s([%s])" % (gid, c.replace("-", ""), c) for c in crits]
    return lines


def with_overview(text, found):
    """plan.md with the section Overview, drawn by the CLI, before the section Groups."""
    text = without_section(text, "Overview")
    block = "\n".join(["## Overview", "", "Temper drew this from the groups below.", "", "```text"]
                      + flow(found, 100) + ["```", "", "```mermaid"] + mermaid(found) + ["```", "", ""])
    at = text.find("\n## Groups")
    return text + "\n" + block if at < 0 else text[:at + 1] + block + text[at + 1:]


def _glob(pattern):
    """A pattern of autonomy.park-on-touch as a regular expression: `**/` is zero or more folders, `**` is
    anything, `*` is anything in one folder name, `?` is one character."""
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile("^%s$" % out)


def matches(path, patterns):
    return any(_glob(p).match(path) for p in patterns)


def protected(root, paths):
    """The one rule of autonomy.park-on-touch: the paths that match one of its patterns."""
    from temper_lib import config
    return [p for p in paths if matches(p, config.load(root)["autonomy.park-on-touch"])]


def set_status(text, status):
    return re.sub(r"^- Status: .*$", "- Status: %s" % status, text, count=1, flags=re.M)
