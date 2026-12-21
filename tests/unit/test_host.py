"""host.py: the draft request gets its text as its description, with gh or glab when the person has them."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import stat
import subprocess
import sys
import tempfile
import unittest

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import host  # noqa: E402

FAKE = """#!/usr/bin/env python3
import json, sys
args = sys.argv[1:]
with open(%(log)r, "a") as f:
    f.write(" ".join(args) + "\\n")
store = %(log)r + ".body"
def keep(flag):
    if flag in args:
        with open(store, "w") as f:
            f.write(%(change)s(args[args.index(flag) + 1]))
made = %(log)r + ".made"
import os
if args[:2] == ["pr", "view"] and "body" in args:
    print(open(store).read())
elif args[:2] == ["pr", "view"] and os.path.exists(made):
    print(json.dumps({"url": open(made).read(), "isDraft": True}))
elif args[:2] == ["pr", "view"]:
    %(view)s
elif args[:2] == ["mr", "view"]:
    print(json.dumps({"description": open(store).read(), "web_url": "https://host.example/o/r/-/merge_requests/9",
                      "draft": True}))
elif args[:2] == ["pr", "edit"] and "--add-label" in args:
    if "missing" in args:
        print("could not add label: 'missing' not found"); sys.exit(1)
elif args[:2] in (["pr", "create"], ["pr", "edit"]):
    keep("--body")
    if args[1] == "create":
        open(made, "w").write("https://github.example/o/r/pull/7")
        print("Creating pull request... done: a link that Temper does not read")
elif args[:2] in (["mr", "create"], ["mr", "update"]):
    if "--label" in args and "missing" in args[args.index("--label") + 1]:
        print("label not found: missing"); sys.exit(1)
    if "--description" in args:
        keep("--description")
"""


class Describe(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.bin = tempfile.mkdtemp(prefix="temper-bin-")
        self.log = os.path.join(self.bin, "log")
        self.path = os.environ["PATH"]
        os.environ["PATH"] = os.pathsep.join([self.bin, os.path.dirname(sys.executable), "/usr/bin", "/bin"])

    def tearDown(self):
        os.environ["PATH"] = self.path
        self.p.remove()
        subprocess.run(["rm", "-rf", self.bin])

    def origin(self, url):
        subprocess.run(["git", "-C", self.p.path, "remote", "add", "origin", url], check=True)

    def tool(self, name, view="sys.exit(1)", change="str"):
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write(FAKE % {"log": self.log, "view": view, "change": change})
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)

    def calls(self):
        with open(self.log) as f:
            return f.read().splitlines()

    def test_the_program_follows_the_host_of_origin(self):
        self.origin("git@github.com:o/r.git")
        self.assertEqual(host.kind(self.p.path), "gh")
        subprocess.run(["git", "-C", self.p.path, "remote", "set-url", "origin", "https://code.example.com/o/r.git"])
        self.assertEqual(host.kind(self.p.path), "glab")
        subprocess.run(["git", "-C", self.p.path, "remote", "set-url", "origin", "/tmp/bare.git"])
        self.assertEqual(host.kind(self.p.path), "folder")
        self.tool("glab")
        self.assertEqual(host.describe(self.p.path, "b", None, "t", "x", False)[0],
                         "no description set: the origin is a folder on this computer. Copy the text of the file")
        self.assertFalse(os.path.exists(self.log))

    def test_github_opens_the_draft_with_its_body(self):
        """A real run (2026-12-08): the requests had only the template of the repository, not the text of Temper."""
        self.origin("https://github.com/o/r.git")
        self.tool("gh")
        line, made = host.describe(self.p.path, "b-part-2", "b-part-1", "S: title (part 2 of 2)", "# The text", False)
        self.assertEqual((line, made), ("description verified: gh reads back the text of the file",
                                        {"url": "https://github.example/o/r/pull/7", "draft": True, "verified": True}))
        self.assertEqual(self.calls()[-1], "pr view b-part-2 --json url,isDraft")  # the link: from the JSON of gh
        self.assertEqual(self.calls()[-2], "pr view b-part-2 --json body -q .body")
        self.assertEqual(self.calls()[-3], "pr create --draft --head b-part-2 --title S: title (part 2 of 2) --body "
                                           "# The text --base b-part-1")

    def test_github_edits_the_body_of_a_request_that_exists(self):
        self.origin("https://github.com/o/r.git")
        self.tool("gh", view="print(json.dumps({'url': 'https://github.example/o/r/pull/3', 'isDraft': False}))")
        line, made = host.describe(self.p.path, "b", None, "S: title", "text", False)
        self.assertEqual(line, "description verified: gh reads back the text of the file")
        self.assertEqual(made, {"url": "https://github.example/o/r/pull/3", "draft": False, "verified": True})
        self.assertEqual(self.calls()[-3], "pr edit b --body text")

    def test_a_description_that_the_host_changed_is_not_verified(self):
        """The check is deterministic: the text that the host gives back is compared with the file."""
        self.origin("https://github.com/o/r.git")
        self.tool("gh", change="str.upper")
        line, _ = host.describe(self.p.path, "b", None, "t", "the text", False)
        self.assertEqual(line, "draft pull request opened with gh, with its description, but the description "
                               "that gh reads back is not the text of the file")

    def test_other_hosts_set_the_description_with_glab(self):
        self.origin("https://code.example.com/o/r.git")
        self.tool("glab")
        self.assertEqual(host.describe(self.p.path, "b", None, "S: t", "text", True)[0],
                         "description verified: glab reads back the text of the file")
        self.assertEqual(self.calls()[-3], "mr update b --description text")
        line, made = host.describe(self.p.path, "c", "main", "S: t", "text", False)
        self.assertEqual(made["url"], "https://host.example/o/r/-/merge_requests/9")
        self.assertEqual(self.calls()[-3], "mr create --draft --yes --source-branch c --title S: t --description text "
                                           "--target-branch main")

    RACE = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
log, views = %(log)r, %(log)r + ".views"
with open(log, "a") as f:
    f.write(" ".join(args) + "\\n")
if args[:2] == ["mr", "view"]:
    n = int(open(views).read()) if os.path.exists(views) else 0
    open(views, "w").write(str(n + 1))
    if n < %(late)d:  # the host makes the request of the push options a moment after the push
        sys.exit(1)
    body = open(log + ".body").read() if os.path.exists(log + ".body") else ""
    print(json.dumps({"description": body, "web_url": "https://host.example/o/r/-/merge_requests/170", "draft": True}))
elif args[:2] == ["mr", "create"]:
    print("Another open merge request already exists for this source branch: !170")
    sys.exit(1)
elif args[:2] == ["mr", "update"]:
    open(log + ".body", "w").write(args[args.index("--description") + 1])
"""

    def race(self, late):
        path = os.path.join(self.bin, "glab")
        with open(path, "w") as f:
            f.write(self.RACE % {"log": self.log, "late": late})
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)

    def test_a_request_that_comes_a_moment_after_the_push_gets_its_description(self):
        """A real run (2026-12-16): the push options made !170 a moment after the push. Temper asked one time, found
        no request, ran glab mr create, which failed, and the request kept an empty description."""
        self.origin("https://code.example.com/o/r.git")
        self.race(late=2)
        self.assertIsNotNone(host.request_after_push(self.p.path, "b", tries=5, pause=0))
        self.assertEqual([c for c in self.calls() if c.startswith("mr view")], ["mr view b --output json"] * 3)
        self.assertEqual(host.describe(self.p.path, "b", None, "S: t", "text", True)[0],
                         "description verified: glab reads back the text of the file")

    def test_a_create_that_fails_because_the_request_came_updates_it(self):
        self.origin("https://code.example.com/o/r.git")
        self.race(late=0)  # the push said no request; when create fails, the request is there
        line, made = host.describe(self.p.path, "b", None, "S: t", "text", False)
        self.assertEqual(line, "description verified: glab reads back the text of the file")
        self.assertIn("mr update b --description text", self.calls())
        self.assertEqual(made["url"], "https://host.example/o/r/-/merge_requests/170")

    def test_no_program_leaves_the_text_to_copy(self):
        """The PATH holds only git: a gh of the computer (a CI runner has one in /usr/bin) is not found."""
        import shutil
        self.origin("https://github.com/o/r.git")
        only_git = os.path.join(self.bin, "only-git")
        os.makedirs(only_git)
        os.symlink(shutil.which("git", path=self.path), os.path.join(only_git, "git"))
        os.environ["PATH"] = only_git
        self.assertIsNone(shutil.which("gh"))
        self.assertEqual(host.describe(self.p.path, "b", None, "t", "x", False),
                         ("no description set: gh is not installed. Copy the text of the file", None))


class Labels(Describe):
    """B3: request.labels. gh and glab add the labels after the description; a missing label is a warning."""

    def test_github_adds_each_label(self):
        self.origin("https://github.com/o/r.git")
        self.tool("gh")
        self.assertEqual(host.label(self.p.path, "b", ["temper", "ai"], True), "labels set with gh: temper, ai")
        self.assertEqual(self.calls()[-1], "pr edit b --add-label temper --add-label ai")

    def test_glab_adds_the_labels(self):
        self.origin("https://code.example.com/o/r.git")
        self.tool("glab")
        self.assertEqual(host.label(self.p.path, "b", ["temper"], True), "labels set with glab: temper")
        self.assertEqual(self.calls()[-1], "mr update b --label temper")

    def test_a_label_that_the_host_does_not_have_is_a_warning(self):
        for url, name in (("https://github.com/o/r.git", "gh"), ("https://code.example.com/o/r.git", "glab")):
            subprocess.run(["git", "-C", self.p.path, "remote", "remove", "origin"], capture_output=True)
            self.origin(url)
            self.tool(name)
            line = host.label(self.p.path, "b", ["temper", "missing"], True)
            self.assertTrue(line.startswith("warning: labels not set (temper, missing): %s failed: " % name), line)
            self.assertIn("stops nothing", line)

    def test_no_program_says_the_labels_were_not_set(self):
        import shutil
        self.origin("https://github.com/o/r.git")
        only_git = os.path.join(self.bin, "only-git")
        os.makedirs(only_git)
        os.symlink(shutil.which("git", path=self.path), os.path.join(only_git, "git"))
        os.environ["PATH"] = only_git
        self.assertEqual(host.label(self.p.path, "b", ["temper"], False),
                         "labels not set (temper): there is no gh or glab. Add them on the page of the request")
        self.assertFalse(os.path.exists(self.log))

    def test_no_labels_no_call(self):
        self.origin("https://github.com/o/r.git")
        self.tool("gh")
        self.assertIsNone(host.label(self.p.path, "b", [], True))
        self.assertFalse(os.path.exists(self.log))

    def test_the_report_and_the_push_name_the_labels(self):
        from temper_lib import finish
        state = {"described": [{"branch": "b", "line": "x", "verified": True, "labels": "labels set with gh: temper"}]}
        self.assertEqual(finish.label_lines(state, "b"), ["labels: labels set with gh: temper"])
        self.assertEqual(finish.label_lines(state, "other"), [])


if __name__ == "__main__":
    unittest.main()
