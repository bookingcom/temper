"""The start line and the summary, in their fixed form."""

import os
import re
import textwrap

RULE = "━" * 6
LABEL = 10
WIDTH = 60
GLUE = 30


AGENT_FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "agents")


def model(name, folder=AGENT_FOLDER):
    """The value of `model:` in the front matter of the agent file, or None."""
    try:
        with open(os.path.join(folder, name + ".md"), encoding="utf-8") as f:
            lines = f.read().split("\n")
    except (OSError, UnicodeDecodeError):
        return None
    if not lines or lines[0].strip() != "---":
        return None
    for line in lines[1:]:
        if line.strip() == "---":
            return None
        key, _, value = line.partition(":")
        if key.strip() == "model" and value.strip():
            return value.strip()
    return None


def paren(name):
    """' (sonnet)' after the name of an agent, or nothing when its file names no model."""
    found = model(name)
    return " (%s)" % found if found else ""


ROUTES = {"full": ("intent", "plan", "build", "review", "check", "finish"),
          "lite": ("intent", "build", "review", "check", "finish"),
          "bug": ("rca", "fix", "review", "check", "finish")}


def stage_number(state, name):
    """(the number of the stage, the number of stages of the route): a summary counts the stages of its route."""
    order = ROUTES.get(state.get("route"), ROUTES["full"])
    return order.index(name) + 1, len(order)


def start_line(stage, agent, model):
    return "Temper · %s · agent: %s%s · started" % (stage, agent, " (%s)" % model if model else "")


def _row(label, lines):
    out = []
    for i, line in enumerate(lines):
        head = label if i == 0 else ""
        out.append(" " + (head + " " if len(head) >= LABEL else head.ljust(LABEL)) + line)
    return out


def short(text, most):
    """The text in one line, cut at a word to most characters and marked with an ellipsis; None with no text."""
    text = " ".join(str(text or "").split()).rstrip(" .")
    if len(text) > most:
        cut = text[:most - 1]
        text = (cut.rsplit(" ", 1)[0] if " " in cut else cut).rstrip(" ,;:.") + "\u2026"
    return text or None


def wrap(text, indent):
    """The text in lines of at most WIDTH characters; each line after the first starts with indent spaces.
    A short part in brackets stays on one line."""
    glued = re.sub(r"\([^()]{0,%d}\)" % GLUE, lambda m: m.group(0).replace(" ", "\0"), text)
    lines = textwrap.wrap(glued, WIDTH, subsequent_indent=" " * indent, break_long_words=False,
                          break_on_hyphens=False) or [""]
    out = []
    for line in (line.replace("\0", " ") for line in lines):
        while len(line) > WIDTH:  # a word longer than a line (a long test command): break it after . or /
            cut = max(line.rfind(c, 0, WIDTH) for c in "./")
            if cut <= indent:
                break
            out.append(line[:cut + 1])
            line = " " * indent + line[cut + 1:]
        out.append(line)
    return out


def duration(seconds):
    return "%d s" % round(seconds) if seconds < 59.5 else "%d min" % round(seconds / 60.0)


def summary(stage, number, total, agent, model, seconds, made, checks, details, next_text, made_label="Made"):
    """checks: list of (result, text); details: list of (label, [lines]); made: a line, or a list of lines.
    A check line longer than the box goes on the next lines, indented by two."""
    lines = ["━━ Temper · %s · done ━━" % stage]
    who = "agent: %s%s" % (agent, " (%s)" % model if model else "") if agent else "the CLI, no model"  # a stage with no agent (5)
    lines.append(" Stage %d of %d      %s      %s" % (number, total, who, duration(seconds)))
    lines += _row(made_label, made if isinstance(made, list) else [made])
    checked = ["[%s] %s" % (result, text) for result, text in checks]
    lines += _row("Checks", [p for c in checked for p in (wrap(c, 2) if len(c) > WIDTH + 3 else [c])])
    for label, rows in details:
        lines += _row(label, rows)
    lines += _row("Next", [p for line in next_text.split("\n")  # a link stays whole, so it can be clicked
                           for p in ([line] if "://" in line else wrap(line, 0))])
    lines.append(RULE)
    return "\n".join(lines)


def id_list(ids):
    """AC-01 to AC-09 for a run of three or more numbers in sequence; else the ids with commas."""
    nums = [int(re.sub(r"\D", "", i) or -1) for i in ids]
    out, start = [], 0
    for k in range(1, len(ids) + 1):
        if k == len(ids) or nums[k] != nums[k - 1] + 1 or not re.match(r"^AC-\d+$", ids[k]):
            out.append("%s to %s" % (ids[start], ids[k - 1]) if k - start >= 3 else ", ".join(ids[start:k]))
            start = k
    return ", ".join(out)


QUESTION_WIDTH = 74


def ask(qid, question, options=None):
    """The one form of a question: options as (label, description), or typed text with no options."""
    if options is None:
        return {"id": qid, "header": "Temper", "question": question, "free_text": True}
    return {"id": qid, "header": "Temper", "question": question,
            "options": [{"label": l, "description": d} for l, d in options], "free_text": False}


def question_text(text):
    """Each line of a question in lines of at most 74 characters: a dialog of a host cuts a long line, and the
    words in its middle are lost. A line that goes on keeps its indent, and 4 more spaces."""
    out = []
    for line in text.splitlines() or [""]:
        indent = line[:len(line) - len(line.lstrip(" "))]
        out += textwrap.wrap(line, QUESTION_WIDTH, subsequent_indent=indent + "    ", break_long_words=False,
                             break_on_hyphens=False) or [line]
    return "\n".join(out)
