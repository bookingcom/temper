"""The stacked parts of a push: each part holds its group, and each repair of a file of that group.

A repair comes after the commit of the last group, so a part at the commit that ended its group does not hold it.
When a commit after the end of a group changes a file of that group (or of an earlier one), Temper makes the parts
again in a worktree: part k gets, from each commit of the run in order, the files that groups 1 to k own, at their
content in that commit. The last part has the tree of the branch. Then each part except the last is built alone
in a clean worktree, with the test command of the run: a part that needs a file that is in no commit fails there.
"""
import os
import shutil
import subprocess
import tempfile

from temper_lib import acceptance, ledger, plan, repo, store


def owners(root, state, found):
    """{path: the number of its part, from 1}: the files of each group, the files that the person allowed for it,
    and each acceptance test with its support files, in the group that completes its criteria."""
    number = dict((p["group"], p["n"]) for p in found)
    text = _read(os.path.join(store.spec_dir(root, state["slug"]), "plan.md")) or ""
    planned = plan.parse(text)
    out = {}
    for g in planned["groups"]:
        for path in g["files"]:
            out.setdefault(path, number.get(g["id"], len(found)))
    for a in state.get("allowed") or []:
        out.setdefault(a["path"], number.get(a["group"], len(found)))
    for e in state.get("acceptance") or []:
        n = number.get(acceptance.due_group(e, planned), len(found))
        for path in [e["path"]] + list(e.get("support") or []):
            out.setdefault(path, n)
    return out


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def _commits(root, base):
    out = repo.git(root, "rev-list", "--reverse", "--parents", "%s..HEAD" % base)
    rows = [line.split() for line in out.stdout.splitlines() if line.strip()]
    return rows if out.returncode == 0 else None


def _paths(root, commit):
    out = repo.git(root, "diff", "--name-only", "--no-renames", "%s^" % commit, commit)
    return [p for p in out.stdout.splitlines() if p.strip()]


def needed(root, state, found):
    """True when a commit after the end of a group changes a file of that group or of an earlier one: the parts
    at the commits of the groups would leave that change out of its part."""
    own = owners(root, state, found)
    rows = _commits(root, state["base"]) or []
    order = [r[0] for r in rows]
    for p in found[:-1]:
        full = repo.git(root, "rev-parse", p["commit"]).stdout.strip()
        if full not in order:
            return True
        for sha in order[order.index(full) + 1:]:
            if any(own.get(path, len(found)) <= p["n"] for path in _paths(root, sha)):
                return True
    return False


def _env():
    return dict(os.environ, TEMPER_COMMIT="1")


def _worktree(root, commit):
    folder = tempfile.mkdtemp(prefix="temper-part-")
    out = repo.git(root, "worktree", "add", "-q", "--detach", folder, commit)
    if out.returncode != 0:
        shutil.rmtree(folder, ignore_errors=True)
        return None, (out.stderr or out.stdout).strip()
    return folder, ""


def _drop(root, folder):
    repo.git(root, "worktree", "remove", "--force", folder)
    shutil.rmtree(folder, ignore_errors=True)


def rebuild(root, state, found):
    """Make the parts again (see the module text). Returns (the parts with their new commits, None) or (None, the
    reason). The branch of the run moves to the new last part, which has the same tree, so the work tree does not
    change."""
    rows = _commits(root, state["base"])
    if rows is None:
        return None, "git rev-list %s..HEAD failed" % state["base"]
    if any(len(r) > 2 for r in rows):
        return None, "the branch has a merge commit, and Temper does not split a merge into parts"
    own, tip, out = owners(root, state, found), state["base"], []
    for p in found:
        folder, error = _worktree(root, tip)
        if folder is None:
            return None, "git worktree add failed: %s" % error
        try:
            for sha, _ in rows:
                mine = [path for path in _paths(root, sha) if own.get(path, len(found)) == p["n"]]
                for path in mine:
                    if repo.blob(root, sha, path):
                        subprocess.run(["git", "checkout", "-q", sha, "--", path], cwd=folder, capture_output=True)
                    else:
                        subprocess.run(["git", "rm", "-q", "--ignore-unmatch", "--", path], cwd=folder,
                                       capture_output=True)
                if mine and subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=folder).returncode != 0:
                    made = subprocess.run(["git", "commit", "-q", "--no-verify", "-C", sha], cwd=folder,
                                          capture_output=True, text=True, env=_env())
                    if made.returncode != 0:
                        return None, "the commit of part %d failed: %s" % (p["n"], (made.stderr or made.stdout).strip())
            tip = subprocess.run(["git", "rev-parse", "HEAD"], cwd=folder, capture_output=True,
                                 text=True).stdout.strip()
        finally:
            _drop(root, folder)
        out.append(dict(p, commit=tip))
    same = repo.git(root, "rev-parse", "%s^{tree}" % tip).stdout.strip() == \
        repo.git(root, "rev-parse", "HEAD^{tree}").stdout.strip()
    if not same:
        return None, "the parts made again do not give the tree of the branch"
    repo.git(root, "reset", "-q", "--soft", tip)
    return out, None


def build(root, state, part):
    """Build one part alone in a clean worktree, with the test command of the run. Returns (ok, the lines)."""
    from temper_lib import baseline, check  # check reads the rows of review
    command = state.get("test_command")
    if not command:
        return True, ["part %d: no test command, so it was not built alone" % part["n"]]
    folder, error = _worktree(root, part["commit"])
    if folder is None:
        return False, ["part %d: git worktree add failed: %s" % (part["n"], error)]
    try:
        run, output = ledger.run(root, "part-build", "part %d" % part["n"], command, cwd=folder)
    finally:
        _drop(root, folder)
    record = baseline.load(root)
    if baseline.counts_as_none(record):  # no baseline to compare with: the exit code decides
        result, detail = ("pass", "exit 0") if run["exit"] == 0 else \
            ("fail", "the command test failed (%s, exit %s)" % (command, run["exit"]))
    else:
        result, detail = check.judge("test", command, run["exit"], output, record)
    if result == "fail":
        tail = [line for line in output.rstrip().splitlines()[-12:]]
        return False, ["part %d of %d (%s) does not build alone: %s" % (part["n"], part.get("of", 0), part["branch"],
                                                                       detail)] + ["  " + line for line in tail]
    return True, ["part %d (%s) builds alone: %s, %s" % (part["n"], part["branch"], command, detail)]
