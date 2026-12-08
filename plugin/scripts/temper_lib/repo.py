"""The git facts of the project, and the stops before a run (SPEC section 6.0)."""
import os
import re
import subprocess

from temper_lib.store import Stop, digest

OLD_TEMPER = ("build-state.json", "groups.json", "evidence/", ".lock", "pending-stage.json", "view.json")


def python_ok(version):
    return tuple(version[:2]) >= (3, 9)


def git(root, *args):
    try:
        return subprocess.run(["git"] + list(args), cwd=root, capture_output=True, text=True)
    except OSError:
        raise Stop("Temper needs git, and git is not installed.")


def find_root(cwd=None):
    out = git(cwd, "rev-parse", "--show-toplevel")
    if out.returncode != 0:
        raise Stop("Temper runs only in a git repository. This folder is not a git repository.")
    return os.path.realpath(out.stdout.strip())


def current_branch(root):
    out = git(root, "symbolic-ref", "-q", "--short", "HEAD")
    return out.stdout.strip() if out.returncode == 0 else None


def head_commit(root):
    out = git(root, "rev-parse", "-q", "--verify", "HEAD^{commit}")
    return out.stdout.strip() if out.returncode == 0 else None


def _has_branch(root, name):
    return git(root, "show-ref", "-q", "--verify", "refs/heads/" + name).returncode == 0


def default_branch(root):
    out = git(root, "symbolic-ref", "-q", "refs/remotes/origin/HEAD")
    if out.returncode == 0 and out.stdout.strip().startswith("refs/remotes/origin/"):
        return out.stdout.strip()[len("refs/remotes/origin/"):]
    if not _has_branch(root, "main") and _has_branch(root, "master"):
        return "master"
    return "main"


def old_temper_files(root):
    temper = os.path.join(root, ".temper")
    return [name for name in OLD_TEMPER if os.path.lexists(os.path.join(temper, name.rstrip("/")))]


def preflight(root):
    """The stops of SPEC 6.0, except an active run (the caller knows the run)."""
    home = os.path.realpath(os.path.expanduser("~"))
    if root == home:
        raise Stop("Temper does not run in the home folder. Open the folder of a project.")
    if current_branch(root) is None:
        raise Stop("HEAD is detached. Check out a branch, then start Temper again.")
    temper = os.path.join(root, ".temper")
    if os.path.islink(temper):
        raise Stop("The folder .temper is a symlink. Temper does not write through a symlink. Remove it.")
    old = old_temper_files(root)
    if old:
        raise Stop("The folder .temper holds files of Temper 9 (%s). Move the folder away, then start again: "
                   "mv .temper .temper-9x" % ", ".join(n.rstrip("/") for n in old))


URL = re.compile(r"https?://\S+|www\.\S+")


def _plain(text):
    """The request with no URL and no ticket key: the words of a slug (SPEC 6.0)."""
    return KEY.sub(" ", URL.sub(" ", text))


def make_slug(text):
    words = re.findall(r"[a-z0-9]+", _plain(text).lower())[:5]
    return "-".join(words)[:40].strip("-") or "run"


def only_url(text):
    """True when the request is only a URL (and a ticket key): the slug then comes from the title of intent.md."""
    return bool(URL.search(text)) and not re.findall(r"[A-Za-z0-9]", _plain(text))


def scope(state):
    """The scope of each commit of the run: the ticket key of the request (ABC-123, #12), else the slug (6.0)."""
    match = KEY.search(state.get("request") or "")
    return match.group(0) if match else state["slug"]


def unique_slug(root, text):
    base = make_slug(text)
    slug, n = base, 1
    while os.path.exists(os.path.join(root, ".temper", "specs", slug)):
        n += 1
        slug = "%s-%d" % (base, n)
    return slug


# The work tree (SPEC 6.4)

def dirty(root):
    """{path: digest or None} for each changed or new path that git does not ignore, outside .temper/."""
    out = git(root, "status", "--porcelain", "-z", "--untracked-files=all")
    parts, found, i = out.stdout.split("\0"), {}, 0
    while i < len(parts):
        entry, i = parts[i], i + 1
        if len(entry) < 4:
            continue
        if entry[0] in "RC":
            i += 1  # the old path of a rename follows
        path = entry[3:]
        if path != ".temper" and not path.startswith(".temper/"):
            found[path] = digest(os.path.join(root, path))
    return found


def tracked(root, path):
    return git(root, "ls-files", "--error-unmatch", "--", path).returncode == 0


def changed_since(root, before):
    """The paths that were there at the moment of before (repo.dirty) and changed since: a changed digest, a
    tracked file that changed, or a change that was undone."""
    now = dirty(root)
    out = [p for p, d in now.items() if (before[p] != d if p in before else tracked(root, p))]
    out += [p for p in before if p not in now]
    return sorted(out)


def ignored(root, path):
    """True when git ignores the path (for example a project that ignores .temper/)."""
    return git(root, "check-ignore", "-q", "--", path).returncode == 0


def commit(root, paths, message, force=False):
    """Commit only these paths, with the hooks of the person. Returns (the short commit or None, the output).
    force: git add -f, for the documents of the run in a project that ignores .temper/ (6.8)."""
    added = git(root, "add", "-A", *(["-f"] if force else []), "--", *paths)
    if added.returncode != 0:
        return None, (added.stderr or added.stdout).strip()
    env = dict(os.environ, TEMPER_COMMIT="1")
    try:
        out = subprocess.run(["git", "commit", "-q", "-m", message, "--"] + list(paths), cwd=root,
                             capture_output=True, text=True, env=env)
    except OSError:
        raise Stop("Temper needs git, and git is not installed.")
    if out.returncode != 0:
        return None, (out.stdout + out.stderr).strip()
    return git(root, "rev-parse", "--short", "HEAD").stdout.strip(), ""


# The branch of approval 2 (SPEC 6.3)

def changed_tracked(root):
    """The tracked files with changes that are not committed."""
    out = git(root, "status", "--porcelain", "--untracked-files=no")
    return [line[3:] for line in out.stdout.splitlines() if line.strip()]


def has_ref(root, ref):
    return git(root, "show-ref", "-q", "--verify", ref).returncode == 0


def has_origin(root):
    return git(root, "remote", "get-url", "origin").returncode == 0


def free_branch(root, base):
    """base, or base-2, base-3 ... when a branch of that name exists here or on origin."""
    name, n = base, 1
    while has_ref(root, "refs/heads/" + name) or has_ref(root, "refs/remotes/origin/" + name):
        n += 1
        name = "%s-%d" % (base, n)
    return name


KEY = re.compile(r"(?<![A-Za-z0-9])(?:([A-Z][A-Z0-9]*-[0-9]+)|#([0-9]+))(?![A-Za-z0-9])")


def ticket_key(text):
    """The first ticket key of the request (ABC-123), or the number of an issue (#123), or None (SPEC 6.3)."""
    match = KEY.search(text)
    return (match.group(1) or match.group(2)) if match else None


def branch_base(prefix, request, slug):
    """prefix + <key>-<slug>, with the key left out of the slug when the slug starts with it; else prefix + slug."""
    key = ticket_key(request)
    if key is None:
        return prefix + slug
    low = key.lower()
    rest = slug[len(low) + 1:] if slug.startswith(low + "-") else "" if slug == low else slug
    return prefix + key + ("-" + rest if rest else "")


def branch_problem(root, name):
    """Why a typed branch name cannot be used, or None (SPEC 6.3)."""
    if not name or git(root, "check-ref-format", "--branch", name).returncode != 0:
        return "%s is not a valid branch name" % name
    if has_ref(root, "refs/heads/" + name) or has_ref(root, "refs/remotes/origin/" + name):
        return "a branch %s exists already" % name
    return None


def can_start_from(root, default):
    return has_ref(root, "refs/remotes/origin/" + default) or has_ref(root, "refs/heads/" + default)


def new_branch(root, name, default):
    """`git fetch origin`, then the branch from origin/<default>; else from the local default branch.
    Returns the start point and a note for the person. The local default branch is not touched."""
    note = None
    if not has_origin(root):
        note = "there is no remote origin"
    else:
        fetch = git(root, "fetch", "-q", "origin")
        if fetch.returncode != 0:
            lines = (fetch.stderr or fetch.stdout).strip().splitlines()
            note = "git fetch origin failed: %s" % (lines[-1] if lines else "exit %d" % fetch.returncode)
    start = "origin/" + default
    if note or not has_ref(root, "refs/remotes/origin/" + default):
        note = note or "origin has no branch %s" % default
        start = default
    out = git(root, "checkout", "-q", "--no-track", "-b", name, start)
    if out.returncode != 0:
        raise Stop("Temper could not make the branch %s: %s" % (name, (out.stderr or out.stdout).strip()))
    return start, note


def push(root, branch, options=()):
    """`git push -u [-o <option>]... origin <branch>`, only after the click Finish and push (SPEC 6.8). Returns
    (ok, the output)."""
    try:
        out = subprocess.run(["git", "push", "-u"] + [a for o in options for a in ("-o", o)] + ["origin", branch],
                             cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    except OSError:
        raise Stop("Temper needs git, and git is not installed.")
    return out.returncode == 0, out.stdout.strip()
