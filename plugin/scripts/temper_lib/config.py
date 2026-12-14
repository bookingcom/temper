"""The config, .claude/temper.config.yaml: seven keys, in a small part of YAML.

The CLI uses the standard library only, so it reads only this form: a key with an inline list, a key with
"- item" lines, a key with one word (plan.review), check.commands with one indented "name: command" line for
each command, and check.env with one indented "NAME: value" line for each variable.
"""
import os
import re

from temper_lib.store import Stop

REL = os.path.join(".claude", "temper.config.yaml")
PACKS = ("tdd", "security", "quality", "git", "api-design", "performance", "architecture")
LISTS = ("packs", "review.block-on", "autonomy.park-on-touch", "review.guidelines")
COMMANDS = ("test", "coverage", "lint", "security")
MAPS = ("check.commands", "check.env")
WORDS = {"plan.review": ("auto", "always", "never")}  # a key with one word of a fixed set
# The places of review guidelines that the first run offers. Temper uses only the paths that the person chose.
GUIDELINE_PLACES = ("REVIEW.md", ".claude/review-profiles/")
VARIABLE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def defaults():
    return {"packs": ["tdd", "security", "architecture"], "review.block-on": ["critical", "high"],
            "autonomy.park-on-touch": [], "plan.review": "auto", "check.commands": {}, "check.env": {},
            "review.guidelines": None}  # None: no key, so the first run may ask


def _bad(number, text):
    where = " line %d:" % number if number else ":"
    return Stop("The file .claude/temper.config.yaml%s %s" % (where, text))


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


def _inline_list(text, number, key):
    inner = text.strip()[1:-1].strip()
    if not inner:
        return []
    items = re.findall(r"""\s*("[^"]*"|'[^']*'|[^,]+)\s*(?:,|$)""", inner)
    return [_scalar(i) for i in items if _scalar(i)] or _fail(number, key)


def _fail(number, key):
    raise _bad(number, "the value of %s is not a list in a form that Temper reads." % key)


def parse(text):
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
                    raise _bad(number, "check.commands has no command %s. The names are: %s."
                               % (name, ", ".join(COMMANDS)))
                if not value:
                    raise _bad(number, "the command %s is empty." % name)
                block[name] = value
            elif key == "check.env" and block is not None and ":" in body:
                name, _, value = body.partition(":")
                name = name.strip()
                if not VARIABLE.match(name):
                    raise _bad(number, "check.env: %s is not a name of a variable." % name)
                block[name] = _scalar(value)
            else:
                raise _bad(number, "Temper cannot read this line.")
            continue
        match = re.match(r"^([A-Za-z][\w.-]*)\s*:(.*)$", line)
        if not match:
            raise _bad(number, "Temper cannot read this line.")
        key, value = match.group(1), match.group(2).strip()
        if key not in result:
            raise _bad(number, "%s is not a key of Temper. The keys are: %s." % (key, ", ".join(result)))
        if key in seen:
            raise _bad(number, "the key %s is there two times." % key)
        seen.add(key)
        if key in WORDS:
            block = None
            if _scalar(value) not in WORDS[key]:
                raise _bad(number, "the value of %s must be one of: %s." % (key, ", ".join(WORDS[key])))
            result[key] = _scalar(value)
        elif key in MAPS:
            if value:
                raise _bad(number, "%s needs one indented line for each %s." % (
                    key, "command, as name: command" if key == "check.commands" else "variable, as NAME: value"))
            block = result[key] = {}
        elif not value:
            block = result[key] = []
        elif value.startswith("[") and value.endswith("]"):
            block = None
            result[key] = _inline_list(value, number, key)
        else:
            raise _bad(number, "the value of %s must be a list, for example [a, b]." % key)
    unknown = [p for p in result["packs"] if p not in PACKS]
    if unknown:
        raise _bad(0, "packs names an unknown pack: %s. The packs are: %s." % (", ".join(unknown), ", ".join(PACKS)))
    return result


def load(root):
    path = os.path.join(root, REL)
    if not os.path.isfile(path):
        return defaults()
    try:
        with open(path, encoding="utf-8") as f:
            return parse(f.read())
    except (OSError, UnicodeDecodeError):
        raise _bad(0, "Temper cannot read it.")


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
