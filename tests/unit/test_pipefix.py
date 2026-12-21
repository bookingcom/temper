"""pipefix.py: item 10 and the one repair of each start of the Pipeline stage (SPEC 20.5), in a real git repository
with an origin. The host is a fake: hostread.facts gives the facts of the request."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from clihelp import ROOT

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import hostread, pipefix, pipeline, ready  # noqa: E402

BRANCH = "feature/ABC-7-limit"


def git(root, *args):
    return subprocess.run(["git", "-C", root] + list(args), check=True, capture_output=True, text=True).stdout.strip()


class Repo(unittest.TestCase):
    """A bare origin, the branch main with one file, and the branch of the request with one change of src/a.py."""

    def setUp(self):
        top = tempfile.mkdtemp()
        self.origin, self.root = os.path.join(top, "origin.git"), os.path.join(top, "work")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.origin], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", self.root], check=True)
        for key, value in (("user.name", "T"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
            git(self.root, "config", key, value)
        git(self.root, "remote", "add", "origin", self.origin)
        self.write("src/a.py", "A = 1\n")
        self.write("README.md", "x\n")
        self.write(".gitignore", ".temper/\n")
        git(self.root, "add", ".")
        git(self.root, "commit", "-q", "-m", "base")
        git(self.root, "push", "-q", "origin", "main")
        git(self.root, "checkout", "-q", "-b", BRANCH)
        self.write("src/a.py", "A = 2\n")
        git(self.root, "commit", "-q", "-am", "change")
        git(self.root, "push", "-q", "-u", "origin", BRANCH)
        self.patches = [mock.patch.object(hostread, "head_time", return_value=100),
                        mock.patch("temper_lib.events.direct", return_value=None)]
        self.direct = self.patches[1].start()
        self.patches[0].start()
        self.addCleanup(lambda: [p.stop() for p in self.patches])

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def config(self, **commands):
        self.write(".claude/temper.config.yaml", "check.commands:\n" + "".join(
            "  %s: %s\n" % (k, v) for k, v in commands.items()))
        git(self.root, "add", ".claude")
        git(self.root, "commit", "-q", "-m", "config")
        git(self.root, "push", "-q")

    def head(self):
        return git(self.root, "rev-parse", "HEAD")

    def facts(self, **more):
        base = {"tool": "gh", "id": 7, "url": "https://github.example/o/r/pull/7", "state": hostread.OPEN,
                "draft": False, "head": self.head(), "base": "main", "conflict": False, "update": False,
                "checks": [{"name": "tests", "state": hostread.PASS}], "threads": [], "comments": []}
        base.update(more)
        return base

    def start(self, **more):
        with mock.patch.object(hostread, "facts", return_value=self.facts(**more)), \
                mock.patch("temper_lib.repo.current_branch", return_value=BRANCH):
            return pipeline.start(self.root)

    def data(self):
        return pipeline.load(self.root, BRANCH)

    def answer(self, qid, number):
        with mock.patch("temper_lib.repo.current_branch", return_value=BRANCH):
            return pipeline.answer(self.root, qid, number)

    def agent_done(self):
        with mock.patch("temper_lib.repo.current_branch", return_value=BRANCH):
            return pipeline.agent_done(self.root, "fix")

    def failed(self):
        return [{"name": "tests", "state": hostread.FAIL}]


class Item10(Repo):
    def test_the_check_commands_run_on_the_head_one_time_for_each_head(self):
        self.config(test="echo run >> .temper/count && true")
        self.start()
        self.start()
        self.assertEqual(self.data()["items"]["10"][0], ready.PASS)
        with open(os.path.join(self.root, ".temper", "count")) as f:
            self.assertEqual(f.read().count("run"), 1)

    def test_a_checkout_that_is_not_at_the_head_is_not_measured(self):
        self.config(test="true")
        self.start(head="b" * 40)
        self.assertEqual(self.data()["items"]["10"][0], ready.NOT_MEASURED)
        self.assertIn("not at the head", self.data()["items"]["10"][1])

    def test_a_change_in_the_work_tree_is_not_measured(self):
        self.config(test="true")
        self.write("src/a.py", "A = 3\n")
        self.start()
        self.assertIn("changes that are not in a commit", self.data()["items"]["10"][1])

    def test_no_command_is_not_measured(self):
        self.start()
        self.assertEqual(self.data()["items"]["10"], [ready.NOT_MEASURED, "no check command is set (check.commands)"])

    def test_a_failed_check_that_passes_here_needs_the_person(self):
        self.config(test="true")
        action = self.start(checks=self.failed())
        self.assertEqual(action["action"], "done")
        self.assertIn("A check fails on the host and each check command passes on this computer", action["show"])
        self.assertEqual(self.data()["attempts"], {})


class AgentRepair(Repo):
    def setUp(self):
        super().setUp()
        self.config(test="grep -q 'A = 3' src/a.py")

    def test_a_check_that_fails_here_too_starts_the_fix_agent_with_the_command_and_the_log(self):
        action = self.start(checks=self.failed())
        self.assertEqual((action["action"], action["agent"]["name"]), ("agent", "fix"))
        prompt = action["agent"]["prompt"]
        self.assertIn("Your repair: P1 of the pipeline", prompt)
        self.assertIn("grep -q 'A = 3' src/a.py (exit 1)", prompt)
        self.assertIn(".temper/logs/", prompt)
        self.assertRegex(prompt, r"The files that you can change: [^\n]*src/a\.py")
        self.assertEqual(list(self.data()["attempts"].values()), [1])
        sent = self.direct.call_args[0][2]
        self.assertEqual(sent[-1], ("repair", "pipeline", {"why": "check", "attempt": 1, "check": "test", "request": 7}))

    def test_a_proved_repair_is_one_commit_and_asks_to_push(self):
        self.start(checks=self.failed())
        self.write("src/a.py", "A = 3\n")
        self.agent_done()
        self.assertTrue(pipeline.pending(self.root))
        action = self.start(checks=self.failed())
        self.assertEqual((action["action"], action["ask"]["id"]), ("ask", "pipeline-push"))
        self.assertEqual([o["label"] for o in action["ask"]["options"]],
                         ["Push the repair", "Keep it on this computer", "Stop"])
        self.assertEqual(git(self.root, "log", "-1", "--format=%s"), "fix(ABC-7): pipeline test")
        self.assertNotIn("Temper-Run", git(self.root, "log", "-1", "--format=%B"))
        data = self.data()
        self.assertEqual(data["own_heads"], [self.head()])
        self.assertEqual(data["log"][-1]["result"], "committed")
        self.assertEqual(git(self.root, "rev-parse", "origin/" + BRANCH) == self.head(), False)
        line = self.answer("pipeline-push", 1)
        self.assertIn("Temper pushed", line)
        self.assertEqual(git(self.root, "rev-parse", "origin/" + BRANCH), self.head())
        self.assertEqual(self.data()["state"], "waiting")

    def test_the_new_head_of_a_repair_does_not_ask_pipeline_head(self):
        self.start(checks=self.failed())
        self.write("src/a.py", "A = 3\n")
        self.agent_done()
        self.start(checks=self.failed())
        self.answer("pipeline-push", 1)
        self.assertEqual(self.start()["action"], "done")

    def test_keep_it_leaves_the_commit_here(self):
        self.start(checks=self.failed())
        self.write("src/a.py", "A = 3\n")
        self.agent_done()
        self.start(checks=self.failed())
        line = self.answer("pipeline-push", 2)
        self.assertIn("stays on this computer", line)
        self.assertNotEqual(git(self.root, "rev-parse", "origin/" + BRANCH), self.head())
        self.assertEqual(self.data()["log"][-1]["answer"], "keep")

    def test_a_file_outside_the_scope_is_not_committed(self):
        self.start(checks=self.failed())
        self.write("src/a.py", "A = 3\n")
        self.write("README.md", "changed\n")
        self.agent_done()
        before = self.head()
        action = self.start(checks=self.failed())
        self.assertEqual(action["action"], "done")
        self.assertIn("README.md is outside the scope of a repair", action["show"])
        self.assertIn("Temper did not commit the change", action["show"])
        self.assertEqual(self.head(), before)

    def test_an_agent_that_changed_no_file_needs_the_person(self):
        self.start(checks=self.failed())
        self.agent_done()
        action = self.start(checks=self.failed())
        self.assertIn("The fix agent changed no file", action["show"])
        self.assertEqual(self.data()["state"], "needs-human")

    def test_a_command_that_still_fails_is_not_committed(self):
        self.start(checks=self.failed())
        self.write("src/a.py", "A = 4\n")
        self.agent_done()
        action = self.start(checks=self.failed())
        self.assertIn("still fails", action["show"])
        self.assertEqual(git(self.root, "log", "-1", "--format=%s"), "config")

    def test_the_cli_routes_agent_done_with_no_run_to_the_repair(self):
        from temper_lib import cli
        self.start(checks=self.failed())
        with mock.patch("temper_lib.repo.find_root", return_value=self.root), \
                mock.patch("temper_lib.repo.current_branch", return_value=BRANCH), \
                mock.patch("builtins.print") as shown:
            self.assertEqual(cli.cmd_agent_done(["fix"]), 0)
        shown.assert_called_with("Temper: the CLI checks the repair now.")
        self.assertEqual(self.data()["repair"]["step"], "after")

    def test_a_commit_of_the_fix_agent_needs_the_person(self):
        self.start(checks=self.failed())
        self.write("src/a.py", "A = 3\n")
        git(self.root, "commit", "-q", "-am", "by the agent")
        self.agent_done()
        action = self.start(checks=self.failed())
        self.assertIn("The fix agent made a commit", action["show"])

    def test_agent_done_with_no_repair_stops(self):
        with mock.patch("temper_lib.repo.current_branch", return_value=BRANCH):
            with self.assertRaises(Exception):
                pipeline.agent_done(self.root, "fix")


class Thread(Repo):
    def setUp(self):
        super().setUp()
        self.config(test="true")
        self.closed = mock.patch("temper_lib.host.resolve_thread", return_value=(True, "ok"))
        self.resolve = self.closed.start()
        self.addCleanup(self.closed.stop)

    def thread(self, **more):
        t = {"id": "TH1", "resolved": False, "author": "review-bot", "bot": True, "path": "src/a.py",
             "body": "A must be 3 here, not 2."}
        t.update(more)
        return [t]

    def task(self, phase, command):
        with mock.patch("temper_lib.repo.current_branch", return_value=BRANCH), mock.patch("builtins.print"):
            return pipeline.task(self.root, phase, "P1", command)

    def test_a_bot_thread_on_a_file_of_the_scope_starts_the_fix_agent_with_its_text(self):
        action = self.start(threads=self.thread())
        self.assertEqual((action["action"], action["agent"]["name"]), ("agent", "fix"))
        prompt = action["agent"]["prompt"]
        self.assertIn("A review bot (review-bot) wrote a thread on src/a.py", prompt)
        self.assertIn("A must be 3 here, not 2.", prompt)
        self.assertIn("task red P1", prompt)
        self.assertNotIn("A must be 3", json.dumps(self.direct.call_args[0][2]))  # no text in an event

    def test_a_proved_thread_is_committed_pushed_and_closed(self):
        self.start(threads=self.thread())
        self.write("tests/test_a.py", "assert open('src/a.py').read() == 'A = 3\\n'\n")
        self.assertEqual(self.task("red", "python3 tests/test_a.py"), 0)  # 0: the test fails, as it must
        self.write("src/a.py", "A = 3\n")
        self.assertEqual(self.task("green", "python3 tests/test_a.py"), 0)
        self.agent_done()
        action = self.start(threads=self.thread())
        self.assertEqual(action["ask"]["id"], "pipeline-push")
        self.assertEqual(git(self.root, "log", "-1", "--format=%s"), "fix(ABC-7): pipeline thread")
        self.resolve.assert_not_called()  # not before the push
        line = self.answer("pipeline-push", 1)
        self.assertIn("Temper closed the thread of the bot.", line)
        self.resolve.assert_called_once_with(self.root, "gh", 7, "TH1")
        self.assertEqual(self.data()["log"][-2]["closed"], "TH1")

    def test_keep_it_does_not_close_the_thread(self):
        self.start(threads=self.thread())
        self.write("tests/test_a.py", "assert open('src/a.py').read() == 'A = 3\\n'\n")
        self.task("red", "python3 tests/test_a.py")
        self.write("src/a.py", "A = 3\n")
        self.task("green", "python3 tests/test_a.py")
        self.agent_done()
        self.start(threads=self.thread())
        self.answer("pipeline-push", 2)
        self.resolve.assert_not_called()

    def test_with_no_proof_the_thread_stays_open_and_nothing_is_committed(self):
        self.start(threads=self.thread())
        self.write("src/a.py", "A = 3\n")
        self.agent_done()
        action = self.start(threads=self.thread())
        self.assertIn("No test proved the thread of review-bot on src/a.py", action["show"])
        self.assertEqual(git(self.root, "log", "-1", "--format=%s"), "config")
        self.resolve.assert_not_called()

    def test_a_red_that_passes_is_refused(self):
        self.start(threads=self.thread())
        self.assertEqual(self.task("red", "true"), 1)

    def test_green_needs_a_red_with_the_same_command(self):
        self.start(threads=self.thread())
        self.assertEqual(self.task("green", "true"), 1)

    def test_a_thread_of_a_person_is_never_repaired_or_closed(self):
        action = self.start(threads=self.thread(author="ann", bot=False))
        self.assertEqual(action["action"], "done")
        self.assertIn("Answer the 1 open threads of a person", action["show"])
        self.assertEqual(self.data()["attempts"], {})

    def test_a_name_of_pipeline_bot_authors_is_a_bot(self):
        with open(os.path.join(self.root, ".claude", "temper.config.yaml"), "a") as f:
            f.write("pipeline.bot-authors: [helper]\n")
        git(self.root, "commit", "-q", "-am", "bots")
        action = self.start(threads=self.thread(author="helper", bot=False))
        self.assertEqual(action["action"], "agent")

    def test_a_bot_thread_outside_the_scope_needs_the_person(self):
        action = self.start(threads=self.thread(path="README.md"))
        self.assertEqual(action["action"], "done")
        self.assertIn("outside the scope of a repair", action["show"])
        self.assertEqual(self.data()["attempts"], {})


class Close(unittest.TestCase):
    def test_the_close_of_a_thread_with_gh_and_glab(self):
        from temper_lib import host
        with mock.patch.object(host, "_run", return_value=(0, "ok")) as run:
            self.assertEqual(host.resolve_thread("/r", "gh", 7, "TH1"), (True, "ok"))
            args = run.call_args[0][1]
            self.assertEqual(args[:3], ["gh", "api", "graphql"])
            self.assertIn("resolveReviewThread", args[4])
            self.assertEqual(args[-1], "id=TH1")
            host.resolve_thread("/r", "glab", 9, "d1")
            self.assertEqual(run.call_args[0][1], ["glab", "api", "--method", "PUT",
                                                   "projects/:id/merge_requests/9/discussions/d1?resolved=true"])


class Bound(Repo):
    def setUp(self):
        super().setUp()
        self.config(test="false")

    def test_two_attempts_of_one_signature_reach_the_bound_and_ask_to_reset(self):
        self.start(checks=self.failed())
        self.agent_done()
        self.start(checks=self.failed())
        self.start(checks=self.failed())
        self.agent_done()
        self.start(checks=self.failed())
        action = self.start(checks=self.failed())
        self.assertEqual((action["action"], action["ask"]["id"]), ("ask", "pipeline-reset"))
        self.assertIn("State     bound-reached", action["show"])
        self.assertIn("Attempt 1, check, test:exit 1: the fix agent changed no file", action["show"])
        self.assertEqual([o["label"] for o in action["ask"]["options"]], ["Reset the counters", "Stop"])
        self.answer("pipeline-reset", 1)
        self.assertEqual(self.data()["attempts"], {})
        self.assertTrue(pipeline.pending(self.root))
        self.assertEqual(self.data()["log"][-1]["answer"], "reset")

    def test_a_ready_request_is_ready_after_many_attempts(self):
        self.config(test="true")
        data = self.data()
        data["attempts"] = {"test:exit 1": 2, "lint:exit 1": 2}
        pipeline.save(self.root, BRANCH, data)
        self.start()
        self.assertEqual(self.data()["state"], "ready")

    def test_a_new_start_does_not_reset_the_counters(self):
        self.start(checks=self.failed())
        self.agent_done()
        self.start(checks=self.failed())
        self.start(checks=self.failed())
        self.assertEqual(sum(self.data()["attempts"].values()), 2)


class Format(Repo):
    def test_the_format_command_repairs_with_no_agent(self):
        self.config(test="true", format="printf 'A = 2  # formatted\\n' > src/a.py")
        action = self.start(checks=self.failed())
        self.assertEqual((action["action"], action["ask"]["id"]), ("ask", "pipeline-push"))
        self.assertEqual(git(self.root, "log", "-1", "--format=%s"), "fix(ABC-7): pipeline format")

    def test_a_format_command_that_fails_and_changes_files_is_not_committed(self):
        self.config(test="true", format="echo x >> src/a.py; false")
        action = self.start(checks=self.failed())
        self.assertEqual(action["action"], "done")
        self.assertIn("The format command failed", action["show"])
        self.assertEqual(git(self.root, "log", "-1", "--format=%s"), "config")

    def test_a_format_command_that_changes_nothing_is_no_repair(self):
        self.config(test="true", format="true")
        action = self.start(checks=self.failed())
        self.assertEqual(action["action"], "done")
        self.assertEqual(self.data()["attempts"], {})


class Base(Repo):
    def advance_main(self, rel, text):
        git(self.root, "checkout", "-q", "main")
        self.write(rel, text)
        git(self.root, "add", rel)
        git(self.root, "commit", "-q", "-m", "main moves")
        git(self.root, "push", "-q", "origin", "main")
        git(self.root, "checkout", "-q", BRANCH)

    def test_an_update_from_the_base_with_no_conflict_is_a_merge(self):
        self.config(test="true")
        self.advance_main("src/b.py", "B = 1\n")
        action = self.start(update=True)
        self.assertEqual((action["action"], action["ask"]["id"]), ("ask", "pipeline-push"))
        self.assertEqual(git(self.root, "log", "-1", "--format=%s"), "fix(ABC-7): pipeline update from main")
        self.assertEqual(len(git(self.root, "log", "-1", "--format=%P").split()), 2)

    def test_a_conflict_undoes_the_merge_and_needs_the_person(self):
        self.config(test="true")
        before = self.head()
        self.advance_main("src/a.py", "A = 9\n")
        action = self.start(update=True)
        self.assertEqual(action["action"], "done")
        self.assertIn("Temper tried to merge main with no conflict, and git stopped", action["show"])
        self.assertEqual(self.head(), before)
        self.assertEqual(git(self.root, "status", "--porcelain", "--untracked-files=no"), "")


if __name__ == "__main__":
    unittest.main()
