"""The config, .claude/temper.config.yaml: twelve keys, in a small part of YAML.

The CLI uses the standard library only, so it reads only this form: a key with an inline list, a key with
"- item" lines, a key with one word (plan.review), check.commands with one indented "name: command" line for
each command, check.env with one indented "NAME: value" line for each variable, and branch.name with one form.

A project rule that the intent declares (rules.py) wins over the config for the run: load gives the config with
the declared rules of the active run on top; load(root, rules=False) gives the file only.

The user file, ~/.config/temper/config.yaml, comes first: a profile on the machine of a person cannot write into
each repository. It may hold only USER_KEYS. events.command and pipeline.quality-gate of the repository file win;
the lists guard.skills and packs add up. sources(root) names the file of each of these keys, for the report.
"""
import json
import os
import re
import shlex

from temper_lib.store import Stop

REL = os.path.join(".claude", "temper.config.yaml")
PACKS = ("tdd", "security", "quality", "git", "api-design", "performance", "architecture")
LISTS = ("packs", "review.block-on", "autonomy.park-on-touch", "review.guidelines", "request.labels", "guard.skills",
         "pipeline.bot-authors")
COMMANDS = ("test", "coverage", "lint", "security", "format")  # format: only the Pipeline stage runs it
MAPS = ("check.commands", "check.env")
WORDS = {"plan.review": ("auto", "always", "never")}  # a key with one word of a fixed set
SCALARS = ("branch.name", "events.command", "pipeline.quality-gate")  # a key with one value of a checked form
USER_REL = os.path.join(".config", "temper", "config.yaml")  # in the home folder of the person
USER_KEYS = ("events.command", "guard.skills", "packs", "pipeline.quality-gate")  # the keys that the user file may hold
FIELDS = ("user", "key", "slug")  # the fields of a branch form
# The places of review guidelines that the first run offers. Temper uses only the paths that the person chose.
GUIDELINE_PLACES = ("REVIEW.md", ".claude/review-profiles/")
VARIABLE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def defaults():
    return {"packs": ["tdd", "security", "architecture"], "review.block-on": ["critical", "high"],
            "autonomy.park-on-touch": [], "plan.review": "auto", "check.commands": {}, "check.env": {},
            "review.guidelines": None,  # None: no key, so the first run may ask
            "branch.name": None,  # None: feature/{key}-{slug}, or fix/{key}-{slug} for a bug run
            "events.command": None, "request.labels": [], "guard.skills": [],
            "pipeline.bot-authors": [],  # the names of review bots that the host does not mark as a bot
            "pipeline.quality-gate": None}  # sonarqube:<project key>: item 12 of Pipeline


def user_path():
    """The user file: ~/.config/temper/config.yaml (the home folder of HOME). TEMPER_USER_FILE sets another path:
    the test runner points it to no file, so the file of the developer never changes a test."""
    return os.environ.get("TEMPER_USER_FILE") or os.path.join(os.path.expanduser("~"), USER_REL)


def is_pack_path(entry):
    """A pack entry with a / or the end .md is a file path; else it is the name of a built-in pack."""
    return "/" in entry or entry.endswith(".md")


def _gate_problem(value):
    from temper_lib import pipequality  # here: pipequality reads no config
    return pipequality.form_problem(value)


def command_problem(value):
    """Why events.command cannot run, or None: Temper splits it as a shell does, and runs it with no shell."""
    try:
        return None if shlex.split(value) else "the value of events.command is empty"
    except ValueError as e:
        return "Temper cannot split events.command into a program and its arguments (%s)" % e


def form_problem(form):
    """Why a branch form cannot be used, or None: each field is {user}, {key} or {slug}, and {slug} is there."""
    fields = re.findall(r"\{([^{}]*)\}", form)
    unknown = [f for f in fields if f not in FIELDS]
    if unknown:
        return "the branch form %s has the field {%s}; the fields are {user}, {key} and {slug}" % (form, unknown[0])
    if "slug" not in fields:
        return "the branch form %s has no {slug}" % form
    if re.search(r"[{}\s]", re.sub(r"\{(?:user|key|slug)\}", "", form)):
        return "the branch form %s has a space or a brace outside a field" % form
    return None


def _bad(number, text, name=".claude/temper.config.yaml"):
    where = " line %d:" % number if number else ":"
    return Stop("The file %s%s %s" % (name, where, text))


def _strip_comment(line):
    out, quote = [], None
    for i, ch in enumerate(line):
        if quote:
            quote = None if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            break
        out.append(ch)
    return "".join(out).rstrip()


def _scalar(text):
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        return text[1:-1]
    return text


def _inline_list(text, number, key, name):
    inner = text.strip()[1:-1].strip()
    if not inner:
        return []
    items = re.findall(r"""\s*("[^"]*"|'[^']*'|[^,]+)\s*(?:,|$)""", inner)
    return [_scalar(i) for i in items if _scalar(i)] or _fail(number, key, name)


def _fail(number, key, name):
    raise _bad(number, "the value of %s is not a list in a form that Temper reads." % key, name)


def parse(text, name=".claude/temper.config.yaml", user=False):
    """The keys of one file, over the defaults. With user, the file is the user file: only USER_KEYS."""
    return _parse(text, name, user)[0]


def _parse(text, label, user):
    """(the keys over the defaults, the set of keys that the file sets)."""
    bad = lambda number, why: _bad(number, why, label)  # noqa: E731
    result, seen = defaults(), set()
    key, block = None, None
    for number, raw in enumerate(text.splitlines(), 1):
        line = _strip_comment(raw)
        if not line.strip():
            continue
        if line[0] in " \t":
            body = line.strip()
            if key in LISTS and block is not None and body.startswith("- "):
                block.append(_scalar(body[2:]))
            elif key == "check.commands" and block is not None and ":" in body:
                name, _, value = body.partition(":")
                name, value = name.strip(), _scalar(value)
                if name not in COMMANDS:
                    raise bad(number, "check.commands has no command %s. The names are: %s."
                               % (name, ", ".join(COMMANDS)))
                if not value:
                    raise bad(number, "the command %s is empty." % name)
                block[name] = value
            elif key == "check.env" and block is not None and ":" in body:
                name, _, value = body.partition(":")
                name = name.strip()
                if not VARIABLE.match(name):
                    raise bad(number, "check.env: %s is not a name of a variable." % name)
                block[name] = _scalar(value)
            else:
                raise bad(number, "Temper cannot read this line.")
            continue
        match = re.match(r"^([A-Za-z][\w.-]*)\s*:(.*)$", line)
        if not match:
            raise bad(number, "Temper cannot read this line.")
        key, value = match.group(1), match.group(2).strip()
        if key not in result:
            raise bad(number, "%s is not a key of Temper. The keys are: %s." % (key, ", ".join(result)))
        if user and key not in USER_KEYS:
            raise bad(number, "%s cannot be in the user file: it applies to each person of a repository. Move it "
                              "to .claude/temper.config.yaml of the repository. The user file may hold only: %s."
                      % (key, ", ".join(USER_KEYS)))
        if key in seen:
            raise bad(number, "the key %s is there two times." % key)
        seen.add(key)
        if key in SCALARS:
            block, value = None, _scalar(value)
            check = {"branch.name": form_problem, "pipeline.quality-gate": _gate_problem}.get(key, command_problem)
            problem = check(value) if value else \
                "the value of %s is empty" % key
            if problem:
                raise bad(number, problem + ".")
            result[key] = value
        elif key in WORDS:
            block = None
            if _scalar(value) not in WORDS[key]:
                raise bad(number, "the value of %s must be one of: %s." % (key, ", ".join(WORDS[key])))
            result[key] = _scalar(value)
        elif key in MAPS:
            if value:
                raise bad(number, "%s needs one indented line for each %s." % (
                    key, "command, as name: command" if key == "check.commands" else "variable, as NAME: value"))
            block = result[key] = {}
        elif not value:
            block = result[key] = []
        elif value.startswith("[") and value.endswith("]"):
            block = None
            result[key] = _inline_list(value, number, key, label)
        else:
            raise bad(number, "the value of %s must be a list, for example [a, b]." % key)
    unknown = [p for p in result["packs"] if p not in PACKS and not is_pack_path(p)]
    if unknown:
        raise bad(0, "packs names an unknown pack: %s. The packs are: %s, or the path of a .md file."
                  % (", ".join(unknown), ", ".join(PACKS)))
    if user:
        relative = [p for p in result["packs"] if is_pack_path(p) and not (os.path.isabs(p) or p.startswith("~"))]
        if relative:
            raise bad(0, "the pack path %s is relative. In the user file a pack path is absolute or starts with ~."
                      % relative[0])
    return result, seen


def _read(path, name, user=False):
    """(keys, seen) of one file, or None when the file is not there."""
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return _parse(f.read(), name, user)
    except (OSError, UnicodeDecodeError):
        raise _bad(0, "Temper cannot read it.", name)


def _files(root):
    """(repository keys or None, user keys or None)."""
    return _read(os.path.join(root, REL), REL), _read(user_path(), "~/" + USER_REL.replace(os.sep, "/"), True)


def _merge(repo_file, user_file):
    result = dict(repo_file[0]) if repo_file else defaults()
    if user_file:
        repo_seen = repo_file[1] if repo_file else set()
        conf, seen = user_file
        for key in ("events.command", "pipeline.quality-gate"):  # the repository file wins
            if key in seen and key not in repo_seen:
                result[key] = conf[key]
        for key in ("guard.skills", "packs"):  # the two lists add up
            if key in seen:
                result[key] = result[key] + [v for v in conf[key] if v not in result[key]]
    return result


def load(root, rules=True):
    result = _merge(*_files(root))
    return _with_rules(root, result) if rules else result


def sources(root):
    """{key: where it comes from} for each key of USER_KEYS that a file sets: "repository file", "user file",
    or "repository file and user file" (a list that adds up). With no file, {}."""
    repo_conf, user_conf = _files(root)
    out = {}
    for key in USER_KEYS:
        where = [n for n, c in (("repository file", repo_conf), ("user file", user_conf)) if c and key in c[1]]
        if key in ("events.command", "pipeline.quality-gate") and len(where) == 2:
            where = ["repository file (it wins over the user file)"]
        if where:
            out[key] = " and ".join(where)
    return out


def pack_files(root):
    """The pack entries of the config that are file paths, as absolute paths. A path that does not exist stops
    with what to change."""
    out = []
    for entry in load(root, rules=False)["packs"]:
        if not is_pack_path(entry):
            continue
        path = os.path.normpath(os.path.join(root, os.path.expanduser(entry)))
        if not os.path.isfile(path):
            raise _bad(0, "packs names %s, and it does not exist. Change the path or remove it, then start again."
                       % entry)
        out.append(path)
    return out


def _with_rules(root, result):
    """The project rules of the active run on top of the config: the project instructions win (the owner,
    2026-12-16). The intent declares them, and its checks keep them in the state."""
    try:
        with open(os.path.join(root, ".temper", "state.json"), encoding="utf-8") as f:
            declared = (json.load(f) or {}).get("project_rules") or {}
    except (OSError, ValueError, AttributeError):
        return result
    commands, rules = dict(result["check.commands"]), declared.get("commands") or {}
    commands.update((n, r["command"]) for n, r in rules.items() if n in COMMANDS)
    if "test" in rules and "coverage" not in rules and commands.get("coverage") and \
            result["check.commands"].get("coverage") == result["check.commands"].get("test"):
        commands["coverage"] = commands["test"]  # one run for both, as the config had (a real run, 2026-12-16)
    result["check.commands"] = commands
    if declared.get("branch"):
        result["branch.name"] = declared["branch"]["form"]
    return result


def guideline_files(root):
    """The files of review.guidelines, relative to the root: each file, and each .md file of a folder. A path
    that does not exist stops the run."""
    out = []
    for rel in load(root)["review.guidelines"] or []:
        path = os.path.join(root, rel)
        if os.path.isfile(path):
            out.append(rel)
        elif os.path.isdir(path):
            out += sorted(os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/")
                          for d, _, names in os.walk(path) for n in names if n.endswith(".md"))
        else:
            raise _bad(0, "review.guidelines names %s, and it does not exist. Change the path or remove it, then "
                          "start again." % rel)
    return out


def guideline_places(root):
    """The places of GUIDELINE_PLACES that exist, when review.guidelines is not in the config."""
    return [p for p in GUIDELINE_PLACES if os.path.exists(os.path.join(root, p))] \
        if load(root)["review.guidelines"] is None else []


def guideline_lines(root):
    """The line of the review prompts that gives the paths of the guidelines, not their text."""
    files = guideline_files(root)
    return ["The review guidelines of this project: %s. Read each one whole, and each file that one names by path. "
            "Obey your rules for a guideline." % ", ".join(files)] if files else []
