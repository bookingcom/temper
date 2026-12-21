"""The commit gate and its installer: `init` and `init --remove`.

The gate is a git pre-commit hook in a folder of its own inside the git folder. On the branch of the run,
after the approval that lifts the hold, it refuses a commit while gates.json has a fail that the person did not
accept. It lets a commit of the CLI through (TEMPER_COMMIT). On each error it lets the commit through.
"""
import json
import os
import shutil

from temper_lib import repo, store

FOLDER = "temper-hooks"
MARK = "installed.json"

HOOK = r"""#!/bin/sh
# The commit gate of Temper. "/temper:temper init --remove" takes it away.
[ -n "$TEMPER_COMMIT" ] && exit 0
command -v python3 >/dev/null 2>&1 || exit 0
python3 -I - <<'TEMPER_GATE'
import json, os, subprocess, sys
try:
    def git(*args):
        return subprocess.run(["git"] + list(args), capture_output=True, text=True).stdout.strip()
    temper = os.path.join(git("rev-parse", "--show-toplevel"), ".temper")
    if os.path.islink(temper):
        sys.exit(0)
    with open(os.path.join(temper, "state.json"), encoding="utf-8") as f:
        state = json.load(f)
    if state.get("hold") is not False or git("symbolic-ref", "-q", "--short", "HEAD") != state.get("branch"):
        sys.exit(0)
    with open(os.path.join(temper, "gates.json"), encoding="utf-8") as f:
        rows = json.load(f)["rows"]
    failed = [r["check"] for r in rows if r.get("result") == "fail" and not r.get("accepted")]
except SystemExit:
    raise
except Exception:
    sys.exit(0)
if failed:
    print("Temper refused this commit: the run %s has a check that failed and that you did not accept:"
          % state.get("slug"))
    for check in failed:
        print("  [fail] %s" % check)
    print("Answer the question of the run (/temper:temper). To finish by hand and keep the record of the run: "
          "/temper:temper handoff. To end it with no record: /temper:temper abandon")
    sys.exit(1)
TEMPER_GATE
"""


def folder(root):
    common = repo.git(root, "rev-parse", "--git-common-dir").stdout.strip() or ".git"
    return os.path.join(os.path.realpath(os.path.join(root, common)), FOLDER)


def _hooks_path(root):
    return repo.git(root, "config", "--get", "core.hooksPath").stdout.strip()


def _active_hooks(root):
    """The hooks of the person in the git folder: each file that is not a `.sample` file."""
    common = os.path.dirname(folder(root))
    hooks = os.path.join(common, "hooks")
    try:
        return sorted(n for n in os.listdir(hooks)
                      if not n.endswith(".sample") and os.path.isfile(os.path.join(hooks, n)))
    except OSError:
        return []


def _ours(root):
    path = _hooks_path(root)
    return bool(path) and os.path.realpath(os.path.join(root, path)) == folder(root)


def _line(root):
    return '"%s" || exit 1' % os.path.join(folder(root), "pre-commit")


def _in_hook_of_person(root):
    path = _hooks_path(root)
    hooks = os.path.join(root, path) if path else os.path.join(os.path.dirname(folder(root)), "hooks")
    try:
        with open(os.path.join(hooks, "pre-commit"), encoding="utf-8") as f:
            return _line(root) in f.read()
    except (OSError, UnicodeDecodeError):
        return False


def there(root):
    return _ours(root) or _in_hook_of_person(root)


def install(root):
    """Write the hook into its own folder. Set core.hooksPath only when the person has no hook. Lines for the person."""
    target = folder(root)
    os.makedirs(target, exist_ok=True)
    hook = os.path.join(target, "pre-commit")
    store.write_file(hook, HOOK)
    os.chmod(hook, 0o755)
    if _ours(root):
        return ["The commit gate is installed (core.hooksPath is %s)." % target]
    if _in_hook_of_person(root):
        return ["The commit gate is installed: your pre-commit hook calls it."]
    own = _hooks_path(root)
    hooks = _active_hooks(root)
    if not own and not hooks:
        repo.git(root, "config", "core.hooksPath", target)
        store.write_file(os.path.join(target, MARK), json.dumps({"core.hooksPath": target}) + "\n")
        return ["The commit gate is installed (core.hooksPath is %s)." % target]
    where = ("core.hooksPath is %s" % own) if own else ("hooks in .git/hooks: %s" % ", ".join(hooks))
    return ["You have hooks of your own (%s). Temper changed nothing in them." % where,
            "To add the commit gate, add this line to your pre-commit hook:",
            "  " + _line(root)]


def remove(root):
    """Take back exactly what install set."""
    target = folder(root)
    lines = []
    try:
        with open(os.path.join(target, MARK), encoding="utf-8") as f:
            mark = json.load(f).get("core.hooksPath")
    except (OSError, ValueError):
        mark = None
    if mark and _ours(root):
        repo.git(root, "config", "--unset", "core.hooksPath")
    if _in_hook_of_person(root):
        lines.append("Your pre-commit hook calls the gate. Remove this line from it: " + _line(root))
    if not os.path.isdir(target):
        return ["Temper had nothing installed."] + lines
    shutil.rmtree(target)
    return ["The commit gate is removed."] + lines


def template(root=None):
    """The config template. With root: the line check.commands is followed by the commands that the build files
    of that project show (detect.py), so each repository gets the commands of its own language and tools."""
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    with open(os.path.join(here, "templates", "temper.config.yaml"), encoding="utf-8") as f:
        text = f.read()
    if root is None:
        return text
    from temper_lib import baseline, detect
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("check.commands:"):  # its commented examples go: the found lines replace them
            end = next(j for j in range(i + 1, len(lines) + 1) if j == len(lines) or not lines[j].startswith("#  "))
            lines[i:end] = detect.config_lines(root, baseline.find_command(root))
            break
    return "\n".join(lines) + "\n"
