"""The workflow guard of Temper (a PreToolUse hook on the tool Skill).

During an active run (.temper/state.json), it denies each skill that the config key guard.skills names (exact
names, from the repository file and the user file), with a message to the model and no question to the person.
The skills temper:* always pass. With no active run, each skill passes. On each error it says nothing (fail open).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def project_root(cwd):
    path = os.path.realpath(cwd)
    while True:
        if os.path.exists(os.path.join(path, ".git")):
            return path
        parent = os.path.dirname(path)
        if parent == path:
            return None
        path = parent


def decide(data):
    """The reason of a deny, or None."""
    if data.get("tool_name") != "Skill":
        return None
    skill = str((data.get("tool_input") or {}).get("skill") or "").strip()
    if not skill or skill.startswith("temper:"):
        return None
    root = project_root(data["cwd"])
    if root is None or os.path.islink(os.path.join(root, ".temper")):
        return None
    try:
        with open(os.path.join(root, ".temper", "state.json"), encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError):
        return None  # no active run
    if not isinstance(state, dict):
        return None
    from temper_lib import config
    if skill not in config.load(root, rules=False)["guard.skills"]:
        return None
    return ("A Temper run is active (stage %s). The skill %s is in `guard.skills`. Continue the run with "
            "`/temper:temper`, or stop the run first." % (state.get("stage") or "unknown", skill))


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
