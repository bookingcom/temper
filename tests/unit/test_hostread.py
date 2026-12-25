"""hostread.py: the facts of a request come from the JSON of gh or glab, in one form for each host."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import hostread, ready  # noqa: E402

# A fake program of the host: it prints the answer of the first key that is in its arguments, and its exit code.
FAKE = """#!/usr/bin/env python3
import json, sys
line = " ".join(sys.argv[1:])
with open(%(log)r, "a") as f:
    f.write(line + "\\n")
for key, (text, code) in json.load(open(%(answers)r)):
    if key in line:
        print(text)
        sys.exit(code)
sys.exit(1)
"""

GH_VIEW = {"number": 7, "url": "https://github.example/o/r/pull/7", "state": "OPEN", "isDraft": True,
           "mergeable": "MERGEABLE", "mergeStateStatus": "BEHIND", "headRefOid": "abc", "baseRefName": "main"}
GH_THREADS = {"data": {"repository": {"pullRequest": {
    "reviewThreads": {"nodes": [
        {"id": "T1", "isResolved": False, "path": "a.py",
         "comments": {"nodes": [{"body": "Use a lock here.", "author": {"__typename": "Bot", "login": "scan"}}]}},
        {"id": "T2", "isResolved": True, "path": "b.py",
         "comments": {"nodes": [{"author": {"__typename": "User", "login": "ann"}}]}}]},
    "comments": {"nodes": [
        {"id": "C1", "createdAt": "2026-12-19T10:00:00Z", "body": "Overview: ok.", "author": {"__typename": "Bot", "login": "review"}},
        {"id": "C2", "createdAt": "2026-12-19T11:00:00Z", "author": {"__typename": "User", "login": "ann"}}]}}}}}
GL_VIEW = {"iid": 9, "web_url": "https://code.example/o/r/-/merge_requests/9", "state": "opened", "draft": True,
           "sha": "abc", "target_branch": "main", "has_conflicts": False, "detailed_merge_status": "need_rebase",
           "head_pipeline": {"id": 55, "sha": "abc", "status": "failed"}}
GL_JOBS = [{"name": "tests", "status": "failed", "allow_failure": False},
           {"name": "flaky-lint", "status": "failed", "allow_failure": True},
           {"name": "deploy", "status": "manual", "allow_failure": False},
           {"name": "build", "status": "running", "allow_failure": False}]
GL_NOTES = [
    {"id": "d1", "individual_note": False, "notes": [
        {"id": 1, "author": {"username": "scan", "bot": True}, "resolvable": True, "resolved": False, "body": "Use a lock.",
         "position": {"new_path": "a.py"}}]},
    {"id": "d2", "individual_note": False, "notes": [
        {"id": 2, "author": {"username": "ann"}, "resolvable": True, "resolved": True, "position": {"new_path": "b.py"}},
        {"id": 3, "author": {"username": "bob"}, "resolvable": True, "resolved": True}]},
    {"id": "d3", "individual_note": True, "notes": [
        {"id": 4, "author": {"username": "review", "bot": True}, "resolvable": False,
         "created_at": "2026-12-19T10:00:00.123+00:00"}]},
    {"id": "d4", "individual_note": True, "notes": [
        {"id": 5, "author": {"username": "ann"}, "system": True, "resolvable": False, "created_at": "2026-12-19T10:00:00Z"}]}]


class Reads(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.bin = tempfile.mkdtemp(prefix="temper-bin-")
        self.log = os.path.join(self.bin, "log")
        self.answers = os.path.join(self.bin, "answers.json")
        self.path = os.environ["PATH"]
        os.environ["PATH"] = os.pathsep.join([self.bin, os.path.dirname(sys.executable), "/usr/bin", "/bin"])

    def tearDown(self):
        os.environ["PATH"] = self.path
        self.p.remove()
        subprocess.run(["rm", "-rf", self.bin])

    def tool(self, name, url, answers):
        subprocess.run(["git", "-C", self.p.path, "remote", "add", "origin", url], check=True)
        with open(self.answers, "w") as f:
            json.dump([[key, [text if isinstance(text, str) else json.dumps(text), code]]
                       for key, text, code in answers], f)
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write(FAKE % {"log": self.log, "answers": self.answers})
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)

    def calls(self):
        with open(self.log) as f:
            return f.read().splitlines()

    def hub(self, **change):
        answers = {"view": (GH_VIEW, 0), "required": ([{"name": "tests", "state": "FAILURE", "bucket": "fail"}], 8),
                   "checks": ([{"name": "tests", "state": "FAILURE", "bucket": "fail"},
                               {"name": "extra", "state": "PENDING", "bucket": "pending"}], 8),
                   "repo": ({"owner": {"login": "o"}, "name": "r"}, 0), "graphql": (GH_THREADS, 0),
                   "runs": ({"total_count": 0, "check_runs": []}, 0), "status": ({"total_count": 0, "statuses": []}, 0)}
        answers.update(change)
        self.tool("gh", "https://github.com/o/r.git",
                  [("pr view", ) + answers["view"], ("--required", ) + answers["required"],
                   ("pr checks", ) + answers["checks"], ("repo view", ) + answers["repo"],
                   ("api graphql", ) + answers["graphql"], ("/check-runs", ) + answers["runs"],
                   ("/status", ) + answers["status"]])
        return hostread.facts(self.p.path, "b")

    def lab(self, **change):
        answers = {"view": (GL_VIEW, 0), "jobs": (GL_JOBS, 0), "notes": (GL_NOTES, 0), "bridges": ([], 0)}
        answers.update(change)
        self.tool("glab", "https://code.example.com/o/r.git",
                  [("mr view", ) + answers["view"], ("/jobs", ) + answers["jobs"],
                   ("/bridges", ) + answers["bridges"], ("/discussions", ) + answers["notes"]])
        return hostread.facts(self.p.path, "b")

    def test_hub_gives_the_facts_in_the_one_form(self):
        f = self.hub()
        self.assertEqual({k: f[k] for k in ("tool", "id", "url", "state", "draft", "head", "base", "conflict", "update")},
                         {"tool": "gh", "id": 7, "url": "https://github.example/o/r/pull/7", "state": "open",
                          "draft": True, "head": "abc", "base": "main", "conflict": False, "update": True})
        self.assertEqual(f["checks"], [{"name": "tests", "state": "fail"}])  # the required checks only
        self.assertIsNone(f["pipeline"])  # gh has checks, not one pipeline
        self.assertEqual(f["threads"], [
            {"id": "T1", "resolved": False, "author": "scan", "bot": True, "path": "a.py", "line": None, "body": "Use a lock here."},
            {"id": "T2", "resolved": True, "author": "ann", "bot": False, "path": "b.py", "line": None, "body": ""}])
        self.assertEqual(f["comments"], [{"id": "C1", "author": "review", "bot": True, "at": 1797674400, "body": "Overview: ok."},
                                         {"id": "C2", "author": "ann", "bot": False, "at": 1797678000, "body": ""}])

    def test_hub_with_no_branch_rule_takes_each_check_of_the_head(self):
        f = self.hub(required=("no required checks reported on the 'b' branch", 1))
        self.assertEqual(f["checks"], [{"name": "tests", "state": "fail"}, {"name": "extra", "state": "pending"}])

    def test_hub_with_no_check_gives_an_empty_list(self):
        f = self.hub(required=("no required checks reported", 1), checks=("no checks reported on the 'b' branch", 1))
        self.assertEqual(f["checks"], [])

    def test_hub_a_read_of_the_checks_that_fails_is_none_never_an_empty_list(self):
        """A timeout, a network error or an expired login prints no list: it is not a head with no check."""
        f = self.hub(required=("error connecting to api.github.com", 1), checks=("error connecting", 1),
                     runs=("error connecting", 1))
        self.assertIsNone(f["checks"])
        items = ready.host_items(f, 1)
        self.assertEqual((items[3][0], items[4][0]), ("not measured", "not measured"))
        subprocess.run(["git", "-C", self.p.path, "remote", "remove", "origin"], check=True)
        f = self.hub(required=("none", 1), checks=("none", 1), runs=({"total_count": 2, "check_runs": []}, 0))
        self.assertIsNone(f["checks"])  # the host counts checks that the list did not show

    def test_hub_a_skipped_check_is_a_pass(self):
        """The host counts a skipped check (a job whose if: is false) as a pass for the merge."""
        f = self.hub(required=([{"name": "tests", "bucket": "pass"}, {"name": "deploy", "bucket": "skipping"}], 0))
        self.assertEqual(f["checks"], [{"name": "tests", "state": "pass"}, {"name": "deploy", "state": "pass"}])
        self.assertEqual(ready.host_items(f, 1)[4], ("pass", "none"))

    def test_hub_that_does_not_say_is_none(self):
        f = self.hub(view=(dict(GH_VIEW, mergeable="UNKNOWN", mergeStateStatus="UNKNOWN"), 0),
                        graphql=("error: rate limit", 1))
        self.assertEqual((f["conflict"], f["update"], f["threads"], f["comments"]), (None, None, None, None))
        self.assertEqual(ready.host_items(f, 1)[8][0], "not measured")

    def test_lab_gives_the_facts_in_the_one_form(self):
        f = self.lab()
        self.assertEqual({k: f[k] for k in ("tool", "id", "url", "state", "draft", "head", "base", "conflict", "update")},
                         {"tool": "glab", "id": 9, "url": "https://code.example/o/r/-/merge_requests/9",
                          "state": "open", "draft": True, "head": "abc", "base": "main", "conflict": False,
                          "update": True})
        self.assertEqual(f["pipeline"], 55)
        # a job that is allowed to fail does not count; a manual job that blocks is its own state
        self.assertEqual(f["checks"], [{"name": "tests", "state": "fail"}, {"name": "deploy", "state": "manual"},
                                       {"name": "build", "state": "pending"}])
        self.assertEqual(f["threads"], [
            {"id": "d1", "resolved": False, "author": "scan", "bot": True, "path": "a.py", "line": None, "body": "Use a lock."},
            {"id": "d2", "resolved": True, "author": "ann", "bot": False, "path": "b.py", "line": None, "body": ""}])
        self.assertEqual(f["comments"], [{"id": 4, "author": "review", "bot": True, "at": 1797674400, "body": ""}])
        self.assertIn("api projects/:id/pipelines/55/jobs?per_page=100 --paginate", self.calls())

    def test_lab_reads_the_trigger_jobs_of_child_pipelines(self):
        """A real request (2026-12-22): the CI of the project ran in child pipelines (trigger jobs, which the host calls
        bridges). The jobs call does not list them, so Temper saw 0 checks and the wait for CI ended at once."""
        bridges = [{"name": "api_pipeline", "status": "running", "allow_failure": False},
                   {"name": "review", "status": "success", "allow_failure": True}]
        f = self.lab(jobs=([{"name": "sast", "status": "success", "allow_failure": True}], 0), bridges=(bridges, 0))
        self.assertEqual(f["checks"], [{"name": "api_pipeline", "state": "pending"}])
        self.assertIn("api projects/:id/pipelines/55/bridges?per_page=100 --paginate", self.calls())

    def test_lab_skipped_jobs_after_a_failed_job_name_the_failed_job(self):
        """A real request (2026-12-24): the job of the quality gate failed, and the trigger jobs of a later stage were
        skipped only because of it. A failed job that is allowed to fail is no cause."""
        jobs = [{"name": "test", "status": "success", "allow_failure": False, "stage": "test"},
                {"name": "code-quality", "status": "failed", "allow_failure": False, "stage": "quality"},
                {"name": "contract-check", "status": "failed", "allow_failure": True, "stage": "test"}]
        bridges = [{"name": "schema-publish", "status": "skipped", "allow_failure": False, "stage": "publish"},
                   {"name": "schema-check", "status": "skipped", "allow_failure": False, "stage": "publish"},
                   {"name": "deploy-review", "status": "skipped", "allow_failure": True, "stage": "deploy"}]
        f = self.lab(jobs=(jobs, 0), bridges=(bridges, 0))
        self.assertEqual(f["checks"], [
            {"name": "test", "state": "pass"}, {"name": "code-quality", "state": "fail"},
            {"name": "schema-publish", "state": "skip", "after": ["code-quality"]},
            {"name": "schema-check", "state": "skip", "after": ["code-quality"]}])
        got = ready.host_items(f, 1)
        self.assertEqual(got[3], ("fail", "failed: code-quality"))
        self.assertEqual(got[4], ("not measured", "schema-publish, schema-check skipped because code-quality failed; "
                                                  "they run after it passes"))

    def test_lab_a_failed_trigger_job_is_the_cause_and_a_manual_job_is_no_skip(self):
        """Another pipeline: no job failed, a trigger job failed with its child pipeline, and the next one skipped."""
        jobs = [{"name": "test", "status": "success", "allow_failure": False},
                {"name": "deploy", "status": "manual", "allow_failure": False}]
        bridges = [{"name": "schema-check", "status": "failed", "allow_failure": False},
                   {"name": "schema-publish", "status": "skipped", "allow_failure": False}]
        got = ready.host_items(self.lab(jobs=(jobs, 0), bridges=(bridges, 0)), 1)
        self.assertEqual(got[3], ("fail", "failed: schema-check"))
        self.assertEqual(got[4], ("fail", "deploy waits for a person to start it; schema-publish skipped because "
                                          "schema-check failed; they run after it passes"))

    def test_lab_a_skipped_job_with_no_failed_job_is_a_pass(self):
        """A job of when: on_failure is skipped when each job passes: the host counts it as a pass."""
        jobs = [{"name": "test", "status": "success", "allow_failure": False},
                {"name": "lint", "status": "failed", "allow_failure": True},
                {"name": "docs", "status": "skipped", "allow_failure": False}]
        got = ready.host_items(self.lab(jobs=(jobs, 0)), 1)
        self.assertEqual((got[3], got[4]), (("pass", "2 of 2"), ("pass", "none")))

    def test_lab_trigger_jobs_that_do_not_read_are_none(self):
        self.assertIsNone(self.lab(bridges=("404 not found", 1))["checks"])

    def test_lab_reads_each_page(self):
        pages = json.dumps(GL_JOBS[:2]) + "\n" + json.dumps(GL_JOBS[2:])
        self.assertEqual(len(self.lab(jobs=(pages, 0))["checks"]), 3)

    def test_lab_pipeline_that_was_skipped_or_is_of_an_older_commit(self):
        f = self.lab(view=(dict(GL_VIEW, head_pipeline={"id": 55, "sha": "abc", "status": "skipped"}), 0))
        self.assertEqual(f["checks"], [{"name": "pipeline", "state": "skip"}])

    def test_lab_pipeline_of_an_older_commit_waits(self):
        f = self.lab(view=(dict(GL_VIEW, head_pipeline={"id": 55, "sha": "old", "status": "success"}), 0))
        self.assertEqual(f["checks"], [{"name": "pipeline", "state": "pending"}])

    def test_lab_with_no_pipeline_has_no_check(self):
        f = self.lab(view=(dict(GL_VIEW, head_pipeline=None), 0))
        self.assertEqual(f["checks"], [])

    def test_lab_that_does_not_say_is_none(self):
        f = self.lab(view=(dict(GL_VIEW, has_conflicts=None, detailed_merge_status="checking"), 0),
                        jobs=("404 not found", 1), notes=("{\"message\": \"401\"}", 1))
        self.assertEqual((f["conflict"], f["update"], f["checks"], f["threads"]), (None, None, None, None))

    def test_no_request_and_no_program_give_none(self):
        self.assertIsNone(self.hub(view=("no pull requests found for branch b", 1)))
        os.remove(os.path.join(self.bin, "gh"))
        self.assertIsNone(hostread.facts(self.p.path, "b"))
        self.assertEqual(set(s for s, _ in ready.host_items(None, None).values()), {"not measured"})

    def test_the_same_list_judges_the_two_hosts(self):
        """The contract: the two hosts give the same states for the same request."""
        hub = ready.host_items(self.hub(required=("none", 1), checks=(
            [{"name": "tests", "bucket": "fail"}, {"name": "build", "bucket": "pending"}], 8)), 1797670000)
        subprocess.run(["git", "-C", self.p.path, "remote", "remove", "origin"], check=True)
        os.remove(os.path.join(self.bin, "gh"))
        lab = ready.host_items(self.lab(jobs=([GL_JOBS[0], GL_JOBS[3]], 0)), 1797670000)
        self.assertEqual({n: s for n, (s, _) in hub.items()}, {n: s for n, (s, _) in lab.items()})
        self.assertEqual({n: s for n, (s, _) in hub.items()},
                         {1: "pass", 2: "fail", 3: "fail", 4: "fail", 5: "pass", 6: "fail", 8: "fail", 11: "pass"})


class ThreadPages(unittest.TestCase):
    """gh gives at most 100 review threads for each query: Temper reads each page (review, 2026-12-22)."""

    def page(self, ids, cursor):
        return {"data": {"repository": {"pullRequest": {
            "reviewThreads": {"pageInfo": {"hasNextPage": cursor is not None, "endCursor": cursor},
                              "nodes": [{"id": i, "isResolved": False, "comments": {"nodes": []}} for i in ids]},
            "comments": {"nodes": []}}}}}

    def read(self, pages):
        calls = []

        def answer(root, args):
            calls.append(args)
            return {"owner": {"login": "o"}, "name": "r"} if args[1] == "repo" else pages[len(calls) - 2]
        from unittest import mock
        with mock.patch.object(hostread, "_json", side_effect=answer):
            return hostread._hub_threads("/x", 7), calls

    def test_each_page_of_threads_is_read(self):
        (threads, _), calls = self.read([self.page(["T1"], "c1"), self.page(["T2"], None)])
        self.assertEqual([t["id"] for t in threads], ["T1", "T2"])
        self.assertIn("after=c1", calls[2])
        self.assertNotIn("after=c1", calls[1])

    def test_too_many_pages_is_not_measured(self):
        pages = [self.page(["T%d" % n], "c%d" % n) for n in range(hostread.THREAD_PAGES + 1)]
        (threads, notes), calls = self.read(pages)
        self.assertEqual((threads, notes), (None, None))
        self.assertEqual(len(calls), hostread.THREAD_PAGES + 1)


class Times(unittest.TestCase):
    def test_the_times_of_the_two_hosts(self):
        self.assertEqual(hostread.epoch("2026-12-19T10:00:00Z"), 1797674400)
        self.assertEqual(hostread.epoch("2026-12-19T11:00:00.123+01:00"), 1797674400)
        self.assertEqual(hostread.epoch("2026-12-19T10:00:00.5Z"), 1797674400)
        self.assertIsNone(hostread.epoch("yesterday"))
        self.assertIsNone(hostread.epoch(None))

    def test_the_time_of_the_head_comes_from_git(self):
        p = Project()
        try:
            subprocess.run(["git", "-C", p.path, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit",
                            "-q", "--allow-empty", "-m", "one"], check=True)
            head = subprocess.run(["git", "-C", p.path, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            self.assertIsInstance(hostread.head_time(p.path, head), int)
            self.assertIsNone(hostread.head_time(p.path, "0" * 40))
            self.assertIsNone(hostread.head_time(p.path, None))
        finally:
            p.remove()


if __name__ == "__main__":
    unittest.main()
