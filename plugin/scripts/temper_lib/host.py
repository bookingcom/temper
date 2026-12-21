"""The description of a draft request, with the program of the host when the person has it.

git push options carry one line only, so they cannot carry the text of the request. When the origin is on GitHub
and `gh` is installed, Temper opens the draft pull request (or edits its body) with `gh`. For each other origin,
when `glab` is installed, Temper sets the description of the merge request (or opens it as a draft) with `glab`.
Each program uses the login of the person. With no program, or when it fails, the text stays in a file to copy.
"""
import json
import shutil
import subprocess
import time

TIMEOUT = 60
TRIES, PAUSE = 5, 2.0  # the host makes the request of the push options a moment after the push (a real run, 2026-12-16)


def kind(root):
    """`gh` when the origin is on GitHub, else `glab`; `folder` for an origin on this computer; None with no origin."""
    out = subprocess.run(["git", "remote", "get-url", "origin"], cwd=root, capture_output=True, text=True)
    url = out.stdout.strip()
    if out.returncode != 0 or not url:
        return None
    if url.startswith(("/", ".", "~", "file:")) or ("://" not in url and ":" not in url):
        return "folder"
    rest = url.split("://", 1)[1].split("/", 1)[0] if "://" in url else url.split(":", 1)[0]
    host = rest.split("@")[-1].split(":")[0]
    return "gh" if host and "github" in host.lower() else "glab"


def program(root):
    """The program of the host when it is installed (gh or glab), else None."""
    tool = kind(root)
    return tool if tool in ("gh", "glab") and shutil.which(tool) else None


def _run(root, args):
    try:
        out = subprocess.run(args, cwd=root, capture_output=True, text=True, timeout=TIMEOUT,
                             stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as error:
        return 1, str(error)
    return out.returncode, (out.stdout + out.stderr).strip()


def _last(text):
    lines = [line for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else "no output"


def request(root, branch):
    """The request of branch as the host has it, from the JSON of its program: {"url", "draft"}; None when there is
    no request or no program to ask. Temper never reads a link from the text of a push."""
    tool = kind(root)
    if tool not in ("gh", "glab") or shutil.which(tool) is None:
        return None
    if tool == "gh":
        code, out = _run(root, ["gh", "pr", "view", branch, "--json", "url,isDraft"])
        keys = ("url", "isDraft")
    else:
        code, out = _run(root, ["glab", "mr", "view", branch, "--output", "json"])
        keys = ("web_url", "draft")
    if code != 0 or "{" not in out:
        return None
    try:
        data = json.loads(out[out.index("{"):])
    except ValueError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get(keys[0]), str):
        return None
    return {"url": data[keys[0]], "draft": bool(data.get(keys[1]))}


def request_after_push(root, branch, tries=TRIES, pause=PAUSE):
    """The request of branch after a push with the draft options: the host can make it a moment after the push
    ends, so Temper asks again a few times. None when no request comes, at once with no program to ask."""
    if program(root) is None:
        return None
    for n in range(tries):
        found = request(root, branch)
        if found is not None or n == tries - 1:
            return found
        time.sleep(pause)
    return None


def read_back(root, tool, branch):
    """The description of the request of branch as the host has it now, or None when it cannot be read."""
    if tool == "gh":
        code, out = _run(root, ["gh", "pr", "view", branch, "--json", "body", "-q", ".body"])
        return out if code == 0 else None
    code, out = _run(root, ["glab", "mr", "view", branch, "--output", "json"])
    if code != 0:
        return None
    try:
        data = json.loads(out[out.index("{"):])
    except ValueError:
        return None
    return data.get("description") if isinstance(data, dict) else None


def _same(a, b):
    norm = lambda t: "\n".join(line.rstrip() for line in (t or "").replace("\r\n", "\n").strip().splitlines())  # noqa
    return norm(a) == norm(b)


VERIFIED = "description verified"


def verify(root, tool, branch, text, done):
    """The line for a description that the program set: Temper reads it back and compares it with the file, so
    `verified` is a fact that git and the host give, not the word of a model."""
    back = read_back(root, tool, branch)
    if back is None:
        return "%s, but Temper could not read it back with %s" % (done, tool), False
    if not _same(back, text):
        return "%s, but the description that %s reads back is not the text of the file" % (done, tool), False
    return "%s: %s reads back the text of the file" % (VERIFIED, tool), True


def describe(root, branch, base, title, text, opened):
    """Set the description of the request of branch to text, or open the request as a draft with it, then read it
    back. base: the target branch, or None for the default one; opened: the push opened the request already.
    Returns (a line for the person, the request as the host has it ({"url", "draft", "verified"}) or None)."""
    line, done = _set(root, branch, base, title, text, opened)
    if not done:
        return line, None
    line, verified = verify(root, kind(root), branch, text, line)
    made = request(root, branch)
    return line, dict(made, verified=verified) if made else None


def _set(root, branch, base, title, text, opened):
    """Set the description with the program of the host: (the line, True when the program did it)."""
    tool = kind(root)
    if tool is None:
        return "no description set: there is no origin", False
    if tool == "folder":
        return "no description set: the origin is a folder on this computer. Copy the text of the file", False
    if shutil.which(tool) is None:
        return "no description set: %s is not installed. Copy the text of the file" % tool, False
    if tool == "gh":
        if request(root, branch):
            code, done = _run(root, ["gh", "pr", "edit", branch, "--body", text])
            return ("description set with gh" if code == 0 else "gh pr edit failed: %s" % _last(done)), code == 0
        args = ["gh", "pr", "create", "--draft", "--head", branch, "--title", title, "--body", text]
        code, out = _run(root, args + (["--base", base] if base else []))
        if code != 0 and request(root, branch):  # the request came in the meantime: give it the text
            code, out = _run(root, ["gh", "pr", "edit", branch, "--body", text])
            return ("description set with gh" if code == 0 else "gh pr edit failed: %s" % _last(out)), code == 0
        return ("draft pull request opened with gh, with its description" if code == 0
                else "gh pr create failed: %s" % _last(out)), code == 0
    if opened:
        code, out = _run(root, ["glab", "mr", "update", branch, "--description", text])
        return ("description set with glab" if code == 0 else "glab mr update failed: %s" % _last(out)), code == 0
    args = ["glab", "mr", "create", "--draft", "--yes", "--source-branch", branch, "--title", title,
            "--description", text]
    code, out = _run(root, args + (["--target-branch", base] if base else []))
    if code != 0 and request(root, branch):  # the request of the push options came in the meantime: update it
        code, out = _run(root, ["glab", "mr", "update", branch, "--description", text])
        return ("description set with glab" if code == 0 else "glab mr update failed: %s" % _last(out)), code == 0
    return ("draft merge request opened with glab, with its description" if code == 0
            else "glab mr create failed: %s" % _last(out)), code == 0


def label(root, branch, labels, made):
    """Add the labels of request.labels to the request of branch, after its description. made: the program opened
    or found the request. Returns the line of the report. A label that the host does not have gives a warning,
    never a stop: the request stays as it is."""
    if not labels:
        return None
    names = ", ".join(labels)
    tool = program(root)
    if tool is None:
        return "labels not set (%s): there is no gh or glab. Add them on the page of the request" % names
    if not made:
        return "labels not set (%s): %s did not open or find the request" % (names, tool)
    if tool == "gh":
        args = ["gh", "pr", "edit", branch] + [a for n in labels for a in ("--add-label", n)]
    else:
        args = ["glab", "mr", "update", branch, "--label", ",".join(labels)]
    code, out = _run(root, args)
    if code == 0:
        return "labels set with %s: %s" % (tool, names)
    return ("warning: labels not set (%s): %s failed: %s. A label that the host does not have stops nothing: add it "
            "on the host, or change request.labels" % (names, tool, _last(out)))


RESOLVE = "mutation($id: ID!) { resolveReviewThread(input: {threadId: $id}) { thread { isResolved } } }"


def resolve_thread(root, tool, number, thread):
    """Close one thread of a bot after a repair that the checks proved and the person pushed (SPEC 20.5). Never a
    thread of a person. Returns (ok, the last line of the output)."""
    if tool == "gh":
        args = ["gh", "api", "graphql", "-f", "query=" + RESOLVE, "-f", "id=%s" % thread]
    else:
        args = ["glab", "api", "--method", "PUT",
                "projects/:id/merge_requests/%s/discussions/%s?resolved=true" % (number, thread)]
    code, output = _run(root, args)
    return code == 0, _last(output)


REPLY = ("mutation($id: ID!, $body: String!) { addPullRequestReviewThreadReply(input: {pullRequestReviewThreadId: "
         "$id, body: $body}) { comment { id } } }")


def reply_thread(root, tool, number, thread, text):
    """Post a reply on one thread, only after the answer of the person to pipeline-proposal. Temper does not close
    the thread. Returns (ok, the last line of the output)."""
    if tool == "gh":
        args = ["gh", "api", "graphql", "-f", "query=" + REPLY, "-f", "id=%s" % thread, "-f", "body=%s" % text]
    else:
        args = ["glab", "api", "--method", "POST", "projects/:id/merge_requests/%s/discussions/%s/notes" %
                (number, thread), "-f", "body=%s" % text]
    code, output = _run(root, args)
    return code == 0, _last(output)


def mark_ready(root, tool, number):
    """Mark the draft request ready for review, only after the answer of the person to pipeline-ready (SPEC 20.6).
    Temper never merges. Returns (ok, the last line of the output)."""
    args = ["gh", "pr", "ready", str(number)] if tool == "gh" else ["glab", "mr", "update", str(number), "--ready"]
    code, output = _run(root, args)
    return code == 0, _last(output)
