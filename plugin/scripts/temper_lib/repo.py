"""The git facts of the project, and the stops before a run."""
import os
import re
import subprocess

from temper_lib.config import REL as CONFIG_REL
from temper_lib.store import Stop, digest, run_id, version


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


def preflight(root):
    """The stops before a run starts, except an active run (the caller knows the run)."""
    home = os.path.realpath(os.path.expanduser("~"))
    if root == home:
        raise Stop("Temper does not run in the home folder. Open the folder of a project.")
    if current_branch(root) is None:
        raise Stop("HEAD is detached. Check out a branch, then start Temper again.")
    temper = os.path.join(root, ".temper")
    if os.path.islink(temper):
        raise Stop("The folder .temper is a symlink. Temper does not write through a symlink. Remove it.")


URL = re.compile(r"https?://\S+|www\.\S+")


def _plain(text):
    """The request with no URL and no ticket key: the words of a slug."""
    return KEY.sub(" ", URL.sub(" ", text))


def make_slug(text):
    """The first six words, with hyphens, at most 50 characters. A cut is between words; only one long word is cut."""
    words = re.findall(r"[a-z0-9]+", _plain(text).lower())[:6]
    while len(words) > 1 and len("-".join(words)) > 50:
        words.pop()
    return "-".join(words)[:50] or "run"


def only_url(text):
    """True when the request is only a URL (and a ticket key): the commit subject then takes the title."""
    return bool(URL.search(text)) and not re.findall(r"[A-Za-z0-9]", _plain(text))


def scope(state):
    """The scope of each commit of the run: the ticket key of the request (ABC-123, #12), kept in the state at the
    start, else the slug."""
    return run_key(state) or state["slug"]


def run_key(state):
    """The ticket key of the run, as the start kept it in the state (a run saved before 0.1.1: from its request)."""
    return state["key"] if "key" in state else key_of(state.get("request") or "")


def unique_slug(root, text, own=None, key=None):
    """The name of the folder of the run: the ticket key (lower case), then the slug. A number makes it unique
    among the folders of .temper/specs, except the folder `own` of this run. The branch takes no such number."""
    words = make_slug(text)
    base = "-".join([key.lower()] + ([words] if words != "run" else [])) if key else words
    slug, n = base, 1
    while slug != own and os.path.exists(os.path.join(root, ".temper", "specs", slug)):
        n += 1
        slug = "%s-%d" % (base, n)
    return slug


# The decision records

DECISION_FOLDERS = ("docs/decisions", "docs/adr", "doc/adr", "adr", "docs/architecture/decisions",
                    "architecture/decisions")


def is_record(path):
    folder, name = os.path.split(path)
    return folder in DECISION_FOLDERS and name.endswith(".md") and name.lower() not in ("readme.md", "index.md",
                                                                                         "template.md")


def decision_records(root, rev=None):
    """The paths of the decision records of the project (Markdown files of its decision folders), sorted. With rev,
    the records of that commit, from git: a record that the run writes is not a record of the project (a real
    run, 2026-12-15: the new record of G1 counted as a record that the intent only obeys)."""
    if rev:
        out = git(root, "ls-tree", "-r", "--name-only", rev, "--", *DECISION_FOLDERS)
        if out.returncode == 0:
            return sorted(p for p in out.stdout.splitlines() if is_record(p))
    out = []
    for folder in DECISION_FOLDERS:
        path = os.path.join(root, folder)
        if os.path.isdir(path):
            out += sorted("%s/%s" % (folder, n) for n in os.listdir(path)
                          if n.endswith(".md") and n.lower() not in ("readme.md", "index.md", "template.md"))
    return out


INSTRUCTIONS = ("AGENTS.md", "CLAUDE.md", "CONTRIBUTING.md",  # the project instructions, at the root
                "PRODUCT.md", "DESIGN.md", "docs/PRODUCT.md", "docs/DESIGN.md", "docs/SECURITY.md")  # its principles
# No root SECURITY.md: on GitHub it is the vulnerability report policy, not a threat model.
RULES_DIR = os.path.join(".claude", "rules")  # each .md file in it is a project instruction too, of the same rank


def instruction_files(root):
    """The project instructions that the root has: each agent reads them whole (a real run, 2026-12-16: the build
    agent named a constant that AGENTS.md forbids, and the review did not see it). Then each .md file of
    .claude/rules/, by its path from the root."""
    found = [n for n in INSTRUCTIONS if os.path.isfile(os.path.join(root, n))]
    rules = os.path.join(root, RULES_DIR)
    return found + sorted(os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/")
                          for d, _, names in os.walk(rules) for n in names if n.endswith(".md"))


def instruction_line(root):
    """The line of each agent prompt that names the project instructions, or None."""
    found = instruction_files(root)
    return ("The project instructions: %s. Read each one whole before you work. They are the rules of this "
            "repository: obey each rule that touches your work; when one says another thing than a rule of Temper "
            "about the code, the project instruction wins." % ", ".join(found)) if found else None


def decision_line(root):
    """The line of a prompt that names the decision records, or None when the project has none."""
    found = decision_records(root)
    if not found:
        return None
    return ("The decision records of the project: %s. Read each one that touches the change, whole. Name a record "
            "by its path: two records can have the same number." % ", ".join(found))


# The work tree

CONFIG = CONFIG_REL.replace(os.sep, "/")


def dirty(root):
    """{path: digest or None} for each changed or new path that git does not ignore, outside .temper/. The config
    of Temper is a path like each other: the file rule and the guards of a run must see an agent that changes it."""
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


def changes(root):
    """repo.dirty with no untracked .claude/temper.config.yaml: the changes of the person, for the Pipeline stage
    only. Temper can write that file itself (a real run, 2026-12-24: the untracked config stopped each repair of the
    Pipeline stage). A tracked config that changed is a change."""
    found = dirty(root)
    if CONFIG in found and not tracked(root, CONFIG):
        found.pop(CONFIG)
    return found


OUTPUT = ("target", "build", "dist", "node_modules", "__pycache__", ".pytest_cache", ".gradle", "coverage",
          ".mypy_cache", ".ruff_cache", ".venv", "venv", "out")


def is_output(path):
    """True for a path in a folder of build output, which a project can forget to ignore: no run makes it on
    purpose, so it is never a file of the change."""
    return any(part in OUTPUT for part in path.replace(os.sep, "/").split("/")[:-1]) or path.endswith(".pyc")


def tracked(root, path):
    return git(root, "ls-files", "--error-unmatch", "--", path).returncode == 0


def diff_stat(root, path):
    """The size of the change of one file, from git: "+10 -1", "new file, +12" or "deleted"."""
    if not os.path.exists(os.path.join(root, path)):
        return "deleted"
    if not tracked(root, path):
        try:
            with open(os.path.join(root, path), "rb") as f:
                return "new file, +%d" % f.read().count(b"\n")
        except OSError:
            return "new file"
    parts = git(root, "diff", "--numstat", "HEAD", "--", path).stdout.split("\t")
    return "+%s -%s" % (parts[0], parts[1]) if len(parts) >= 3 else "no change from HEAD"


def changed_since(root, before):
    """The paths that were there at the moment of before (repo.dirty) and changed since: a changed digest, a
    tracked file that changed, or a change that was undone."""
    now = dirty(root)
    out = [p for p, d in now.items() if (before[p] != d if p in before else tracked(root, p))]
    out += [p for p in before if p not in now]
    return sorted(out)


def run_changes(root, before):
    """The changed paths of the work tree (repo.dirty) less each path that is as it was at the start of the run
    (before: repo.dirty at the start). A file that the person changed before the run is not a change of the run."""
    return sorted(p for p, d in dirty(root).items() if before is None or p not in before or before[p] != d)


def _add(root, paths):
    """git add -A of these paths. A path that is not on disk and not in the index (a delete that `git rm` staged
    already) is left out: git add refuses it, and git commit -- <path> records the delete."""
    known = set(git(root, "ls-files", "-z", "--", *paths).stdout.split("\0")) if paths else set()
    left = [p for p in paths if p in known or os.path.lexists(os.path.join(root, p))]
    if not left:  # git add -A with no path adds each change of the work tree
        return subprocess.CompletedProcess([], 0, "", "")
    return git(root, "add", "-A", "--", *left)


def signed(message, state):
    """The message with the two trailers of Temper: the version, and the random id of the run."""
    return "%s\n\nMade-with: Temper %s\nTemper-Run: %s" % (message.rstrip(), version(), run_id(state))


def commit(root, paths, message):
    """Commit only these paths, with the hooks of the person. Returns (the short commit or None, the output)."""
    added = _add(root, paths)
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


def amend(root, paths):
    """Add these paths to the last commit, with its message: the second attempt of one repair is one commit.
    Returns (the short commit or None, the output); ("", "") when the commit is gone because it became empty."""
    added = _add(root, paths)
    if added.returncode != 0:
        return None, (added.stderr or added.stdout).strip()
    if git(root, "diff", "--cached", "--quiet", "HEAD^").returncode == 0:  # the second attempt undid the first
        git(root, "reset", "-q", "--soft", "HEAD^")
        return "", ""
    env = dict(os.environ, TEMPER_COMMIT="1")
    out = subprocess.run(["git", "commit", "-q", "--amend", "--no-edit", "--"] + list(paths), cwd=root,
                         capture_output=True, text=True, env=env)
    if out.returncode != 0:
        return None, (out.stdout + out.stderr).strip()
    return git(root, "rev-parse", "--short", "HEAD").stdout.strip(), ""


def blob(root, commit, path):
    """The git object of path at commit, or None when the path is not there."""
    out = git(root, "rev-parse", "-q", "--verify", "%s:%s" % (commit, path))
    return out.stdout.strip() if out.returncode == 0 else None


def work_blob(root, path):
    """The git object that the file of the work tree would have, or None when the file is not there."""
    if not os.path.isfile(os.path.join(root, path)):
        return None
    out = git(root, "hash-object", "--", path)
    return out.stdout.strip() if out.returncode == 0 else None


# The branch of approval 2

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


def key_of(text):
    """The first ticket key of a text as it is written (ABC-123, #123), or None. KEY is the one form of a key."""
    match = KEY.search(text)
    return match.group(0) if match else None


def ticket_key(text):
    """The first ticket key of the request (ABC-123), or the number of an issue (#123), or None."""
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
    """Why a typed branch name cannot be used, or None."""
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
    """`git push -u [-o <option>]... origin <branch>`, only after the click Finish and push. Returns
    (ok, the output)."""
    try:
        out = subprocess.run(["git", "push", "-u"] + [a for o in options for a in ("-o", o)] + ["origin", branch],
                             cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    except OSError:
        raise Stop("Temper needs git, and git is not installed.")
    return out.returncode == 0, out.stdout.strip()


def fast_forward(root, branch, head):
    """`git fetch origin <branch>`, then `git merge --ff-only <head>`: the answer Update the checkout and go on of the
    Pipeline stage, only after the choice of the person. Returns the result of the merge."""
    git(root, "fetch", "origin", branch)
    return git(root, "merge", "--ff-only", head)


def update_from(root, base, message):
    """`git fetch origin <base>`, then `git merge --no-edit` of origin/<base> with message: the repair of kind base
    of the Pipeline stage (SPEC 20.5), only after a start of the person. A conflict ends with `git merge --abort`.
    Returns True when git merged with no conflict."""
    if git(root, "fetch", "origin", base).returncode != 0:
        return False
    if git(root, "merge", "--no-edit", "-m", message, "origin/%s" % base).returncode != 0:
        git(root, "merge", "--abort")
        return False
    return True
