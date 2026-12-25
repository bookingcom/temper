"""The file rule of Build.

At the start of a task the CLI records the work tree: each changed path with its digest, and a copy of each
one in .temper/saved/before/. After the task it compares, and it can put a path back as it was at the start.
A path that git ignores is never compared, because git status does not show it.
"""
import json
import os
import shutil

from temper_lib import repo, store


def _folder(root, name="before"):
    return os.path.join(store.temper_dir(root), "saved", name)


def snapshot(root, name="before"):
    """name: another copy (Write the test again keeps its own, so the copy of the task of now stays)."""
    folder = _folder(root, name)
    shutil.rmtree(folder, ignore_errors=True)
    before = repo.dirty(root)
    for path, digest in before.items():
        if digest is not None:
            target = os.path.join(folder, "files", path)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(os.path.join(root, path), target)
    store.write_file(os.path.join(folder, "paths.json"), json.dumps(before))
    return before


def _before(root, name="before"):
    try:
        with open(os.path.join(_folder(root, name), "paths.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def changed(root, name="before"):
    """The paths that changed since the snapshot: new, changed, deleted, or put back as in git."""
    before, now = _before(root, name), repo.dirty(root)
    out = [p for p, d in now.items() if p not in before or before[p] != d]
    return sorted(out + [p for p in before if p not in now])


def restore(root, path, name="before"):
    before, target = _before(root, name), os.path.join(root, path)
    if before.get(path) is not None:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(os.path.join(_folder(root, name), "files", path), target)
    elif path in before or not repo.tracked(root, path):
        if os.path.isfile(target) or os.path.islink(target):
            os.remove(target)
    else:
        repo.git(root, "checkout", "-q", "--", path)


def sort(found, group, allowed, paths):
    """(other, none): the paths of a different group with that group, and the paths of no group. A file
    that the person allowed is a file of the group that it was allowed for."""
    owner = dict((f, g["id"]) for g in found["groups"] for f in g["files"])
    mine = set(f for g in found["groups"] if g["id"] == group for f in g["files"])
    mine |= set(a["path"] for a in allowed if a["group"] == group)
    for a in allowed:
        owner.setdefault(a["path"], a["group"])
    other = [(p, owner[p]) for p in paths if p not in mine and p in owner]
    return other, [p for p in paths if p not in mine and p not in owner]
