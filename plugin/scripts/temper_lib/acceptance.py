"""The acceptance tests: the manifest, their recorded runs and digests, and the place of each file.

After `agent-done acceptance`, each file goes into .temper/acceptance/files/, and comes back at its path when the
group that completes its criteria starts. So a test that cannot pass yet is not in the project.
"""
import json
import os
import re

from temper_lib import baseline, ledger, repo, store

MANIFEST = os.path.join(".temper", "acceptance", "manifest.json")
FORM = '{"tests": [{"path": "<path>", "criteria": ["AC-01"], "command": "<the command that runs it>"}]}'
RED, ALREADY, SAME, NO_TEST = "red", "already true", "fails as the baseline", "ran no test"


digest = store.digest


def hidden(root, rel):
    return os.path.join(store.temper_dir(root), "acceptance", "files", rel)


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
        support, bad = [], False
        for path in item.get("support") or []:
            one = os.path.normpath(path.strip()) if isinstance(path, str) and path.strip() else ""
            if not one or os.path.isabs(one) or one.split(os.sep)[0] in ("..", ".temper"):
                reasons.append("the support file %r of test %d is not a path inside the project, outside .temper/"
                               % (path, n))
                bad = True
            elif one not in support:
                support.append(one)
        if not isinstance(item.get("support", []), list):
            reasons.append("support of test %d of the manifest must be a list of paths" % n)
            continue
        if bad:
            continue
        test = {"path": rel, "criteria": [c.strip() for c in item["criteria"]], "command": item["command"].strip()}
        tests.append(dict(test, support=support) if support else test)
    return tests, reasons


def support_of(entries):
    """Each support file of the entries, in order, one time."""
    out = []
    for e in entries:
        out += [p for p in e.get("support") or [] if p not in out]
    return out


def record(root, tests):
    """Run each test, as `temper acceptance record` does. Returns the entries and a text for the agent."""
    entries, lines = [], []
    for t in tests:
        if not os.path.isfile(os.path.join(root, t["path"])):
            lines.append("%s: the file does not exist, so it did not run." % t["path"])
            continue
        result, output = ledger.run(root, "acceptance", t["path"], t["command"], judge=baseline.judge(root))
        state = (NO_TEST if result.get("no_test") else SAME if result.get("same_as_baseline")
                 else RED if result["exit"] != 0 else ALREADY)
        entries.append(dict(t, result=state, digest=digest(os.path.join(root, t["path"])), where="project",
                            built=not result.get("no_build"),
                            support_digests=dict((p, digest(os.path.join(root, p))) for p in t.get("support") or [])))
        lines.append("%s: exit %s, %s (%s)." % (t["path"], result["exit"], state, t["command"]))
        if state == SAME:
            lines.append("  " + baseline.SAME_TEXT)
        if state != ALREADY:
            lines += ["  " + line for line in output.rstrip().splitlines()[-15:]]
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
        elif t["path"] not in runs or runs[t["path"]]["command"] != t["command"]:
            out.append("%s has no recorded run: run acceptance record" % t["path"])
        elif runs[t["path"]]["digest"] != digest(path):
            out.append("%s changed after its recorded run: run acceptance record" % t["path"])
        elif runs[t["path"]]["result"] == SAME:
            out.append("%s fails the same way as the baseline, so it is not a red: the project may not build "
                       "here. Repair the cause, then run acceptance record" % t["path"])
        elif runs[t["path"]]["result"] == NO_TEST:
            out.append("%s ran no test: each of its tests was skipped, so it is not a red. Make it run here, then "
                       "run acceptance record" % t["path"])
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
    changed = [p for p in repo.changed_since(root, before) if p not in mine]
    if changed:
        out.append("you changed files that were there before you started: %s. Put them back as they were"
                   % ", ".join(changed))
    new = sorted(p for p in repo.dirty(root) if p not in before and p not in mine and not repo.tracked(root, p))
    if new:
        out.append("you made files that are in no test of the manifest: %s. Name each helper file in the list "
                   "support of the test that needs it, or remove it: a file that no list names goes into no commit, "
                   "and the commit of the group does not build without it" % ", ".join(new))
    return out


def stem(path):
    """The name of a file with no folder and no extension: the name that code uses for it (FeeComponents)."""
    return os.path.splitext(os.path.basename(path))[0]


CODE_TEXT = re.compile(r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\''
                       r"|/\*[\s\S]*?\*/|//[^\n]*|#[^\n]*")


def code_only(text):
    """The text with no strings and no comments: only code can keep a removed file alive."""
    return CODE_TEXT.sub(" ", text)


def names_removed(root, tests, removed):
    """The reasons that an acceptance test names a file that the plan removes: the test would keep
    that code alive. The name of the file with no extension, as a whole word of the code (a string or a comment,
    such as a path that the test checks is gone, does not count)."""
    out = []
    for t in tests:
        try:
            with open(os.path.join(root, t["path"]), encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        for path in removed:
            name = stem(path)
            if len(name) >= 3 and re.search(r"(?<![\w$])%s(?![\w$])" % re.escape(name), code_only(text)):
                out.append("%s names %s, a file that the plan removes (%s). Call the code only through the entry "
                           "points of the intent, as they are after the change" % (t["path"], name, path))
    return out


def _move(source, target):
    if os.path.isfile(source):
        os.makedirs(os.path.dirname(target), exist_ok=True)
        os.replace(source, target)


def hide(root, entry, keep=()):
    """The test and its support files go into .temper/acceptance/files/ (a support file of two tests moves once).
    A path in keep stays: a support file that a test in the project also needs."""
    for rel in [p for p in [entry["path"]] + list(entry.get("support") or []) if p not in keep]:
        _move(os.path.join(root, rel), hidden(root, rel))
    entry["where"] = "hidden"


def bring_back(root, entry):
    for rel in [entry["path"]] + list(entry.get("support") or []):
        _move(hidden(root, rel), os.path.join(root, rel))
    entry["where"] = "project"


def put_back_all(root, entries):
    """Each hidden file back at its path (abandon, and a run that ends early)."""
    for entry in entries:
        if entry.get("where") == "hidden" and (os.path.isfile(hidden(root, entry["path"])) or any(
                os.path.isfile(hidden(root, p)) for p in entry.get("support") or [])):
            bring_back(root, entry)


def _place(root, entry, rel):
    if rel == entry["path"]:
        return hidden(root, rel) if entry.get("where") == "hidden" else os.path.join(root, rel)
    here = os.path.join(root, rel)
    return here if os.path.isfile(here) else hidden(root, rel)


def changed_files(root, entry):
    """The test and the support files of the entry that do not have their recorded digests."""
    known = dict(entry.get("support_digests") or {}, **{entry["path"]: entry["digest"]})
    return [rel for rel in [entry["path"]] + sorted(known.keys() - {entry["path"]})
            if digest(_place(root, entry, rel)) != known[rel]]


def unchanged(root, entry):
    """The test and each of its support files have their recorded digests, in the project or in .temper/."""
    return not changed_files(root, entry)


def record_digests(root, entry):
    """The digests of now become the recorded digests: the person approved the change in the plan."""
    entry["digest"] = digest(_place(root, entry, entry["path"]))
    entry["support_digests"] = dict((rel, digest(_place(root, entry, rel)))
                                    for rel in entry.get("support_digests") or {})


def due_group(entry, found):
    """The group that completes the criteria of a file: the later one in the plan of now, or None."""
    order = [g["id"] for g in found["groups"]]
    groups = [found["criteria"].get(c, {}).get("group") for c in entry["criteria"]]
    known = [order.index(g) for g in groups if g in order]
    return order[max(known)] if known else None
