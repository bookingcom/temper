"""The facts of a request, read from the JSON of gh or glab: the Pipeline stage judges "ready" from them.

Each fact is a field of the JSON of the host, never a word of a text. A fact that the host does not give is None:
the item that needs it is "not measured". Nothing here writes to the host.
"""
import datetime
import json
import subprocess

from temper_lib import host

OPEN, CLOSED, MERGED = "open", "closed", "merged"
PASS, FAIL, PENDING, SKIP, CANCEL, MANUAL = "pass", "fail", "pending", "skip", "cancel", "manual"

THREADS = """query($owner: String!, $name: String!, $number: Int!, $after: String) {
  repository(owner: $owner, name: $name) { pullRequest(number: $number) {
    reviewThreads(first: 100, after: $after) { pageInfo { hasNextPage endCursor } nodes { id isResolved path line
      comments(first: 1) { nodes { body author { __typename login } } } } }
    comments(last: 100) { nodes { id createdAt body author { __typename login } } } } } }"""

THREAD_PAGES = 20  # the most pages of 100 review threads: with more, the threads are not measured
BODY = 4000  # the most characters of the first note of a thread that Temper keeps: the fix agent reads it
GH_STATES = {"OPEN": OPEN, "CLOSED": CLOSED, "MERGED": MERGED}
GH_BUCKETS = {"pass": PASS, "fail": FAIL, "pending": PENDING, "skipping": PASS, "cancel": CANCEL}  # the host counts
# a skipped check as a pass for the merge (a job with an if: that is false)
GLAB_STATES = {"opened": OPEN, "closed": CLOSED, "merged": MERGED, "locked": CLOSED}
GLAB_JOBS = {"success": PASS, "failed": FAIL, "canceled": CANCEL, "skipped": SKIP, "manual": MANUAL}  # else: pending


def epoch(text):
    """The seconds of a time of the host (`2026-12-19T10:00:00Z`, with or with no fraction), or None."""
    if not isinstance(text, str):
        return None
    text = text.strip().replace("Z", "+00:00")
    if "." in text:  # Python 3.9 reads a fraction of 3 or 6 digits only: the seconds are enough
        head, tail = text.split(".", 1)
        zone = next((tail[i:] for i, c in enumerate(tail) if c in "+-"), "")
        text = head + zone
    try:
        when = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=datetime.timezone.utc)
    return int(when.timestamp())


def _values(text):
    """Each JSON value of a text, one after the other: a program that reads pages prints one list for each page."""
    decoder, at, out = json.JSONDecoder(), 0, []
    while at < len(text):
        while at < len(text) and text[at] not in "[{":
            at += 1
        if at >= len(text):
            break
        try:
            value, at = decoder.raw_decode(text, at)
        except ValueError:
            return None
        out.append(value)
    return out


def _json(root, args):
    """The first JSON value that the program prints, or None. The exit code does not count: `gh pr checks` ends
    with a code that is not 0 while a check waits or fails, and still prints its list."""
    values = _values(host._run(root, args)[1])
    return values[0] if values else None


def _pages(root, args):
    """The rows of each page of a list of the host, or None when a page is not a list."""
    values = _values(host._run(root, args)[1])
    if not values or not all(isinstance(v, list) for v in values):
        return None
    return [row for page in values for row in page if isinstance(row, dict)]


def head_time(root, commit):
    """The commit time of the head, from git: None when this computer does not have the commit."""
    if not commit:
        return None
    out = subprocess.run(["git", "show", "-s", "--format=%ct", commit], cwd=root, capture_output=True, text=True)
    return int(out.stdout.strip()) if out.returncode == 0 and out.stdout.strip().isdigit() else None


def facts(root, branch):
    """The facts of the request of branch, in one form for each host, or None with no program or no request:

    tool, id, url, state (open, closed, merged), draft, head (commit), base (branch), pipeline (the id of the
    pipeline of the head on glab; None on gh, which has checks and no one pipeline), conflict and update (True,
    False, or None when the host does not say), checks ([{name, state}], or None; a skipped job is a pass, and on
    glab a skipped job after a failed job has after: the failed jobs that block), threads ([{id, resolved,
    author, bot, path, body}], or None), comments ([{id, author, bot, at, body}], or None).
    """
    tool = host.program(root)
    if tool == "gh":
        return _hub(root, branch)
    if tool == "glab":
        return _lab(root, branch)
    return None


def _hub(root, branch):
    data = _json(root, ["gh", "pr", "view", branch, "--json",
                        "number,url,state,isDraft,mergeable,mergeStateStatus,headRefOid,baseRefName"])
    if not isinstance(data, dict) or not isinstance(data.get("number"), int):
        return None
    found = {"tool": "gh", "id": data["number"], "url": data.get("url"), "state": GH_STATES.get(data.get("state")),
             "draft": bool(data.get("isDraft")), "head": data.get("headRefOid"), "base": data.get("baseRefName"),
             "pipeline": None,
             "conflict": {"CONFLICTING": True, "MERGEABLE": False}.get(data.get("mergeable")),
             "update": None if data.get("mergeStateStatus") in (None, "UNKNOWN")
             else data.get("mergeStateStatus") == "BEHIND"}
    found["checks"] = _hub_checks(root, branch, data.get("headRefOid"))
    found["threads"], found["comments"] = _hub_threads(root, data["number"])
    return found


def _hub_checks(root, branch, head):
    """The required checks of the branch rule; with no rule, each check of the head. None when Temper cannot read
    them: never an empty list for a read that failed (a timeout or an expired login prints no list)."""
    fields = "name,state,bucket"
    rows = _json(root, ["gh", "pr", "checks", branch, "--required", "--json", fields])
    if not isinstance(rows, list) or not rows:
        rows = _json(root, ["gh", "pr", "checks", branch, "--json", fields])
    if rows is None:  # no list: the head has no check, or the read failed. The counts of the host say which
        return [] if head and _no_check(root, head) else None
    if not isinstance(rows, list):
        return None
    return [{"name": r.get("name"), "state": GH_BUCKETS.get(r.get("bucket"), PENDING)}
            for r in rows if isinstance(r, dict)]


def _no_check(root, head):
    """True when the host counts no check run and no status on the head commit: two JSON numbers, never a text."""
    counts = [_json(root, ["gh", "api", "repos/{owner}/{repo}/commits/%s/%s" % (head, name)])
              for name in ("check-runs", "status")]
    return all(isinstance(c, dict) and c.get("total_count") == 0 for c in counts)


def _hub_threads(root, number):
    repo = _json(root, ["gh", "repo", "view", "--json", "owner,name"])
    try:
        owner, name = repo["owner"]["login"], repo["name"]
    except (TypeError, KeyError):
        return None, None
    threads, comments, after = [], None, None
    for _ in range(THREAD_PAGES):
        data = _json(root, ["gh", "api", "graphql", "-f", "query=" + THREADS, "-f", "owner=" + owner,
                            "-f", "name=" + name, "-F", "number=%d" % number] +
                     (["-f", "after=" + after] if after else []))
        try:
            request = data["data"]["repository"]["pullRequest"]
            threads += request["reviewThreads"]["nodes"]
            page = request["reviewThreads"].get("pageInfo") or {}
            comments = request["comments"]["nodes"] if comments is None else comments
        except (TypeError, KeyError, AttributeError):
            return None, None
        after = page.get("endCursor")
        if not page.get("hasNextPage") or not after:
            break
    else:
        return None, None  # more pages than the bound: an open thread can be on a page that Temper did not read

    def author(node):
        who = node.get("author") or {}
        return who.get("login"), who.get("__typename") == "Bot"

    out = []
    for t in threads:
        first = ((t.get("comments") or {}).get("nodes") or [{}])[0]
        login, bot = author(first)
        out.append({"id": t.get("id"), "resolved": bool(t.get("isResolved")), "author": login, "bot": bot,
                    "path": t.get("path"), "line": t.get("line"), "body": (first.get("body") or "")[:BODY]})
    notes = []
    for c in comments:
        login, bot = author(c)
        notes.append({"id": c.get("id"), "author": login, "bot": bot, "at": epoch(c.get("createdAt")),
                      "body": (c.get("body") or "")[:BODY]})
    return out, notes


def _lab(root, branch):
    data = _json(root, ["glab", "mr", "view", branch, "--output", "json"])
    if not isinstance(data, dict) or not isinstance(data.get("iid"), int):
        return None
    status = data.get("detailed_merge_status")
    conflict = data.get("has_conflicts")
    found = {"tool": "glab", "id": data["iid"], "url": data.get("web_url"),
             "state": GLAB_STATES.get(data.get("state")), "draft": bool(data.get("draft")),
             "head": data.get("sha"), "base": data.get("target_branch"),
             "conflict": conflict if isinstance(conflict, bool) else None,
             "update": None if status in (None, "checking", "unchecked", "preparing") else status == "need_rebase"}
    pipe = data.get("head_pipeline")
    found["pipeline"] = pipe.get("id") if isinstance(pipe, dict) and isinstance(pipe.get("id"), int) else None
    found["checks"] = _lab_checks(root, pipe, data.get("sha"))
    found["threads"], found["comments"] = _lab_threads(root, data["iid"])
    return found


def _lab_checks(root, pipeline, head):
    """The jobs and the trigger jobs of the pipeline of the head. A job that is allowed to fail does not count. A pipeline that the
    host skipped is one failed check. A pipeline of an older commit means that the check of the head is missing."""
    if not isinstance(pipeline, dict) or not isinstance(pipeline.get("id"), int):
        return []
    if pipeline.get("sha") not in (None, head):
        return [{"name": "pipeline", "state": PENDING}]
    if pipeline.get("status") == "skipped":
        return [{"name": "pipeline", "state": SKIP}]
    rows = _pages(root, ["glab", "api", "projects/:id/pipelines/%d/jobs?per_page=100" % pipeline["id"],
                         "--paginate"])
    # the trigger jobs of child pipelines (bridges): the jobs call does not list them. The status of a bridge follows
    # its child pipeline when the project asks for it (strategy: depend), as the host counts it for the merge
    bridges = _pages(root, ["glab", "api", "projects/:id/pipelines/%d/bridges?per_page=100" % pipeline["id"],
                            "--paginate"])
    if rows is None or bridges is None:
        return None
    rows = rows + bridges
    # a job is skipped after an earlier job failed, or when it runs only on a failure (when: on_failure) and each job
    # passed. A job that the rules of the project leave out is not in the pipeline. A failed job that is allowed to
    # fail skips nothing (a real run, 2026-12-24). The REST calls give no order of the stages, so each failed job that
    # blocks is the cause. With no failed job that blocks, a skipped job is a pass, as the host counts it.
    causes = [r.get("name") for r in rows if r.get("status") == "failed" and not r.get("allow_failure")]
    out = []
    for r in rows:
        if r.get("allow_failure"):
            continue
        check = {"name": r.get("name"), "state": GLAB_JOBS.get(r.get("status"), PENDING)}
        if check["state"] == SKIP:
            check.update({"after": causes} if causes else {"state": PASS})
        out.append(check)
    return out


def _lab_threads(root, number):
    rows = _pages(root, ["glab", "api", "projects/:id/merge_requests/%d/discussions?per_page=100" % number,
                         "--paginate"])
    if rows is None:
        return None, None
    threads, comments = [], []
    for row in rows:
        notes = [n for n in row.get("notes") or [] if isinstance(n, dict) and not n.get("system")]
        if not notes:
            continue
        who = notes[0].get("author") or {}
        login, bot = who.get("username"), who.get("bot") is True
        open_notes = [n for n in notes if n.get("resolvable")]
        if open_notes:
            place = notes[0].get("position") or {}
            threads.append({"id": row.get("id"), "resolved": all(n.get("resolved") for n in open_notes),
                            "author": login, "bot": bot, "path": place.get("new_path") or place.get("old_path"),
                            "line": place.get("new_line") or place.get("old_line"),
                            "body": (notes[0].get("body") or "")[:BODY]})
        else:
            comments.append({"id": notes[0].get("id"), "author": login, "bot": bot,
                             "at": epoch(notes[0].get("created_at")),
                             "body": (notes[0].get("body") or "")[:BODY]})
    return threads, comments
