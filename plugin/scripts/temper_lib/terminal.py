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


def start_line(stage, agent, model, state=None):
    """The start line of an agent, one line. With the state: the time of the last start of the same agent in the
    same stage, when it took a minute or more. The rows of where go to the screen only (store.keep_show)."""
    line = "Temper · %s · agent: %s%s" % (stage, agent, " (%s)" % model if model else "")
    if state is None:
        return line + " · started"
    last = [a.get("seconds") for a in state.get("agents") or []
            if a.get("name") == agent and a.get("stage") == state.get("stage") and (a.get("seconds") or 0) >= 60]
    if last:
        line += " · the last start took %s" % duration(last[-1])
    return line + " · started"


NAMES = {"intent": "Intent", "plan": "Plan", "build": "Build", "review": "Review", "check": "Check",
         "finish": "Finish", "rca": "Root cause", "fix": "Fix"}
DONE, NOW, NEXT = " ✓", " ▶", ""  # ✓ done, ▶ now, nothing for a step that comes later
ARROW = " › "
WHERE_WIDTH = 58  # not in a box: the longest row Path of the full route fits on one line (under QUESTION_WIDTH)


def stage_steps(state):
    """[(the name of the step, its mark)] of the stage of now, from the state; [] for a stage of one step."""
    stage, step = state.get("stage"), state.get("step") or ""

    def marks(names, now):
        return [(n, DONE if i < now else NOW if i == now else NEXT) for i, n in enumerate(names)]
    if stage == "intent" and step == "intent-question":  # the questions are not the approval (a real run, 2026-12-15)
        return marks(["write", "checks", "your answers", "your approval"], 2)
    if stage in ("intent", "rca"):
        return marks(["write", "checks", "your approval"],
                     0 if step.endswith("-agent") else 1 if step.endswith("-checks") else 2)
    if stage == "plan":
        return _plan_steps(state, step, marks)
    if stage == "build" and state.get("groups"):
        out = []
        for g in state["groups"]:
            now = g["id"] == state.get("group") and g.get("status") != "done"
            out.append((g["id"], DONE if g.get("status") == "done" else NOW if now else NEXT))
        return out
    if stage == "review":
        repairing = bool(state.get("review_repairs")) or step in ("review-repair-agent", "rewrite-agent",
                                                                  "change-agent")
        names = ["review"] + (["verify"] if state.get("verify_for") or step == "verify-agent" else []) + (
            ["repair", "review again"] if repairing else [IF_NEEDED % "repair", IF_NEEDED % "review again"])
        now = (names.index("verify") if step == "verify-agent" else names.index("repair")
               if step in ("review-repair-agent", "rewrite-agent", "change-agent")
               else names.index("review again") if state.get("review_repairs") else 0)
        return marks(names, now)
    return []


IF_NEEDED = "%s (if needed)"  # a step that runs only with a blocking finding (a real run, 2026-12-15)


def _plan_steps(state, step, marks):
    repairing = bool(state.get("plan_repair")) or state.get("plan_round", 0) > 1
    names = ["write", "checks", "review"] + (["repair", "review again"] if repairing else [
        IF_NEEDED % "repair", IF_NEEDED % "review again"]) + ["your approval"]
    if state.get("plan_review_skipped") and not step.startswith("plan-decide"):  # a decision comes from a review
        names = ["write", "checks", "your approval"]
    reviews = state.get("plan_reviews") or []
    if step.startswith("plan-decide"):
        names[3] = "your decision"
        return marks(names, 3)
    if step == "plan-agent":
        return marks(names, 3 if state.get("plan_repair") and len(names) > 3 else 0)
    if step == "plan-checks":
        return marks(names, 1)
    if step == "plan-review-agent":
        return marks(names, 4 if state.get("plan_round", 1) > 1 else 2)
    if len(names) > 3 and reviews and reviews[-1].get("round", 1) == 1:  # no repair ran: the plan went on
        names = names[:3] + names[5:]
    return marks(names, len(names) - 1)


def where(state):
    """The rows Path (the stages of the route) and the steps of the stage of now, with ✓ and ▶."""
    order = ROUTES.get(state.get("route"), ROUTES["full"])
    here = order.index(state["stage"]) if state.get("stage") in order else -1
    path = [(NAMES[s], DONE if i < here else NOW if i == here else NEXT) for i, s in enumerate(order)]
    out = _row("Path", _chain(path))
    steps = stage_steps(state)
    if len(steps) > 1:
        out += _row(NAMES.get(state.get("stage"), ""), _chain(steps))
    return out


def _chain(items):
    """The items joined with ›, in lines of at most WHERE_WIDTH characters, broken between two items."""
    lines, now = [], ""
    for name, mark in items:
        part = name + mark
        if now and len(now) + len(ARROW) + len(part) > WHERE_WIDTH:
            lines.append(now + ARROW.rstrip())
            now = part
        else:
            now = now + ARROW + part if now else part
    return lines + [now]


def _row(label, lines):
    out = []
    for i, line in enumerate(lines):
        head = label if i == 0 else ""
        out.append(" " + (head + " " if len(head) >= LABEL else head.ljust(LABEL)) + line)
    return out


row = _row  # a labeled row of a box, for the other modules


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
        while len(line) > WIDTH:  # a word longer than a line (a long test command, a long file name): break it
            cut = max(line.rfind(c, 0, WIDTH) for c in "./")  # after . or /, else after -
            cut = cut if cut > indent else line.rfind("-", 0, WIDTH)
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
    work, whole = seconds if isinstance(seconds, tuple) and len(seconds) == 2 else (seconds, None)
    took = duration(work) + (", %s with your answers" % duration(whole) if whole and whole - (work or 0) >= 60
                             else "")  # the time of Temper alone, and with the waits for the person (2026-12-15)
    lines.append(" Stage %d of %d      %s      %s" % (number, total, who, took))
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


BACK_LINE = "Or type Back: the question before comes again, and nothing changes."


def ask(qid, question, options=None):
    """The one form of a question: options as (label, description), or typed text with no options."""
    if options is None:
        return {"id": qid, "header": "Temper", "question": question + "\n" + BACK_LINE, "free_text": True}
    return {"id": qid, "header": "Temper", "question": question,
            "options": [{"label": l, "description": d} for l, d in options], "free_text": False}


QUESTION_LIMIT = 1500  # the characters of a question: the question tool of a host refuses more than about 2,000
FACTS_ABOVE = "The facts are above."


def fit(action):
    """A question longer than QUESTION_LIMIT keeps its first line, the line FACTS_ABOVE and its lines from
    "What to do" on; the lines between go to the show, which the orchestrator prints before the question. The hook
    compares the question with ask.json word for word, so the hook and the question tool agree. A question of typed
    text is printed, not asked with the tool: it stays as it is."""
    if action.get("action") != "ask":
        return
    tabs = action["ask"]["questions"] if "questions" in action["ask"] else [action["ask"]]
    facts = []
    for tab in tabs:
        text = tab.get("question") or ""
        if tab.get("free_text") or len(text) <= QUESTION_LIMIT:
            continue
        lines = text.splitlines()
        cut = next((i for i, line in enumerate(lines) if i and line.strip().startswith("What to do")), len(lines))
        tail = lines[cut:]
        short = "\n".join([lines[0], FACTS_ABOVE] + tail)
        if len(short) > QUESTION_LIMIT:
            short, tail = "\n".join([lines[0], FACTS_ABOVE]), []
        facts.append("\n".join(lines[1:len(lines) - len(tail)]))
        tab["question"] = short
    if facts:
        action["show"] = "\n\n".join(([action["show"]] if action.get("show") else []) + facts)


def question_text(text):
    """Each line of a question in lines of at most 74 characters: a dialog of a host cuts a long line, and the
    words in its middle are lost. A line that goes on keeps its indent, and 4 more spaces."""
    out = []
    for line in text.splitlines() or [""]:
        indent = line[:len(line) - len(line.lstrip(" "))]
        out += textwrap.wrap(line, QUESTION_WIDTH, subsequent_indent=indent + "    ", break_long_words=False,
                             break_on_hyphens=False) or [line]
    return "\n".join(out)
