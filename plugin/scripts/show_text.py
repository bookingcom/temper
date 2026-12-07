"""The show text of Temper (a MessageDisplay hook; SPEC 12, item 3).

The CLI keeps its last show in .temper/show.txt. When the text of the main conversation has a line
[temper show], this hook shows that text, in a block of plain text, in place of the line. While a run is active
(the lock is there), other text of the main conversation shows in italics after "Claude:", the name of this
host, so the person sees which words are the model's own (SPEC 12, item 3). A hook of a different host writes
its own name. A line of the CLI ("Temper: ...") and a line of the question that waits are
not marked. It is display only: the model and the transcript keep the text. With no file, and on each error, it
says nothing, and the text shows as it is (fail open).
"""
import json
import os
import sys

MARKER = "[temper show]"


def project_root(cwd):
    path = os.path.realpath(cwd)
    while True:
        if os.path.exists(os.path.join(path, ".git")):
            return path
        parent = os.path.dirname(path)
        if parent == path:
            return None
        path = parent


HOST = "Claude"


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def _question_lines(temper):
    """The lines of the question that waits: the model prints a question with typed text (SPEC 4)."""
    try:
        ask = json.loads(_read(os.path.join(temper, "ask.json")) or "{}")
    except ValueError:
        return set()
    texts = [ask.get("question") or ""] + [q.get("question") or "" for q in ask.get("questions") or []]
    return {line.strip() for text in texts for line in str(text).splitlines() if line.strip()}


def _is_marker(line):
    return line.strip().strip("`").strip() == MARKER


def _from_temper(line, temper_lines):
    return line.startswith(("Temper: ", "Temper · ")) or line.strip() in temper_lines


def display(event):
    delta = event.get("delta")
    if not isinstance(delta, str) or not delta:
        return None
    root = project_root(event["cwd"])
    if root is None or os.path.islink(os.path.join(root, ".temper")):
        return None
    temper = os.path.join(root, ".temper")
    show = (_read(os.path.join(temper, "show.txt")) or "").rstrip("\n")
    active = os.path.exists(os.path.join(temper, "lock"))
    if not show and not active:
        return None
    temper_lines = _question_lines(temper) if active else set()
    lines, changed, own = [], False, False
    for line in delta.splitlines(True):
        if _is_marker(line):
            own = False
            if show:
                changed = True
                lines.append("```text\n" + show + "\n```" + ("\n" if line.endswith("\n") else ""))
                continue
        elif active and line.strip() and not _from_temper(line, temper_lines):
            body, end = line.rstrip("\n"), line[len(line.rstrip("\n")):]
            indent = body[:len(body) - len(body.lstrip())]
            lines.append("%s_%s%s_%s" % (indent, "" if own else HOST + ": ", body.strip(), end))
            own, changed = True, True
            continue
        elif line.strip():
            own = False
        lines.append(line)
    return "".join(lines) if changed else None


def main():
    try:
        for stream in (sys.stdin, sys.stdout):
            stream.reconfigure(encoding="utf-8")
        text = display(json.loads(sys.stdin.read()))
    except Exception:  # fail open on each error
        return 0
    if text is not None:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "MessageDisplay", "displayContent": text}},
                         ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
