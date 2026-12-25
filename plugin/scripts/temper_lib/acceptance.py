"""The acceptance tests: the manifest, their recorded runs and digests, and Write the test again.

The acceptance agent writes the tests of a group when that group starts, from the intent and the code of the earlier
groups: so each test stays at its path, and it uses the real names of the code that is there. After it, no task
changes a test. A wrong test has one exit: Write the test again, with the reason of the person.
"""
import json
import os
import re
import shlex

from temper_lib import baseline, ledger, repo, store

MANIFEST = os.path.join(".temper", "acceptance", "manifest.json")
FORM = '{"tests": [{"path": "<path>", "criteria": ["AC-01"], "command": "<the command that runs it>"}]}'
# The names of acceptance test files (0.2.0 FA): a folder named acceptance, or the word acceptance as one part of the
# file name. A task file never has such a name, so a task cannot own the path of an acceptance test by chance.
NAME_RULE = ("a folder named acceptance, or the word acceptance as one part of the file name: "
             "tests/acceptance/<name>.sh, tests/test_<name>_acceptance.py, <name>_acceptance.sh, "
             "<name>.acceptance.test.ts or <Name>AcceptanceTest.java")
_LOWER = re.compile(r"(^|[_.-])acceptance([_.-]|$)")
_CAMEL = re.compile(r"Acceptance(Test|Tests|IT|Spec)?$")


def is_acceptance_name(path):
    """Whether the path has the name of an acceptance test (NAME_RULE)."""
    parts = path.replace(os.sep, "/").split("/")
    name = parts[-1].rsplit(".", 1)[0] if "." in parts[-1] else parts[-1]
    return "acceptance" in parts[:-1] or bool(_LOWER.search(name) or _CAMEL.search(name))


RED, ALREADY, SAME, NO_TEST = "red", "already true", "fails as the baseline", "ran no test"


digest = store.digest


def _good(item):
    return (isinstance(item, dict) and isinstance(item.get("path"), str) and item["path"].strip()
            and isinstance(item.get("criteria"), list) and item["criteria"]
            and all(isinstance(c, str) and c.strip() for c in item["criteria"])
            and isinstance(item.get("command"), str) and item["command"].strip())


def read_manifest(root):
    """(tests, reasons). Each test is {path, criteria, command}, with the path from the project root."""
    path = os.path.join(root, MANIFEST)
    if not os.path.exists(path):
        return [], ["%s does not exist" % MANIFEST]
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return [], ["%s is not JSON in the form %s" % (MANIFEST, FORM)]
    items = data.get("tests") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        return [], ["%s has no list tests, in the form %s" % (MANIFEST, FORM)]
    tests, reasons = [], []
    for n, item in enumerate(items, 1):
        if not _good(item):
            reasons.append("test %d of the manifest needs a path, a list of criteria and a command" % n)
            continue
        rel = os.path.normpath(item["path"].strip())
        if os.path.isabs(rel) or rel.split(os.sep)[0] in ("..", ".temper"):
            reasons.append("%s is not a path inside the project, outside .temper/" % item["path"])
            continue
        if not isinstance(item.get("support", []), list):
            reasons.append("support of test %d of the manifest must be a list of paths" % n)
            continue
        support, bad = [], False
        for path in item.get("support") or []:
            one = os.path.normpath(path.strip()) if isinstance(path, str) and path.strip() else ""
            if not one or os.path.isabs(one) or one.split(os.sep)[0] in ("..", ".temper"):
                reasons.append("the support file %r of test %d is not a path inside the project, outside .temper/"
                               % (path, n))
                bad = True
            elif one not in support:
                support.append(one)
        if bad:
            continue
        cases = item.get("cases", [])  # optional: a manifest of a run that started before 0.2.0 FI has none
        if not isinstance(cases, list) or not all(isinstance(c, str) and CASE.match(c.strip()) for c in cases):
            reasons.append("cases of test %d of the manifest must be a list of case names (letters, digits, _)" % n)
            continue
        test = {"path": rel, "criteria": [c.strip() for c in item["criteria"]], "command": item["command"].strip()}
        test = dict(test, support=support) if support else test
        cases = [c.strip() for c in cases]
        tests.append(dict(test, cases=cases) if cases else test)
    return tests, reasons


CASE = re.compile(r"^[A-Za-z_][\w]*$")
CASES_FORM = '"cases": ["<each case name of the file>"]'


def _words(command):
    try:
        return shlex.split(command)
    except ValueError:
        return command.split()


def command_names(command, path):
    """Whether a word of the command names the file: its path, its name, its stem (FooTest, com.x.FooTest#case) or
    a folder that holds it, from the project root. Temper reads tokens, not meaning (`true` names no file)."""
    folders = path.replace(os.sep, "/").split("/")[:-1]
    parents = set("/".join(folders[:n]) for n in range(1, len(folders) + 1))
    for w in _words(re.sub(r"\\(?![\"'])", "/", command)):
        for piece in re.split(r"[=,]", w.strip("'\"")):
            head = re.split(r"::|#", piece.strip("'\""), maxsplit=1)[0]
            head = (head[2:] if head.startswith("./") else head).rstrip("/")
            if head and (("/" + path).endswith("/" + head) or head in parents or stem(path) in head.split(".")):
                return True
    return False


def _ran_nothing(result, command):
    """Exit 127 (the shell found no such command or file), or pytest exit 5 (it collected no test): the command did
    not run the test."""
    return result["exit"] == 127 or (result["exit"] == 5 and not result["tests"] and
                                     "pytest" in [os.path.basename(w) for w in _words(command)])


RAN_NOTHING = "its command ran no test (exit %s: a wrong path, a missing command or no test collected)"


def named_cases(command, path):
    """(names the file, the case names attached to it) of a task test command. Temper reads tokens, not meaning. A
    case counts only when it is attached to the file: File#case, File::case, File.case (+ or , between cases), the
    word after -k or --case right after the file, or the next word after a script harness (sh tests/ac01.sh case).
    A build goal or a flag after the file (-Dtest=FooIT test, --tests FooIT) is never a case."""
    # a Windows path: shlex would drop its backslashes (an escaped quote stays)
    words, name, found, out = _words(re.sub(r"\\(?![\"'])", "/", command)), os.path.basename(path), False, []

    def names_file(head):
        return head == path or head == name or head.endswith("/" + name)

    words = [w.strip("'\"") for w in words]
    for i, w in enumerate(words):
        if w.startswith("./"):
            w = w[2:]
        if names_file(w):  # the file is a whole word: a script harness or a test file argument
            found, nxt = True, words[i + 1:i + 3]
            if len(nxt) == 2 and nxt[0] in ("-k", "--case"):
                out += [c for c in re.split(r"[+,]", nxt[1]) if CASE.match(c)]
            elif nxt and CASE.match(nxt[0]) and not w.endswith((".java", ".kt", ".py")):
                out.append(nxt[0])
            continue
        for piece in re.split(r"[=,]", w):
            piece = piece.strip("'\"").lstrip("*")
            head, tail = (re.split(r"::|#", piece, maxsplit=1) + [""])[:2]
            parts = head.split(".")  # a package before the class: com.x.FooIT.case, never com.FooIT.sub.BarIT
            at = [i for i, x in enumerate(parts) if x == stem(path) and len(parts) - i <= 2]
            if names_file(head) or head == stem(path) or (tail == "" and at):
                found = True
                after = parts[at[-1] + 1:] if at else []
                rest = tail if tail else ".".join(after) if not names_file(head) else ""
                out += [c for c in re.split(r"[+.]|::", rest) if CASE.match(c)]
            elif tail and parts[-1] == stem(path):  # com.x.FooIT#case
                found = True
                out += [c for c in re.split(r"[+.]|::", tail) if CASE.match(c)]
    return found, out


def _text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def case_problems(root, tests, commands):
    """The case names of the task test commands of the group that the acceptance files do not have. commands:
    [(task id, test command)] of the plan. A command that names an acceptance file and words after it must name one
    case of the list cases of that file; each case of a list is a word of its file. A test with no list and no task
    that names a case needs none, so an old manifest stays valid."""
    out = []
    for t in tests:
        text = _text(os.path.join(root, t["path"]))
        for case in t.get("cases") or []:
            if text is not None and not re.search(r"(?<!\w)%s(?!\w)" % re.escape(case), text):
                out.append("the case %s of the list cases of %s is not in the file: write it, or take it out of the "
                           "list" % (case, t["path"]))
        for task, command in commands:
            found, words = named_cases(command or "", t["path"])
            if not found or not words or set(words) & set(t.get("cases") or []):
                continue
            out.append("the test command of the task %s (%s) names %s and %s, and the list cases of %s in the "
                       "manifest has none of them: write that case in the file, and list each case name of the file "
                       "in the manifest, %s" % (task, command, t["path"], ", ".join(words), t["path"], CASES_FORM))
    return out


def support_of(entries):
    """Each support file of the entries, in order, one time."""
    out = []
    for e in entries:
        out += [p for p in e.get("support") or [] if p not in out]
    return out


def _parts_of(name):
    return set(re.split(r"[./\\:#\s\[\]()]+", name))


def weak_checks(root, t, result, tests, commands):
    """(reasons, gaps) of a red run of the acceptance test t: each check of it that does not go red before the code
    exists (0.2.0 FJ; a real run, 2026-12-20: `check "name_$(basename "$rel")" "$?"` always got 0, and the file failed
    for its other checks). tests: [(name, result, message)] of the reports of the run. With reports, each test that
    passed is a reason, and so is each listed case that no failed test name has as a part (unless no test name has
    the file stem as a part: the reports do not name the cases of this file). When a test name has the stem or a case
    as a part, only those tests count: a run of a folder also runs the tests of earlier groups. With no such report, each listed case
    runs alone with a task test command that names it, and a pass is a reason. A listed case with neither is a gap:
    Temper proves only that the whole file is red."""
    reasons, gaps, cases = [], [], t.get("cases") or []
    named = [n for n, _, _ in tests if stem(t["path"]) in _parts_of(n) or set(cases) & _parts_of(n)]
    if tests:  # with names of this file, a test of another file (an earlier group, in a run of a folder) is no reason
        reasons += ["the check %s passed before the code exists" % n for n, r, _ in tests
                    if r == "passed" and (not named or n in named)]
    if named:
        failed = set(p for n, r, _ in tests if r in ("failed", "error") for p in _parts_of(n))
        return reasons + ["the case %s is in no failed test of the reports" % c for c in cases if c not in failed], []
    for case in cases:
        own = [c for _, c in commands if case in named_cases(c or "", t["path"])[1]]
        if not own:
            gaps.append(case)
            continue
        run, _ = ledger.run(root, "acceptance-case", "%s#%s" % (t["path"], case), own[0])
        if run["exit"] == 0:
            reasons.append("the case %s passed alone before the code exists (%s)" % (case, own[0]))
    return reasons, gaps


def digests(root, paths):
    """{path: its digest of now} of each path."""
    return dict((p, digest(os.path.join(root, p))) for p in paths)


def record(root, tests, earlier=(), commands=()):
    """Run each test, as `temper acceptance record` does. Returns the entries and a text for the agent. A test
    whose file, support files and command did not change since its entry in earlier is not run again (a real
    run, 2026-12-15: the agent ran the record two times with no change, 2 minutes). commands: [(task id, test
    command)] of the group, for weak_checks."""
    entries, lines = [], []
    old = dict((e["path"], e) for e in earlier)
    for t in tests:
        if not os.path.isfile(os.path.join(root, t["path"])):
            lines.append("%s: the file does not exist, so it did not run." % t["path"])
            continue
        e = old.get(t["path"])
        if not e and not is_acceptance_name(t["path"]):  # an entry of an earlier record keeps its path
            lines.append("%s: the name is not the name of an acceptance test, so it did not run. Rename it: %s."
                         % (t["path"], NAME_RULE))
            continue
        if e and e.get("command") == t["command"] and e.get("digest") == digest(os.path.join(root, t["path"])) \
                and (e.get("support") or []) == (t.get("support") or []) and \
                e.get("support_digests") == digests(root, t.get("support") or []):
            entries.append(dict(e, criteria=t["criteria"]))
            lines.append("%s: unchanged since its last record, so it did not run again: %s." % (t["path"], e["result"]))
            continue
        judge, seen = baseline.judge(root), []

        def keep(code, found, judge=judge, seen=seen):  # the tests of the reports, for weak_checks
            seen.extend(found)
            return judge(code, found)
        result, _ = ledger.run(root, "acceptance", t["path"], t["command"], judge=keep)
        state = {None: RED, "no-test": NO_TEST, "same": SAME, "passed": ALREADY}[
            ledger.not_red(result, compile_error_is_red=True)]
        nothing = state == RED and _ran_nothing(result, t["command"])
        state = NO_TEST if nothing else state
        weak, gaps = weak_checks(root, t, result, seen, commands) if state == RED else ([], [])
        # built: the run wrote reports with tests, so a later pass of it must write them too (ledger passing)
        entry = dict(t, result=state, digest=digest(os.path.join(root, t["path"])), built=bool(result["tests"]),
                     support_digests=digests(root, t.get("support") or []))
        entry.update({"weak": weak} if weak else {}, **({"ran_nothing": result["exit"]} if nothing else {}))
        entries.append(entry)
        lines.append("%s: exit %s, %s (%s)." % (t["path"], result["exit"], state, t["command"]))
        lines += ["  It cannot go red: %s. Make each check fail while the code is not there." % w for w in weak]
        lines += ["  The case %s has no report and no task test command that runs it alone: Temper proves only that "
                  "the whole file is red." % g for g in gaps]
        if state == SAME or nothing:
            lines.append("  It is not a red: %s. Repair the cause, then run it again." % (
                RAN_NOTHING % result["exit"] if nothing else ledger.WHY_NOT_RED["same"]))
        if state != ALREADY:
            lines += ["  " + line for line in ledger.failed_text(result)]
    return entries, lines


def problems(root, tests, recorded, needed, before):
    """The reasons that the form of the acceptance tests is missing. needed: [(criterion, validation)] of
    intent.md; before: repo.dirty() when the agent started."""
    out = []
    runs = dict((r["path"], r) for r in recorded)
    for t in tests:
        path = os.path.join(root, t["path"])
        if not os.path.isfile(path):
            out.append("%s does not exist" % t["path"])
        elif t["path"] not in runs and not is_acceptance_name(t["path"]):
            out.append("%s is not the name of an acceptance test. Rename it: %s" % (t["path"], NAME_RULE))
        elif not command_names(t["command"], t["path"]):
            out.append("the command of %s (%s) names neither the file nor a folder that holds it, so it may not run "
                       "it: give a command that runs this file" % (t["path"], t["command"]))
        elif t["path"] not in runs or runs[t["path"]]["command"] != t["command"]:
            out.append("%s has no recorded run: run acceptance record" % t["path"])
        elif runs[t["path"]]["digest"] != digest(path):
            out.append("%s changed after its recorded run: run acceptance record" % t["path"])
        elif runs[t["path"]]["result"] in (SAME, NO_TEST):
            run = runs[t["path"]]
            out.append("%s is not a red: %s. Make it run here, then run acceptance record" % (
                t["path"], RAN_NOTHING % run["ran_nothing"] if run.get("ran_nothing") else
                ledger.WHY_NOT_RED["same" if run["result"] == SAME else "no-test"]))
        elif runs[t["path"]].get("weak"):
            out.append("%s has a check that cannot go red: %s. Make each check fail while the code is not there, "
                       "then run acceptance record" % (t["path"], "; ".join(runs[t["path"]]["weak"])))
        if t["path"] in before or repo.tracked(root, t["path"]):
            out.append("%s is a file that was there before you started: write new files only" % t["path"])
    named = set(c for t in tests for c in t["criteria"])
    for ident, validation in needed:
        if validation != "by hand" and ident not in named:
            out.append("%s (%s) has no acceptance test in the manifest" % (ident, validation))
    support = support_of(tests)
    for p in support:
        if not os.path.isfile(os.path.join(root, p)):
            out.append("the support file %s does not exist" % p)
        elif p in before or repo.tracked(root, p):
            out.append("the support file %s was there before you started: write new files only" % p)
    for t in tests:
        run = runs.get(t["path"])
        for p in t.get("support") or []:
            if run and os.path.isfile(os.path.join(root, p)) and \
                    (run.get("support_digests") or {}).get(p) != digest(os.path.join(root, p)):
                out.append("the support file %s changed after the recorded run of %s: run acceptance record"
                           % (p, t["path"]))
    mine = set(t["path"] for t in tests) | set(support)
    # build output that the project does not ignore (target/ of the project test run) is no file of the agent
    changed = [p for p in repo.changed_since(root, before) if p not in mine and not repo.is_output(p)]
    if changed:
        out.append("you changed files that were there before you started: %s. Put them back as they were"
                   % ", ".join(changed))
    new = sorted(p for p in repo.dirty(root) if p not in before and p not in mine and not repo.tracked(root, p)
                 and not repo.is_output(p))
    if new:
        out.append("you made files that are in no test of the manifest: %s. Name each helper file in the list "
                   "support of the test that needs it, or remove it: a file that no list names goes into no commit, "
                   "and the commit of the group does not build without it" % ", ".join(new))
    return out


def stem(path):
    """The name of a file with no folder and no extension: the name that code uses for it (FeeComponents)."""
    return os.path.splitext(os.path.basename(path))[0]


def changed_files(root, entry):
    """The test and the support files of the entry that do not have their recorded digests."""
    known = dict(entry.get("support_digests") or {}, **{entry["path"]: entry["digest"]})
    return [rel for rel in [entry["path"]] + sorted(known.keys() - {entry["path"]})
            if digest(os.path.join(root, rel)) != known[rel]]


def unchanged(root, entry):
    """The test and each of its support files have their recorded digests."""
    return not changed_files(root, entry)


def record_digests(root, entry):
    """The digests of now become the recorded digests: after Write the test again, or after the group check (a
    formatter) changed the file."""
    entry["digest"] = digest(os.path.join(root, entry["path"]))
    entry["support_digests"] = digests(root, entry.get("support_digests") or {})


def rewrite_done(root, tree, entries):
    """(reasons, moves) of Write the test again. Each test changed at its path, or the manifest declares it with the
    same criteria at a new path or with a new command (a command of the project that does not run the file); no
    other path changed. With no reason, each entry gets its path and command, and the digests of now. moves: {the
    old path: the new path}. Only the agent of the rewrite writes the manifest: the caller removed the old one."""
    declared, paths = read_manifest(root)[0], set(e["path"] for e in entries)
    allowed, reasons, news = set(paths) | set(support_of(entries)), [], []
    for e in entries:
        same = [t for t in declared if t["path"] == e["path"]] or [
            t for t in declared if sorted(t["criteria"]) == sorted(e["criteria"]) and t["path"] not in paths]
        new = same[0] if len(same) == 1 else e
        path, moved = new["path"], new["path"] != e["path"]
        allowed.add(path)
        news.append((e, path, new["command"]))
        if not os.path.isfile(os.path.join(root, path)):
            reasons.append("the manifest declares %s, and it does not exist" % path if moved else
                           "%s is deleted: write it again at its path, or at a new path that you declare in %s, in the "
                           "form %s" % (path, MANIFEST, FORM))
        elif not moved and new["command"] == e["command"] and unchanged(root, e):
            reasons.append("%s did not change" % path)
        elif moved and not is_acceptance_name(path):
            reasons.append("%s is not the name of an acceptance test. Rename it: %s" % (path, NAME_RULE))
        elif moved and (path in tree or repo.tracked(root, path)):
            reasons.append("%s was there before: write the test in a new file" % path)
        elif moved and os.path.isfile(os.path.join(root, e["path"])):
            reasons.append("%s is still there: delete it, its test is %s now" % (e["path"], path))
        elif new is not e and not command_names(new["command"], path):
            reasons.append("the command of %s (%s) names neither the file nor a folder that holds it: give a command "
                           "that runs this file" % (path, new["command"]))
    others = []
    for p in repo.changed_since(root, tree) + sorted(p for p in repo.dirty(root) if p not in tree):
        if p not in allowed and p not in others and not repo.is_output(p):  # build output is no file of the agent
            others.append(p)
    if others:
        reasons.append("only the acceptance tests may change; these changed too: %s" % ", ".join(others))
    if reasons:
        return reasons, {}
    moves = dict((e["path"], path) for e, path, _ in news if path != e["path"])
    for e, path, command in news:
        if command != e["command"]:  # no run of the new command yet: its exit code decides (built)
            e["built"] = False
        e.update(path=path, command=command)
        record_digests(root, e)
    return [], moves


def due_group(entry, found):
    """The group whose end runs a file: the later one in the plan of now of the groups of its criteria and the group
    whose start wrote it (a changed plan can move a criterion to a group that is done: the file still runs and goes
    into a commit). With none of them in the plan, the group whose start wrote it."""
    order = [g["id"] for g in found["groups"]]
    groups = [found["criteria"].get(c, {}).get("group") for c in entry["criteria"]] + [entry.get("group")]
    known = [order.index(g) for g in groups if g in order]
    return order[max(known)] if known else entry.get("group")


def needed(found, criteria, entries, gid):
    """The criteria with a test validation that the group gid completes and that no acceptance test proves yet: the
    acceptance agent writes their tests when the group starts. criteria: [(id, validation)] of intent.md."""
    done = set(c for e in entries for c in e["criteria"])
    mine = set(c for c, entry in found["criteria"].items() if entry.get("group") == gid)
    return [i for i, v in criteria if i and v and v != "by hand" and i in mine and i not in done]
