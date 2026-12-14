"""The write hold of Temper (a PreToolUse hook on the tools that write a file, and on the question tool).

While a run is active and before the approval that lifts the hold, it denies a write to a file of the
project outside .temper/. While a question of the CLI waits (.temper/ask.json), it denies a question whose
words are not those of the CLI, and gives the exact question. In each other case it says nothing. On each
error it says nothing (fail open).
"""
import json
import os
import sys


def project_root(cwd):
    path = os.path.realpath(cwd)
    while True:
        if os.path.exists(os.path.join(path, ".git")):
            return path
        parent = os.path.dirname(path)
        if parent == path:
            return None
        path = parent


def held_run(root):
    temper = os.path.join(root, ".temper")
    if os.path.islink(temper):
        return None
    with open(os.path.join(temper, "state.json"), encoding="utf-8") as f:
        state = json.load(f)
    if isinstance(state, dict) and state.get("hold") is True:
        return state.get("slug") or "unknown"
    return None


def inside(path, folder):
    return path == folder or path.startswith(folder + os.sep)


def _tool_input(ask):
    """The input of the question tool for the question of the CLI."""
    tabs = ask["questions"] if "questions" in ask else [ask]
    return {"questions": [{"header": t["header"], "question": t["question"], "multiSelect": False,
                           "options": [{"label": o["label"], "description": o["description"]}
                                       for o in t["options"]]} for t in tabs]}


def _flat(text):
    """The words of a text: a moved line break or a second space is not a change of a word."""
    return " ".join(str(text).split())


def _words(tool_input):
    return [(_flat(q["header"]), _flat(q["question"]), [(_flat(o["label"]), _flat(o["description"]))
                                                        for o in q["options"]]) for q in tool_input["questions"]]


def decide_question(data):
    root = project_root(data["cwd"])
    if root is None or os.path.islink(os.path.join(root, ".temper")):
        return None
    with open(os.path.join(root, ".temper", "ask.json"), encoding="utf-8") as f:
        ask = json.load(f)
    if ask.get("free_text"):
        return None
    expected = _tool_input(ask)
    if _words(data["tool_input"]) == _words(expected):
        return None
    return ("Temper: ask the question of the CLI word for word. Use exactly this input of the question tool:\n"
            + json.dumps(expected, ensure_ascii=False))


def decide(data):
    if data.get("tool_name") == "AskUserQuestion":
        return decide_question(data)
    cwd = data["cwd"]
    tool_input = data.get("tool_input") or {}
    target = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not target:
        return None
    root = project_root(cwd)
    if root is None:
        return None
    slug = held_run(root)
    if slug is None:
        return None
    path = os.path.realpath(os.path.join(cwd, target))
    if not inside(path, root) or inside(path, os.path.join(root, ".temper")):
        return None
    return ("Temper changes no project file of the run %s until you approve its plan, also while the run is "
            "stopped. Only files in .temper/ can change now. To end the run: /temper:temper abandon" % slug)


def main():
    try:
        reason = decide(json.loads(sys.stdin.read()))
    except Exception:
        return 0
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
