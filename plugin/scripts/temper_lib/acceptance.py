"""The acceptance tests: the manifest, their recorded runs and digests, and the place of each file (SPEC 6.4 item 1).

After `agent-done acceptance`, each file goes into .temper/acceptance/files/, and comes back at its path when the
group that completes its criteria starts. So a test that cannot pass yet is not in the project.
"""
import json
import os
import re

from temper_lib import baseline, ledger, repo, store

MANIFEST = os.path.join(".temper", "acceptance", "manifest.json")
FORM = '{"tests": [{"path": "<path>", "criteria": ["AC-01"], "command": "<the command that runs it>"}]}'
RED, ALREADY, SAME = "red", "already true", "fails as the baseline"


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
        tests.append({"path": rel, "criteria": [c.strip() for c in item["criteria"]],
                      "command": item["command"].strip()})
    return tests, reasons


def record(root, tests):
    """Run each test, as `temper acceptance record` does. Returns the entries and a text for the agent."""
    entries, lines = [], []
    for t in tests:
        if not os.path.isfile(os.path.join(root, t["path"])):
            lines.append("%s: the file does not exist, so it did not run." % t["path"])
            continue
        result, output = ledger.run(root, "acceptance", t["path"], t["command"], judge=baseline.judge(root))
        state = SAME if result.get("same_as_baseline") else RED if result["exit"] != 0 else ALREADY
        entries.append(dict(t, result=state, digest=digest(os.path.join(root, t["path"])), where="project"))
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
        if t["path"] in before or repo.tracked(root, t["path"]):
            out.append("%s is a file that was there before you started: write new files only" % t["path"])
    named = set(c for t in tests for c in t["criteria"])
    for ident, validation in needed:
        if validation != "by hand" and ident not in named:
            out.append("%s (%s) has no acceptance test in the manifest" % (ident, validation))
    mine = set(t["path"] for t in tests)
    changed = [p for p in repo.changed_since(root, before) if p not in mine]
    if changed:
        out.append("you changed files that were there before you started: %s. Put them back as they were"
                   % ", ".join(changed))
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
    """The reasons that an acceptance test names a file that the plan removes (6.4 item 1): the test would keep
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


def hide(root, entry):
    target = hidden(root, entry["path"])
    os.makedirs(os.path.dirname(target), exist_ok=True)
    os.replace(os.path.join(root, entry["path"]), target)
    entry["where"] = "hidden"


def bring_back(root, entry):
    target = os.path.join(root, entry["path"])
    os.makedirs(os.path.dirname(target), exist_ok=True)
    os.replace(hidden(root, entry["path"]), target)
    entry["where"] = "project"


def put_back_all(root, entries):
    """Each hidden file back at its path (abandon, and a run that ends early)."""
    for entry in entries:
        if entry.get("where") == "hidden" and os.path.isfile(hidden(root, entry["path"])):
            bring_back(root, entry)


def unchanged(root, entry):
    place = hidden(root, entry["path"]) if entry.get("where") == "hidden" else os.path.join(root, entry["path"])
    return digest(place) == entry["digest"]


def due_group(entry, found):
    """The group that completes the criteria of a file: the later one in the plan of now, or None."""
    order = [g["id"] for g in found["groups"]]
    groups = [found["criteria"].get(c, {}).get("group") for c in entry["criteria"]]
    known = [order.index(g) for g in groups if g in order]
    return order[max(known)] if known else None
