"""The stops before a run, the slug and the default branch."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import intent, repo, store  # noqa: E402


def git(path, *args):
    subprocess.run(["git", "-C", path, "-c", "user.name=T", "-c", "user.email=t@example.invalid"] + list(args),
                   check=True, capture_output=True)


class Stops(unittest.TestCase):
    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.remove()

    def start(self, text="add a thing"):
        return self.p.run("start", "--stdin", stdin=text)

    def test_a_folder_that_is_not_a_git_repository(self):
        p = Project(git=False)
        try:
            result = p.run("start", "--stdin", stdin="x")
            self.assertEqual(result.returncode, 1)
            self.assertIn("not a git repository", result.stdout)
        finally:
            p.remove()

    def test_a_detached_head(self):
        self.p.write("a.txt", "a")
        git(self.p.path, "add", "a.txt")
        git(self.p.path, "commit", "-q", "-m", "a")
        git(self.p.path, "checkout", "-q", "--detach")
        result = self.start()
        self.assertEqual(result.returncode, 1)
        self.assertIn("detached", result.stdout)
        self.assertFalse(os.path.exists(self.p.file(".temper/state.json")))

    def test_temper_folder_is_a_symlink(self):
        other = Project(git=False)
        try:
            os.symlink(other.path, self.p.file(".temper"))
            result = self.start()
            self.assertEqual(result.returncode, 1)
            self.assertIn("symlink", result.stdout)
            self.assertEqual(os.listdir(other.path), [])
        finally:
            other.remove()

    def test_the_home_folder(self):
        result = self.p.run("start", "--stdin", stdin="x", env={"HOME": self.p.path})
        self.assertEqual(result.returncode, 1)
        self.assertIn("home folder", result.stdout)

    def test_a_run_that_is_active(self):
        self.assertEqual(self.start().returncode, 0)
        with open(os.path.join(self.p.path, ".temper", "state.json"), encoding="utf-8") as f:
            slug = json.load(f)["slug"]
        result = self.start("a second thing")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(json.loads(result.stdout)["ask"]["id"], "second-start")
        with open(os.path.join(self.p.path, ".temper", "state.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["slug"], slug)


    def test_python_older_than_3_9(self):
        """temper.py stops before it loads any module of Temper."""
        script = os.path.join(ROOT, "plugin", "scripts", "temper.py")
        code = ("import runpy, sys; sys.version_info = (3, 8, 18, 'final', 0); sys.argv = ['temper.py', 'next']; "
                "runpy.run_path(%r, run_name='__main__')" % script)
        out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True)
        self.assertEqual((out.returncode, out.stdout), (1, "Temper needs Python 3.9 or later. This Python is 3.8.\n"))

class Slug(unittest.TestCase):
    def test_lower_case_first_six_words_with_hyphens(self):
        self.assertEqual(repo.make_slug("Add a Login LOCKOUT after five tries now"), "add-a-login-lockout-after-five")

    def test_at_most_50_characters_cut_between_words(self):
        slug = repo.make_slug("internationalization localization configuration administration x")
        self.assertEqual(slug, "internationalization-localization-configuration")
        self.assertEqual(repo.make_slug("a" * 60), "a" * 50)  # one long word: cut, the only case in a word

    def test_signs_are_not_words(self):
        self.assertEqual(repo.make_slug('"Fix: the $(cart) total!"'), "fix-the-cart-total")

    def test_a_request_with_no_letters(self):
        self.assertEqual(repo.make_slug("!!! ???"), "run")

    def test_the_ticket_key_and_the_words_of_a_url_are_not_in_the_slug(self):
        self.assertEqual(repo.make_slug("ABC-123 add login lockout"), "add-login-lockout")
        self.assertEqual(repo.make_slug("add lockout for ABC-9 now"), "add-lockout-for-now")
        self.assertEqual(repo.make_slug("Fix the cart https://tickets.example.com/browse/ABC-123 now"),
                         "fix-the-cart-now")
        self.assertEqual(repo.make_slug("#12 the total is wrong"), "the-total-is-wrong")

    def test_a_request_that_is_only_a_url(self):
        self.assertTrue(repo.only_url("https://tickets.example.com/browse/ABC-123"))
        self.assertTrue(repo.only_url(" ABC-123  https://tickets.example.com/x "))
        self.assertFalse(repo.only_url("Fix https://tickets.example.com/x now"))
        self.assertEqual(repo.make_slug("https://tickets.example.com/browse/ABC-123"), "run")

    def test_the_scope_of_a_commit_is_the_key_else_the_slug(self):
        self.assertEqual(repo.scope({"request": "ABC-123 add login lockout", "slug": "add-login-lockout"}), "ABC-123")
        self.assertEqual(repo.scope({"request": "#12 the total", "slug": "the-total"}), "#12")
        self.assertEqual(repo.scope({"request": "add a lockout", "slug": "add-a-lockout"}), "add-a-lockout")

    def test_a_slug_that_exists_gets_a_number(self):
        p = Project()
        try:
            os.makedirs(p.file(".temper/specs/add-a-thing"))
            os.makedirs(p.file(".temper/specs/add-a-thing-2"))
            self.assertEqual(repo.unique_slug(p.path, "add a thing"), "add-a-thing-3")
            self.assertEqual(repo.unique_slug(p.path, "other"), "other")
        finally:
            p.remove()

    def test_the_folder_starts_with_the_ticket_key(self):
        p = Project()
        try:
            self.assertEqual(repo.unique_slug(p.path, "ABC-435 usage events carry order", key="ABC-435"),
                             "abc-435-usage-events-carry-order")
            self.assertEqual(repo.unique_slug(p.path, "https://tickets.example.com/browse/ABC-1", key="ABC-1"), "abc-1")
            os.makedirs(p.file(".temper/specs/abc-1-the-cart"))
            self.assertEqual(repo.unique_slug(p.path, "the cart", key="ABC-1"), "abc-1-the-cart-2")
        finally:
            p.remove()


class Instructions(unittest.TestCase):
    def test_each_agent_prompt_names_the_project_instructions(self):
        from temper_lib import flow
        p = Project()
        try:
            self.assertIsNone(repo.instruction_line(p.path))
            p.write("AGENTS.md", "# rules\n")
            p.write("CONTRIBUTING.md", "# how\n")
            head = flow._head(p.path, {"slug": "x"}, "build")
            self.assertIn("The project instructions: AGENTS.md, CONTRIBUTING.md. Read each one whole before you work.",
                          "\n".join(head))
        finally:
            p.remove()


class BranchName(unittest.TestCase):
    """The name of the new branch: a ticket key of the request."""

    def test_the_first_key(self):
        self.assertEqual(repo.ticket_key("Fix ABC-123 and DEF-4 now"), "ABC-123")
        self.assertEqual(repo.ticket_key("Fix #45 please"), "45")
        self.assertEqual(repo.ticket_key("AB2-7: a key with a digit"), "AB2-7")

    def test_no_key(self):
        for text in ("fix the utf-8 bug", "Abc-123 is not upper case", "ABC-123x", "xABC-123", "SAVE10 twice",
                     "C#1 is not an issue"):
            self.assertIsNone(repo.ticket_key(text), text)

    def test_the_start_keeps_the_key_and_the_commits_and_the_branch_use_it(self):
        """The form of a key is in one place (repo.KEY); the start keeps the key of the request in the state."""
        p = Project()
        try:
            state = store.begin_run(p.path, "implement ABC-1 (not the branch of DEF-2)", "x", {"branch": "main"})
            self.assertEqual(state["key"], "ABC-1")
        finally:
            p.remove()
        self.assertEqual(repo.scope({"slug": "s", "request": "ABC-1 x", "key": "ABC-1"}), "ABC-1")
        self.assertEqual(repo.scope({"slug": "s", "request": "words", "key": None}), "s")
        self.assertEqual(repo.scope({"slug": "s", "request": "fix #12"}), "#12")  # a run saved before the field
        self.assertEqual(repo.branch_base("feature/", repo.run_key({"key": "#12"}), "x"), "feature/12-x")
        self.assertIsNone(getattr(intent, "SOURCE", None))  # no second form of a key

    def test_the_key_leaves_the_slug(self):
        self.assertEqual(repo.branch_base("feature/", "ABC-123 add login lockout", "add-login-lockout"),
                         "feature/ABC-123-add-login-lockout")
        self.assertEqual(repo.branch_base("fix/", "#12 the total is wrong", "the-total-is-wrong"),
                         "fix/12-the-total-is-wrong")

    def test_a_key_in_the_middle_goes_first(self):
        self.assertEqual(repo.branch_base("feature/", "add lockout for ABC-9", "add-lockout-for"),
                         "feature/ABC-9-add-lockout-for")

    def test_no_key_gives_the_slug(self):
        self.assertEqual(repo.branch_base("feature/", "add a lockout", "add-a-lockout"), "feature/add-a-lockout")

    def test_a_typed_name_is_checked(self):
        p = Project()
        try:
            git(p.path, "commit", "-q", "--allow-empty", "-m", "one")
            git(p.path, "branch", "feature/taken")
            self.assertIsNone(repo.branch_problem(p.path, "feature/my-lockout"))
            self.assertEqual(repo.branch_problem(p.path, "feature/taken"), "a branch feature/taken exists already")
            self.assertEqual(repo.branch_problem(p.path, "bad..name"), "bad..name is not a valid branch name")
        finally:
            p.remove()


class DefaultBranch(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.p.write("a.txt", "a")
        git(self.p.path, "add", "a.txt")
        git(self.p.path, "commit", "-q", "-m", "a")

    def tearDown(self):
        self.p.remove()

    def test_the_target_of_origin_head(self):
        git(self.p.path, "branch", "-M", "work")
        sha = subprocess.run(["git", "-C", self.p.path, "rev-parse", "HEAD"], capture_output=True,
                             text=True).stdout.strip()
        git(self.p.path, "update-ref", "refs/remotes/origin/develop", sha)
        git(self.p.path, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/develop")
        self.assertEqual(repo.default_branch(self.p.path), "develop")

    def test_main_when_there_is_no_origin_head(self):
        git(self.p.path, "branch", "-M", "work")
        git(self.p.path, "branch", "main")
        git(self.p.path, "branch", "master")
        self.assertEqual(repo.default_branch(self.p.path), "main")

    def test_master_when_there_is_no_main(self):
        git(self.p.path, "branch", "-M", "master")
        self.assertEqual(repo.default_branch(self.p.path), "master")

    def test_main_when_neither_exists(self):
        git(self.p.path, "branch", "-M", "trunk")
        self.assertEqual(repo.default_branch(self.p.path), "main")

    def test_current_branch_and_commit(self):
        git(self.p.path, "branch", "-M", "work")
        self.assertEqual(repo.current_branch(self.p.path), "work")
        self.assertEqual(len(repo.head_commit(self.p.path)), 40)

    def test_a_repository_with_no_commit(self):
        p = Project()
        try:
            self.assertIsNone(repo.head_commit(p.path))
            self.assertTrue(repo.current_branch(p.path))
        finally:
            p.remove()


class DiffStat(unittest.TestCase):
    """The size of the change of a file that is in no group, for question B (a real run, 2026-12-15)."""

    def setUp(self):
        self.p = Project()
        with open(os.path.join(self.p.path, "a.txt"), "w") as f:
            f.write("one\ntwo\n")
        env = dict(os.environ, GIT_AUTHOR_NAME="T", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="T",
                   GIT_COMMITTER_EMAIL="t@example.invalid")
        subprocess.run(["git", "-C", self.p.path, "add", "."], check=True, env=env)
        subprocess.run(["git", "-C", self.p.path, "commit", "-qm", "start"], check=True, env=env)

    def tearDown(self):
        self.p.remove()

    def test_a_changed_a_new_and_a_deleted_file(self):
        with open(os.path.join(self.p.path, "a.txt"), "w") as f:
            f.write("one\n2\nthree\n")
        with open(os.path.join(self.p.path, "b.txt"), "w") as f:
            f.write("x\ny\nz\n")
        self.assertEqual(repo.diff_stat(self.p.path, "a.txt"), "+2 -1")
        self.assertEqual(repo.diff_stat(self.p.path, "b.txt"), "new file, +3")
        os.remove(os.path.join(self.p.path, "a.txt"))
        self.assertEqual(repo.diff_stat(self.p.path, "a.txt"), "deleted")


class Dirty(unittest.TestCase):
    """A real run (2026-12-24): Temper wrote .claude/temper.config.yaml, git did not track it, and the Pipeline stage
    saw a work tree with changes at each start."""

    def setUp(self):
        self.p = Project()
        with open(os.path.join(self.p.path, "a.txt"), "w") as f:
            f.write("a")
        git(self.p.path, "add", ".")
        git(self.p.path, "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", "start")

    def tearDown(self):
        self.p.remove()

    def test_an_untracked_config_of_temper_is_no_change_of_the_person_and_a_tracked_one_is(self):
        os.makedirs(os.path.join(self.p.path, ".claude"), exist_ok=True)
        with open(os.path.join(self.p.path, ".claude", "temper.config.yaml"), "w") as f:
            f.write("check.commands:\n  test: true\n")
        self.assertEqual(repo.changes(self.p.path), {})
        git(self.p.path, "add", ".claude")
        git(self.p.path, "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", "config")
        with open(os.path.join(self.p.path, ".claude", "temper.config.yaml"), "a") as f:
            f.write("  lint: true\n")
        self.assertEqual(list(repo.changes(self.p.path)), [".claude/temper.config.yaml"])

    def test_the_file_rule_sees_an_untracked_config(self):
        """An agent that changes the untracked config can change the commands of Check: the file rule and the
        guards of a run see it (repo.dirty), only the Pipeline stage does not (repo.changes)."""
        os.makedirs(os.path.join(self.p.path, ".claude"), exist_ok=True)
        with open(os.path.join(self.p.path, ".claude", "temper.config.yaml"), "w") as f:
            f.write("check.commands:\n  lint: true\n")
        self.assertEqual(list(repo.dirty(self.p.path)), [".claude/temper.config.yaml"])


class Commits(unittest.TestCase):
    """A real run (2026-12-10): an agent ran `git rm`, and each commit of the CLI then failed."""

    def setUp(self):
        self.p = Project()
        for name in ("a.txt", "b.txt"):
            with open(os.path.join(self.p.path, name), "w") as f:
                f.write(name)
        git(self.p.path, "add", ".")
        git(self.p.path, "commit", "-qm", "start")
        self.env = mock.patch.dict(os.environ, {"GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                                                "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@example.invalid"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.p.remove()

    def files(self):
        out = subprocess.run(["git", "-C", self.p.path, "show", "--name-status", "--format=", "HEAD"],
                             capture_output=True, text=True).stdout
        return sorted(out.split())

    def test_a_delete_that_git_rm_staged(self):
        git(self.p.path, "rm", "-q", "b.txt")
        with open(os.path.join(self.p.path, "a.txt"), "a") as f:
            f.write("more")
        sha, output = repo.commit(self.p.path, ["a.txt", "b.txt"], "a change")
        self.assertTrue(sha, output)
        self.assertEqual(self.files(), ["D", "M", "a.txt", "b.txt"])

    def test_a_delete_with_no_other_path(self):
        git(self.p.path, "rm", "-q", "b.txt")
        with open(os.path.join(self.p.path, "c.txt"), "w") as f:
            f.write("not of the run")
        sha, output = repo.commit(self.p.path, ["b.txt"], "remove b")
        self.assertTrue(sha, output)
        self.assertEqual(self.files(), ["D", "b.txt"])  # git add -A with no path would take c.txt too

    def test_each_commit_of_the_cli_has_the_two_trailers(self):
        from temper_lib import store
        state = {}
        message = repo.signed("feat(ABC-1): G1 a title\n\nA body line.", state)
        with open(os.path.join(self.p.path, "a.txt"), "a") as f:
            f.write("more")
        sha, output = repo.commit(self.p.path, ["a.txt"], message)
        self.assertTrue(sha, output)
        trailers = subprocess.run(["git", "-C", self.p.path, "log", "-1", "--format=%(trailers:only,unfold)"],
                                  capture_output=True, text=True).stdout.split("\n")
        self.assertEqual(trailers[:2], ["Made-with: Temper %s" % store.version(), "Temper-Run: %s" % state["run_id"]])
        self.assertRegex(state["run_id"], r"^t-[0-9a-f]{8}$")
        self.assertNotEqual(store.version(), "unknown")
        self.assertEqual(repo.signed("x", state), repo.signed("x", state))  # one id for each run

    def test_the_changes_of_the_run_leave_out_the_files_from_before_it(self):
        with open(os.path.join(self.p.path, "probe.sh"), "w") as f:
            f.write("the person's own file")
        before = repo.dirty(self.p.path)
        with open(os.path.join(self.p.path, "a.txt"), "a") as f:
            f.write("the run")
        self.assertEqual(repo.run_changes(self.p.path, before), ["a.txt"])
        with open(os.path.join(self.p.path, "probe.sh"), "a") as f:
            f.write(", changed by the run")
        self.assertEqual(repo.run_changes(self.p.path, before), ["a.txt", "probe.sh"])
        self.assertEqual(repo.run_changes(self.p.path, None), ["a.txt", "probe.sh"])


if __name__ == "__main__":
    unittest.main()
