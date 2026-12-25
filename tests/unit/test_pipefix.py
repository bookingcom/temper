"""pipefix.py: item 10 and the one repair of each start of the Pipeline stage (SPEC 20.5), in a real git repository
with an origin. The host is a fake: hostread.facts gives the facts of the request."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from clihelp import ROOT

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import hostread, pipefix, pipeline, ready, store  # noqa: E402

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

    def test_a_changed_check_command_runs_again_on_the_same_head(self):
        """The rows of item 10 are kept for the head and its commands: a new command runs, an old row does not."""
        self.write(".claude/temper.config.yaml", "check.commands:\n  test: echo one >> .temper/count\n")
        self.start()
        self.write(".claude/temper.config.yaml", "check.commands:\n  test: echo two >> .temper/count\n")
        self.start()
        with open(os.path.join(self.root, ".temper", "count")) as f:
            self.assertEqual(f.read().split(), ["one", "two"])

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
        self.assertEqual(action["ask"]["id"], "pipeline-gate")  # the forward option: is it the job of a quality gate
        self.assertIn("A check fails on the host and each check command passes on this computer", action["show"])
        self.assertIn("tests stays failed", self.answer("pipeline-gate", 3))
        action = self.start(checks=self.failed())  # Leave it: asked one time, the reason is in the report
        self.assertEqual(action["action"], "done")
        self.assertIn("you left tests", self.data()["items"]["3"][1])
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

    def test_the_prompt_of_the_fix_agent_names_the_project_instructions(self):
        """As the agents of a run: the fix agent reads PRODUCT.md and the other project instructions."""
        self.write("PRODUCT.md", "# Product\n")
        git(self.root, "add", "PRODUCT.md")
        git(self.root, "commit", "-q", "-m", "product")
        git(self.root, "push", "-q")
        prompt = self.start(checks=self.failed())["agent"]["prompt"]
        self.assertIn("The project instructions: PRODUCT.md. Read each one whole", prompt)

    def test_a_proved_repair_is_one_commit_and_asks_to_push(self):
        self.start(checks=self.failed())
        self.write("src/a.py", "A = 3\n")
        self.agent_done()
        self.assertTrue(pipeline.pending(self.root))
        action = self.start(checks=self.failed())
        self.assertEqual((action["action"], action["ask"]["id"]), ("ask", "pipeline-push"))
        self.assertEqual([o["label"] for o in action["ask"]["options"]],
                         ["Push the repair", "Keep it on this computer", "Stop"])
        self.assertEqual(git(self.root, "log", "-1", "--format=%s"), "fix(ABC-7): repair of the failed test check")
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
        act = self.start()  # the loop: no pipeline-head, and Temper waits for CI of the new head with no question
        self.assertEqual(act["action"], "show")
        self.assertNotIn("ask", act)
        self.assertIn("since", self.data()["watch"])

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

    def test_an_agent_that_changes_the_config_is_not_committed(self):
        """The config holds the commands of the checks: a repair that changes it would judge itself."""
        self.start(checks=self.failed())
        self.write("src/a.py", "A = 3\n")
        self.write(".claude/temper.config.yaml", "check.commands:\n  test: true\n")
        self.agent_done()
        before = self.head()
        action = self.start(checks=self.failed())
        self.assertIn("The fix agent changed .claude/temper.config.yaml", action["show"])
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
        self.assertEqual(git(self.root, "log", "-1", "--format=%s"), "fix(ABC-7): answer the review thread on src/a.py")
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

    def test_the_prompt_shows_the_test_commands_of_the_plan(self):
        """A real run (2026-12-22): the fix agent wrote mvn -pl api test with no -am, and the build of the module
        failed. The task test commands of the plan of the run show the form that works."""
        forms = ["mvn -q -pl api -am test -Dtest=ATest", "mvn -q -pl api -am test -Dtest=BTest"]
        with mock.patch.object(pipefix, "plan_test_commands", return_value=forms):
            prompt = self.start(threads=self.thread())["agent"]["prompt"]
        self.assertIn("Write the command of your one test in the form of the test commands of the tasks of the plan "
                      "of the run: mvn -q -pl api -am test -Dtest=ATest; mvn -q -pl api -am test -Dtest=BTest.",
                      " ".join(prompt.split()))

    def test_plan_test_commands_reads_the_tasks_of_the_plan(self):
        from temper_lib import store
        self.write(os.path.relpath(os.path.join(store.spec_dir(self.root, "s"), "plan.md"), self.root), "x")
        found = {"groups": [{"tasks": [{"test": "a"}, {"test": "a"}, {"test": "by hand"}, {"test": "b"}]}]}
        with mock.patch.object(pipefix.plan, "parse", return_value=found):
            self.assertEqual(pipefix.plan_test_commands(self.root, "s"), ["a", "b"])
        self.assertEqual(pipefix.plan_test_commands(self.root, None), [])

    def test_a_red_whose_reports_show_no_failed_test_is_refused(self):
        """A real run (2026-12-22): the red command of the fix agent failed in the build (a module was not found),
        and no test ran. Temper took it as a red. The rule of Build applies: it is not a red."""
        self.start(threads=self.thread())
        xml = '<testsuite><testcase classname="a" name="b"/></testsuite>'
        self.assertEqual(self.task("red", "echo '%s' > r.xml; exit 1 # --outputFile=r.xml" % xml), 1)

    def test_green_needs_a_red_with_the_same_command(self):
        self.start(threads=self.thread())
        self.assertEqual(self.task("green", "true"), 1)

    def test_a_thread_of_a_person_is_never_repaired_or_closed(self):
        from test_pipeline import known
        known(self.root, people=["ann"])
        action = self.start(threads=self.thread(author="ann", bot=False))
        self.assertEqual((action["action"], action["ask"]["id"]), ("ask", "pipeline-thread"))  # a proposal, if asked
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


class AnswerStageEnd(Repo):
    """The stage_end of an answer carries the fields of the stage_end of a start (review, 2026-12-22)."""

    thread, task = Thread.thread, Thread.task

    def setUp(self):
        super().setUp()
        self.config(test="true")

    def end(self):
        return [e[2] for e in self.direct.call_args[0][2] if e[0] == "stage_end"][-1]

    def test_the_stage_end_of_an_answer_has_each_field(self):
        keys = {"pipeline_state", "request", "head_sha", "source_sha", "pipeline_id", "status"}
        self.start(pipeline=55)
        self.assertEqual(set(self.end()), keys)
        self.start(draft=True, pipeline=55)
        self.answer("pipeline-ready", 2)
        self.assertEqual(set(self.end()), keys)
        self.assertEqual((self.end()["pipeline_id"], self.end()["status"]), (55, "unknown"))
        self.start(threads=self.thread(), pipeline=55)
        self.write("tests/test_a.py", "assert open('src/a.py').read() == 'A = 3\\n'\n")
        self.task("red", "python3 tests/test_a.py")
        self.write("src/a.py", "A = 3\n")
        self.task("green", "python3 tests/test_a.py")
        self.agent_done()
        self.start(threads=self.thread(), pipeline=55)
        self.answer("pipeline-push", 2)
        self.assertEqual(set(self.end()), keys)
        self.assertEqual(self.end()["pipeline_id"], 55)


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


class Ready(Repo):
    """SPEC 20.6: the overview of a review bot, and the question pipeline-ready."""

    def setUp(self):
        super().setUp()
        self.config(test="true")
        self.overview = [{"id": "C9", "author": "review-bot", "bot": True, "at": 200,
                          "body": "Two concerns. Rename A in src/a.py to LIMIT."}]

    def overview_file(self, concerns):
        path = os.path.join(self.root, ".temper", "pipeline", BRANCH + ".overview.json")
        with open(path, "w") as f:
            json.dump({"overviews": [{"author": "review-bot", "comment": "C9", "concerns": concerns}]}, f)

    def review_done(self):
        with mock.patch("temper_lib.repo.current_branch", return_value=BRANCH):
            return pipeline.agent_done(self.root, "review")

    def test_a_new_overview_goes_to_the_review_agent_first(self):
        action = self.start(draft=True, comments=self.overview)
        self.assertEqual((action["action"], action["agent"]["name"]), ("agent", "review"))
        self.assertIn("Rename A in src/a.py to LIMIT.", action["agent"]["prompt"])
        self.assertIn(".temper/pipeline/%s.overview.json" % BRANCH, action["agent"]["prompt"])

    def test_after_the_overview_a_draft_asks_pipeline_ready_with_the_concerns(self):
        self.start(draft=True, comments=self.overview)
        self.overview_file([{"text": "The name A is not clear", "file": None, "change": None}])
        self.review_done()
        self.assertTrue(pipeline.pending(self.root))
        action = self.start(draft=True, comments=self.overview)
        self.assertEqual((action["action"], action["ask"]["id"]), ("ask", "pipeline-ready"))
        self.assertIn("1. The name A is not clear", action["ask"]["question"])
        self.assertEqual([o["label"] for o in action["ask"]["options"]],
                         ["Mark the request ready for review", "Keep the draft", "Stop"])
        self.assertEqual(self.start(draft=True, comments=self.overview)["action"], "ask")  # read one time only

    def test_mark_marks_it_and_reads_the_draft_back(self):
        self.start(draft=True)
        with mock.patch("temper_lib.host.mark_ready", return_value=(True, "ok")) as mark, \
                mock.patch.object(hostread, "facts", return_value=self.facts(draft=False)):
            line = self.answer("pipeline-ready", 1)
        mark.assert_called_once_with(self.root, "gh", 7)
        self.assertIn("The request is ready for review. Temper does not merge it.", line)
        self.assertEqual((self.data()["state"], self.data()["items"]["2"][0]), ("ready", ready.PASS))

    def test_a_mark_that_the_host_does_not_show_needs_the_person(self):
        self.start(draft=True)
        with mock.patch("temper_lib.host.mark_ready", return_value=(True, "ok")), \
                mock.patch.object(hostread, "facts", return_value=self.facts(draft=True)):
            line = self.answer("pipeline-ready", 1)
        self.assertIn("the host still says draft", line)
        self.assertEqual(self.data()["state"], "needs-human")

    def test_keep_the_draft(self):
        self.start(draft=True)
        with mock.patch("temper_lib.host.mark_ready") as mark:
            line = self.answer("pipeline-ready", 2)
        mark.assert_not_called()
        self.assertIn("stays a draft", line)

    def test_a_request_that_is_not_a_draft_is_ready_with_no_question(self):
        action = self.start()
        self.assertEqual(action["action"], "done")
        self.assertIn("State     ready", action["show"])

    def test_a_concern_with_a_file_and_a_change_is_a_repair_of_the_fix_agent_one_time(self):
        self.start(draft=True, comments=self.overview)
        self.overview_file([{"text": "Rename A", "file": "src/a.py", "change": "A to LIMIT"}])
        self.review_done()
        action = self.start(draft=True, comments=self.overview)
        self.assertEqual((action["action"], action["agent"]["name"]), ("agent", "fix"))
        self.assertIn("Rename A\nThe change: A to LIMIT", action["agent"]["prompt"])
        self.assertEqual(self.data()["tried"], ["overview:review-bot:1"])
        self.agent_done()
        self.start(draft=True, comments=self.overview)  # no file changed: needs-human
        action = self.start(draft=True, comments=self.overview)
        self.assertEqual(action["ask"]["id"], "pipeline-ready")
        self.assertIn("Temper tried a repair", action["ask"]["question"])

    def test_an_overview_file_that_is_not_valid_is_a_note(self):
        self.start(draft=True, comments=self.overview)
        self.review_done()
        action = self.start(draft=True, comments=self.overview)
        self.assertIn("Note: the review agent wrote no valid", action["show"])
        self.assertIn("Temper could not read it", action["ask"]["question"])


class Mark(unittest.TestCase):
    def test_the_mark_ready_with_gh_and_glab(self):
        from temper_lib import host
        with mock.patch.object(host, "_run", return_value=(0, "ok")) as run:
            host.mark_ready("/r", "gh", 7)
            self.assertEqual(run.call_args[0][1], ["gh", "pr", "ready", "7"])
            host.mark_ready("/r", "glab", 9)
            self.assertEqual(run.call_args[0][1], ["glab", "mr", "update", "9", "--ready"])


class WithRun(Repo):
    """Items 7 and 9 with a run of Temper, from run.json (SPEC 20.2), and the section Pipeline of report.md."""

    def setUp(self):
        super().setUp()
        self.config(test="true")
        self.write("src/a.py", "A = 5\n")
        git(self.root, "commit", "-q", "-am", "feat(ABC-7): limit\n\nMade-with: Temper 0.2.0\nTemper-Run: t-00001234")
        git(self.root, "push", "-q")
        spec = os.path.join(self.root, ".temper", "specs", "cart-limit")
        os.makedirs(spec)
        self.spec = spec
        with open(os.path.join(spec, "report.md"), "w") as f:
            f.write("# Temper report: cart-limit\n\n- Run: t-00001234\n")
        with open(os.path.join(spec, "plan.md"), "w") as f:
            f.write("# Plan\n")

    def record(self, blocking=()):
        with open(os.path.join(self.spec, "run.json"), "w") as f:
            json.dump({"format": 1, "run_id": "t-00001234", "slug": "cart-limit", "route": "feature",
                       "blocking": list(blocking), "summary": ["Limit the cart to 10 items."]}, f)

    def items(self, back):
        with mock.patch("temper_lib.host.read_back", return_value=back):
            self.start()
        return self.data()["items"]

    def test_with_run_json_items_7_and_9_pass(self):
        self.record()
        items = self.items("## Summary\n\nLimit the cart to 10 items.\n\nformat=1 run=t-00001234")
        self.assertEqual((items["7"][0], items["9"][0]), (ready.PASS, ready.PASS))

    def test_an_open_blocking_finding_fails_item_7(self):
        self.record(blocking=[3])
        self.assertEqual(self.items("Limit the cart to 10 items. run=t-00001234")["7"],
                         [ready.FAIL, "open blocking findings of the run: #3"])

    def test_a_description_with_no_run_id_fails_item_9(self):
        self.record()
        self.assertEqual(self.items("Limit the cart to 10 items.")["9"],
                         [ready.FAIL, "the description does not hold the run id t-00001234"])

    def test_a_description_that_a_person_or_a_template_changed_passes_with_the_run_id(self):
        """The summary lines are text that a template or a person can change: only the mark of Temper counts."""
        self.record()
        self.assertEqual(self.items("## What\n\nThe cart takes at most 10 items now.\n\n<!-- temper format=1 "
                                    "run=t-00001234 -->")["9"], [ready.PASS, "the run id"])

    def test_a_description_that_cannot_be_read_is_not_measured(self):
        self.record()
        self.assertEqual(self.items(None)["9"][0], ready.NOT_MEASURED)

    def test_a_run_with_no_run_json_does_not_block(self):
        items = self.items("x")
        self.assertEqual(items["7"][0], ready.NOT_APPLICABLE)
        self.assertIn("writes no run.json", items["7"][1])

    def test_the_section_pipeline_is_the_last_section_of_report_md_and_a_new_start_replaces_it(self):
        self.record()
        self.items("Limit the cart to 10 items. run=t-00001234")
        self.items("Limit the cart to 10 items. run=t-00001234")
        with open(os.path.join(self.spec, "report.md")) as f:
            text = f.read()
        self.assertTrue(text.startswith("# Temper report: cart-limit"))
        self.assertEqual(text.count("## Pipeline"), 1)
        self.assertIn("- Item 7, ", text)


class NoRunReport(Repo):
    def test_with_no_run_the_section_is_in_the_pipeline_folder(self):
        self.config(test="true")
        self.start()
        with open(os.path.join(self.root, ".temper", "pipeline", BRANCH + ".md")) as f:
            text = f.read()
        self.assertIn("## Pipeline", text)
        self.assertIn("- State: ready", text)


class RunRecord(unittest.TestCase):
    def test_finish_writes_the_open_blocking_findings_and_the_summary(self):
        from temper_lib import finish
        root = tempfile.mkdtemp()
        spec = os.path.join(root, ".temper", "specs", "s")
        os.makedirs(spec)
        with open(os.path.join(spec, "intent.md"), "w") as f:
            f.write("# Intent\n\n## Summary\n\nLimit the cart.\n\n## Criteria\n\n- AC1 x\n")
        state = {"slug": "s", "route": "feature", "run_id": "t-1", "stage": "finish", "findings": [
            {"number": 3, "status": "open", "source": "review", "level": "high"},
            {"number": 4, "status": "repaired", "source": "review", "level": "high"},
            {"number": 5, "status": "open", "source": "review", "level": "low"}]}
        record = finish.run_record(root, state)
        self.assertEqual((record["run_id"], record["blocking"], record["summary"]), ("t-1", [3], ["Limit the cart."]))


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
        self.assertIn("Temper tried test:exit 1 2 times", action["show"])
        self.assertNotIn("Attempt 1,", action["show"])  # the screen is short: each attempt is in the report
        with open(os.path.join(self.root, ".temper", "pipeline", BRANCH + ".md"), encoding="utf-8") as f:
            self.assertIn("attempt 1, check, test:exit 1: the fix agent changed no file", f.read())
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
        self.assertEqual(git(self.root, "log", "-1", "--format=%s"), "style(ABC-7): the format command of the project")

    def test_a_format_command_that_fails_and_changes_files_is_not_committed(self):
        self.config(test="true", format="echo x >> src/a.py; false")
        action = self.start(checks=self.failed())
        self.assertEqual(action["action"], "done")
        self.assertIn("The format command failed", action["show"])
        self.assertEqual(git(self.root, "log", "-1", "--format=%s"), "config")

    def test_a_format_command_that_changes_nothing_is_no_repair(self):
        self.config(test="true", format="true")
        action = self.start(checks=self.failed())
        self.assertEqual(action["ask"]["id"], "pipeline-gate")  # no repair: the failed job can be a quality gate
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
        self.assertEqual(git(self.root, "log", "-1", "--format=%s"), "chore(ABC-7): merge main into the branch")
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


class Watch(Repo):
    """The wait for CI after Finish and push (P12). The owner (2026-12-22): Finish and /temper:temper pipeline bring
    the same outcome, so the next start waits for CI with no question; Esc stops it. Then the list of ready."""

    def setUp(self):
        super().setUp()
        self.config(test="true")
        pipeline.offer(self.root, BRANCH)

    def answer(self, number):
        with mock.patch("temper_lib.repo.current_branch", return_value=BRANCH):
            return pipeline.answer(self.root, pipeline.WATCH_ID, number)

    def test_the_offer_waits_for_ci_with_no_question(self):
        act = self.start()
        self.assertEqual(act["action"], "show")
        self.assertNotIn("ask", act)
        self.assertIn("Temper waits for CI of the request", act["show"])
        self.assertIn("Esc", act["show"])
        self.assertIn("since", self.data()["watch"])
        self.assertNotIn("watch_offer", self.data())
        with mock.patch("temper_lib.repo.current_branch", return_value=BRANCH):
            self.assertTrue(pipeline.pending(self.root))

    def test_the_wait_sends_stage_start_once(self):
        with mock.patch("temper_lib.events.direct", return_value=None) as direct:
            self.start()
        sent = [e for call in direct.call_args_list for e, _, _ in call[0][2]]
        self.assertEqual(sent, ["stage_start"])
        self.assertTrue(self.data()["continue"])  # the start after the wait sends no second stage_start

    def test_end_here_of_an_old_question_waits_for_nothing(self):
        data = self.data()
        data.pop("watch_offer")
        data["asked"] = pipeline.WATCH_ID  # a state file of a version that asked
        pipeline.save(self.root, BRANCH, data)
        self.assertIn("/temper:temper pipeline", self.answer(2))
        self.assertNotIn("watch", self.data())
        self.assertNotIn("watch_offer", self.data())

    def test_wait_reads_ci_until_it_ends_then_gives_the_list(self):
        self.start()
        self.assertIn("since", self.data()["watch"])
        running = self.facts(checks=[{"name": "tests", "state": hostread.PENDING}])
        reads = iter([running, running, self.facts()])
        now = [self.data()["watch"]["since"]]
        sleep = lambda s: now.__setitem__(0, now[0] + s)
        with mock.patch.object(hostread, "facts", side_effect=lambda root, branch: next(reads)):
            self.assertIsNone(pipeline.watch(self.root, BRANCH, self.data(), clock=lambda: now[0], sleep=sleep))
        self.assertNotIn("watch", self.data())
        act = self.start()
        self.assertIn("Pipeline", act["show"] or act.get("ask", {}).get("question", ""))

    def test_the_wait_after_a_push_counts_an_older_head_of_the_host_as_running(self):
        """The host shows the head before the push for a while: its checks that passed are not the checks of the
        push."""
        self.start()
        self.assertEqual(self.data()["watch"]["head"], self.head())
        old = self.facts(head="b" * 40)
        reads = iter([old, old, self.facts()])
        now = [self.data()["watch"]["since"]]
        with mock.patch.object(hostread, "facts", side_effect=lambda root, branch: next(reads)):
            self.assertIsNone(pipeline.watch(self.root, BRANCH, self.data(), clock=lambda: now[0],
                                             sleep=lambda s: now.__setitem__(0, now[0] + s)))
        self.assertRaises(StopIteration, next, reads)  # the two reads of the old head did not end the wait

    def test_one_call_ends_before_the_timeout_and_the_loop_reads_again(self):
        self.start()
        running = self.facts(checks=[{"name": "tests", "state": hostread.PENDING}])
        now = [self.data()["watch"]["since"]]
        with mock.patch.object(hostread, "facts", return_value=running):
            act = pipeline.watch(self.root, BRANCH, self.data(), clock=lambda: now[0],
                                 sleep=lambda s: now.__setitem__(0, now[0] + s))
        self.assertEqual(act["action"], "show")
        self.assertIn("tests", act["show"])
        self.assertLessEqual(now[0] - self.data()["watch"]["since"], pipeline.WATCH_CALL)
        self.assertIn("watch", self.data())

    def test_the_wait_stops_after_the_total(self):
        self.start()
        data = self.data()
        data["watch"]["since"] -= pipeline.WATCH_TOTAL
        running = self.facts(checks=[{"name": "tests", "state": hostread.PENDING}])
        with mock.patch.object(hostread, "facts", return_value=running):
            act = pipeline.watch(self.root, BRANCH, data, sleep=lambda s: None)
        self.assertEqual(act["action"], "done")
        self.assertNotIn("watch", self.data())

    def test_the_end_of_a_run_after_a_push_makes_the_offer(self):
        from temper_lib import flow
        pipeline.save(self.root, BRANCH, {})
        with mock.patch("temper_lib.store.end_run"):
            act = flow.next_action(self.root, {"step": "end", "stage": "finish", "end_text": "done",
                                               "watch_offer": True, "branch": BRANCH, "slug": "s"})
            plain = flow.next_action(self.root, {"step": "end", "stage": "finish", "end_text": "done",
                                                 "watch_offer": False, "branch": BRANCH, "slug": "s"})
        self.assertEqual((act["action"], plain["action"]), ("show", "done"))
        self.assertTrue(self.data()["watch_offer"])

    def test_a_new_head_with_no_check_yet_waits_a_short_time(self):
        self.assertTrue(pipeline._running(self.facts(checks=[]), 10))
        self.assertFalse(pipeline._running(self.facts(checks=[]), pipeline.WATCH_SETTLE))
        self.assertIsNone(pipeline._running(None, 10))

    def test_a_new_head_gets_five_minutes_for_its_first_check(self):
        self.assertEqual(pipeline.WATCH_SETTLE, 300)
        self.assertTrue(pipeline._running(self.facts(checks=[]), 299))

    def test_a_failed_read_of_the_host_does_not_end_the_wait(self):
        self.start()
        reads = iter([self.facts(checks=[{"name": "tests", "state": hostread.PENDING}]), None, self.facts()])
        now = [self.data()["watch"]["since"]]
        with mock.patch.object(hostread, "facts", side_effect=lambda root, branch: next(reads)):
            self.assertIsNone(pipeline.watch(self.root, BRANCH, self.data(), clock=lambda: now[0],
                                             sleep=lambda s: now.__setitem__(0, now[0] + s)))
        self.assertRaises(StopIteration, next, reads)

    def test_a_host_that_never_answers_ends_the_wait_at_once(self):
        self.start()
        with mock.patch.object(hostread, "facts", return_value=None):
            self.assertIsNone(pipeline.watch(self.root, BRANCH, self.data(), sleep=lambda s: self.fail("waited")))

    def test_a_wait_with_no_start_time_does_not_crash(self):
        data = self.data()
        data["watch"] = {}
        pipeline.save(self.root, BRANCH, data)
        with mock.patch.object(hostread, "facts", return_value=self.facts()):
            self.assertIsNone(pipeline.watch(self.root, BRANCH, data, sleep=lambda s: None))


class Authors(Repo):
    """A real request (2026-12-21): a review bot that pipeline.bot-authors did not name counted as a person. An
    unknown author of an open thread gets the question pipeline-author first."""

    thread = Thread.thread

    def setUp(self):
        super().setUp()
        self.config(test="true")

    def answer(self, qid, number):
        with mock.patch("temper_lib.repo.current_branch", return_value=BRANCH):
            return pipeline.answer(self.root, qid, number)

    def test_an_unknown_author_asks_bot_or_person(self):
        action = self.start(threads=self.thread(author="svc.review", bot=False))
        self.assertEqual((action["action"], action["ask"]["id"]), ("ask", "pipeline-author"))
        self.assertIn("svc.review", action["ask"]["question"])
        self.assertIn("src/a.py", action["ask"]["question"])

    def test_a_bot_answer_makes_the_next_start_repair_it(self):
        self.start(threads=self.thread(author="svc.review", bot=False))
        self.assertIn("pipeline.bot-authors", self.answer("pipeline-author", 1))
        self.assertEqual(pipeline.authors(self.root)["bots"], ["svc.review"])
        self.assertEqual(self.start(threads=self.thread(author="svc.review", bot=False))["action"], "agent")

    def test_a_person_answer_is_asked_one_time(self):
        self.start(threads=self.thread(author="ann", bot=False))
        self.answer("pipeline-author", 2)
        action = self.start(threads=self.thread(author="ann", bot=False))
        self.assertEqual(action["ask"]["id"], "pipeline-thread")
        self.assertIn('ann (a person) on src/a.py: "A must be 3 here, not 2."', action["show"])


class Propose(Repo):
    """A thread that Temper cannot repair by rule: Temper reads first, says what is needed and why, and acts only
    after the yes of the person (the owner, 2026-12-21: "I don't know if a code needs to change or just a comment").
    Temper never closes the thread of a person."""

    thread = Thread.thread

    def setUp(self):
        super().setUp()
        self.config(test="true")
        from test_pipeline import known
        known(self.root, people=["ann"])
        self.threads = self.thread(author="ann", bot=False)

    def answer(self, qid, number):
        with mock.patch("temper_lib.repo.current_branch", return_value=BRANCH):
            return pipeline.answer(self.root, qid, number)

    def done(self, name):
        with mock.patch("temper_lib.repo.current_branch", return_value=BRANCH):
            return pipeline.agent_done(self.root, name)

    def propose(self, **fields):
        from temper_lib import pipepropose, store
        body = dict({"asks": "amend the decision record", "files": [], "change": "", "description": "",
                     "reply": "Done: the record says it now.", "why": "the code is the new decision"}, **fields)
        store.write_file(pipepropose.proposal_path(self.root, BRANCH), json.dumps(body))

    def to_proposal(self, **fields):
        """The thread question, Let Temper propose, the review agent, its file: the action of pipeline-proposal."""
        action = self.start(threads=self.threads)
        self.assertEqual([o["label"] for o in action["ask"]["options"]],
                         ["Let Temper propose an answer", "I answer it myself"])
        self.answer("pipeline-thread", 1)
        with mock.patch("temper_lib.host.read_back", return_value="The old description."):
            action = self.start(threads=self.threads)
        self.assertEqual(action["agent"]["name"], "review")
        self.assertIn("Change no file", action["agent"]["prompt"])
        self.assertIn("The old description.", action["agent"]["prompt"])
        self.propose(**fields)
        self.done("review")
        return self.start(threads=self.threads)

    def test_a_record_change_is_shown_then_done_then_described_and_replied_after_the_push(self):
        action = self.to_proposal(files=["docs/adr/0009.md"], change="add an amendment to decision 5",
                                  description="The new description.")
        self.assertEqual(action["ask"]["id"], "pipeline-proposal")
        self.assertEqual([o["label"] for o in action["ask"]["options"]], ["Do it", "Reply only", "I answer it myself"])
        self.assertIn("docs/adr/0009.md", action["ask"]["question"])
        self.assertIn("the code is the new decision", action["ask"]["question"])
        self.answer("pipeline-proposal", 1)
        action = self.start(threads=self.threads)
        self.assertEqual(action["agent"]["name"], "fix")
        self.assertIn("docs/adr/0009.md", action["agent"]["prompt"])
        self.write("docs/adr/0009.md", "Amendment.\n")
        self.done("fix")
        before = self.head()
        action = self.start(threads=self.threads)
        self.assertEqual(action["ask"]["id"], "pipeline-push")
        self.assertNotEqual(self.head(), before)
        self.assertIsNone(self.data()["repair"]["thread"])  # a push never closes the thread of a person
        log = git(self.root, "log", "-1", "--format=%B")
        self.assertTrue(log.startswith("docs(ABC-7): amend the decision record\n\nthe code is the new decision"), log)
        with mock.patch.object(pipefix, "push", return_value=("waiting", "pushed")), \
                mock.patch("temper_lib.host.describe", return_value=("description set", {})) as described, \
                mock.patch("temper_lib.host.reply_thread", return_value=(True, "ok")) as replied:
            line = self.answer("pipeline-push", 1)
        self.assertEqual(described.call_args[0][4], "The new description.")
        replied.assert_called_once_with(self.root, "gh", 7, "TH1", "Done: the record says it now.")
        self.assertIn("posted the reply", line)

    def test_a_reply_only_proposal_posts_after_the_yes(self):
        action = self.to_proposal()
        self.assertEqual([o["label"] for o in action["ask"]["options"]], ["Post the reply", "I answer it myself"])
        self.assertIn("a reply only", action["ask"]["question"])
        self.answer("pipeline-proposal", 1)
        with mock.patch("temper_lib.host.reply_thread", return_value=(True, "ok")) as replied:
            action = self.start(threads=self.threads)
        replied.assert_called_once()
        self.assertIn("posted the reply", action["show"])

    def test_a_file_that_the_proposal_does_not_list_is_not_committed(self):
        self.to_proposal(files=["docs/adr/0009.md"], change="x")
        self.answer("pipeline-proposal", 1)
        self.start(threads=self.threads)
        self.write("src/a.py", "A = 9\n")
        self.done("fix")
        before = self.head()
        action = self.start(threads=self.threads)
        self.assertIn("does not list: src/a.py", action["show"])
        self.assertEqual(self.head(), before)

    def test_a_bad_proposal_file_says_why(self):
        action = self.to_proposal(reply="")
        self.assertIn("the proposal has no reply", action["show"])

    def test_i_answer_it_myself_asks_no_more(self):
        self.start(threads=self.threads)
        self.answer("pipeline-thread", 2)
        action = self.start(threads=self.threads)
        self.assertEqual(action["action"], "done")
        self.assertIn("Answer the 1 open threads of a person", action["show"])

    def to_push(self, threads=None):
        """A proposal with a record change, done and committed: the action of pipeline-push."""
        self.threads = threads or self.threads
        if threads:
            self.assertEqual(self.start(threads=threads)["agent"]["name"], "fix")
            self.done("fix")
        self.to_proposal(files=["docs/adr/0009.md"], change="x", description="The new description.")
        self.answer("pipeline-proposal", 1)
        self.start(threads=self.threads)
        self.write("docs/adr/0009.md", "Amendment.\n")
        self.done("fix")
        action = self.start(threads=self.threads)
        self.assertEqual(action["ask"]["id"], "pipeline-push")
        self.assertIn("after_push", self.data())

    def test_keep_stop_or_a_failed_push_drop_the_reply_of_the_proposal(self):
        for number, push in ((2, None), (3, None), (1, ("needs-human", "The push failed: no."))):
            self.to_push()
            with mock.patch.object(pipefix, "push", return_value=push) as pushed, \
                    mock.patch("temper_lib.host.reply_thread") as replied:
                self.answer("pipeline-push", number)
            replied.assert_not_called()
            self.assertNotIn("after_push", self.data(), number)
            git(self.root, "reset", "-q", "--hard", "HEAD~1")
            data = self.data()
            data.pop("proposal", None)
            pipeline.save(self.root, BRANCH, data)
            self.threads = self.thread(id="TH%d" % number, author="ann", bot=False)

    def test_the_push_of_a_proposal_does_not_close_the_bot_thread(self):
        self.to_push(threads=self.thread())
        self.assertIsNone(self.data()["repair"]["thread"])
        with mock.patch("temper_lib.host.resolve_thread", return_value=(True, "ok")) as resolve, \
                mock.patch("temper_lib.repo.push", return_value=(True, "ok")), \
                mock.patch("temper_lib.host.describe", return_value=("description set", {})), \
                mock.patch("temper_lib.host.reply_thread", return_value=(True, "ok")):
            line = self.answer("pipeline-push", 1)
        resolve.assert_not_called()
        self.assertIn("The thread stays open", line)

    def test_a_bot_thread_that_the_repair_cannot_answer_gets_the_proposal(self):
        """A real request (2026-12-21): the thread of a bot asked to amend a decision record; the fix agent changed
        no file, and Temper stopped with no way forward. It now asks pipeline-thread at once."""
        bot = self.thread()
        self.assertEqual(self.start(threads=bot)["agent"]["name"], "fix")
        self.done("fix")
        action = self.start(threads=bot)
        self.assertEqual((action["action"], action["ask"]["id"]), ("ask", "pipeline-thread"))
        self.assertIn("a repair by rule cannot answer it", action["show"])


class Messages(unittest.TestCase):
    """A real request (2026-12-21): the commit "fix(ABC-7): answer the review thread on src/a.py" said nothing. Each commit of a repair
    says what changed in its subject and why in its body."""

    def test_a_failed_check(self):
        title, body = pipefix.subject("ABC-7", {"kind": "check", "check": "test", "signature": "test:exit 1"})
        self.assertEqual(title, "fix(ABC-7): repair of the failed test check")
        self.assertIn("test:exit 1", body)

    def test_the_format_command(self):
        title, _ = pipefix.subject("ABC-7", {"kind": "format", "check": "lint", "signature": "lint:exit 1"})
        self.assertEqual(title, "style(ABC-7): the format command of the project")

    def test_a_thread_of_a_bot(self):
        title, body = pipefix.subject("ABC-7", {"kind": "thread", "check": "thread", "signature": "x"},
                                      {"author": "scan", "path": "src/a.py", "line": 4, "body": "A must be 3."})
        self.assertEqual(title, "fix(ABC-7): answer the review thread on src/a.py:4")
        self.assertIn("The thread of scan: A must be 3.", body)

    def test_the_trailers_come_after_the_body(self):
        text = pipefix.message("fix(ABC-7): x", "t-1", "Why.")
        self.assertTrue(text.startswith("fix(ABC-7): x\n\nWhy.\n\nMade-with: Temper "))
        self.assertTrue(text.endswith("\nTemper-Run: t-1"))



class Handed(Repo):
    """A real request (2026-12-22): the fix agent could not answer a thread of a bot, the person had
    Temper post a reply, and the next start sent the same thread to the fix agent again. It reached the bound, and
    the bound stopped the repair of the 19 issues of the quality gate too."""

    thread = Thread.thread

    def setUp(self):
        super().setUp()
        self.config(test="true")

    def keep(self, **fields):
        data = self.data()
        data.update(fields)
        pipeline.save(self.root, BRANCH, data)

    def test_a_thread_that_the_person_took_does_not_go_to_the_fix_agent_again(self):
        self.keep(self_threads=["TH1"])
        action = self.start(threads=self.thread())
        self.assertNotEqual(action.get("action"), "agent")
        self.assertEqual(self.data().get("attempts") or {}, {})

    def test_a_thread_that_stopped_gets_the_proposal_and_not_the_fix_agent(self):
        self.keep(stopped_threads=["TH1"])
        action = self.start(threads=self.thread())
        self.assertEqual((action["action"], action["ask"]["id"]), ("ask", "pipeline-thread"))
        self.assertEqual(self.data().get("attempts") or {}, {})

    def test_a_thread_at_its_bound_does_not_stop_the_repair_of_another_thread(self):
        self.keep(attempts={"thread:TH1": 2})
        action = self.start(threads=self.thread() + self.thread(id="TH2", body="B is wrong."))
        self.assertEqual((action["action"], action["agent"]["name"]), ("agent", "fix"))
        self.assertIn("B is wrong.", action["agent"]["prompt"])
        self.assertEqual(self.data()["repair"]["row"]["id"], "TH2")

    def test_the_screen_says_working_while_an_agent_works(self):
        action = self.start(threads=self.thread())
        self.assertEqual(action["action"], "agent")
        self.assertIn("State     working", action["show"])
        self.assertIn("━━ Temper · Pipeline · working ━━", action["show"])


class Quality(Repo):
    """The issues of a failed quality gate are one repair of the fix agent, with no test that must fail first: a
    duplicated literal has no failing test. Each check command must pass after it, then one commit."""

    def setUp(self):
        super().setUp()
        self.config(test="true")
        self.write(".claude/temper.config.yaml", "check.commands:\n  test: \"true\"\n"
                   "pipeline.quality-gate: o:r\n")
        git(self.root, "commit", "-q", "-am", "gate")
        git(self.root, "push", "-q")
        data = self.data()
        data["quality"] = {"head": self.head(), "gate": "failed", "conditions": [
            {"metric": "new_violations", "actual": "2", "threshold": "0"}], "issues": [
            {"file": "src/a.py", "line": 1, "rule": "py:S1192", "severity": "CRITICAL", "message": "Define a constant."},
            {"file": "src/a.py", "line": 1, "rule": "py:S117", "severity": "MINOR", "message": "Rename A."}]}
        data["quality_head"] = self.head()
        pipeline.save(self.root, BRANCH, data)

    def test_the_issues_are_one_repair_with_no_task_red(self):
        action = self.start()
        self.assertEqual((action["action"], action["agent"]["name"]), ("agent", "fix"))
        prompt = action["agent"]["prompt"]
        self.assertIn("Define a constant. (py:S1192, CRITICAL) on src/a.py:1", prompt)
        self.assertIn("Rename A. (py:S117, MINOR) on src/a.py:1", prompt)
        self.assertNotIn("task red", prompt)
        self.assertEqual(self.data()["repair"]["kind"], "quality")
        self.assertEqual(list(self.data()["attempts"]), ["quality:%s" % self.head()[:12]])

    def test_the_failed_job_of_a_gate_of_the_config_is_a_repair_of_its_issues(self):
        """With pipeline.quality-gate in the config, Temper does not know the name of the job of the gate: its
        failure on the host must not hide the issues."""
        action = self.start(checks=[{"name": "tests", "state": hostread.PASS},
                                    {"name": "code-quality", "state": hostread.FAIL}])
        self.assertEqual((action["action"], action["agent"]["name"]), ("agent", "fix"))
        self.assertEqual(self.data()["repair"]["kind"], "quality")

    def test_a_change_that_passes_the_checks_is_committed_and_asks_to_push(self):
        self.start()
        self.write("src/a.py", "LIMIT = 2\nA = LIMIT\n")
        self.agent_done()
        action = self.start()
        self.assertEqual(action["ask"]["id"], "pipeline-push")
        self.assertEqual(git(self.root, "log", "-1", "--format=%s"),
                         "fix(ABC-7): the issues of the quality gate")

    def test_a_thread_that_stopped_does_not_hide_the_issues(self):
        data = self.data()
        data["stopped_threads"] = ["TH1"]
        pipeline.save(self.root, BRANCH, data)
        action = self.start(threads=Thread.thread(self))
        self.assertEqual((action["action"], action["agent"]["name"]), ("agent", "fix"))
        self.assertEqual(self.data()["repair"]["kind"], "quality")

    def test_an_issue_on_a_file_of_the_request_outside_the_plan_is_in_the_repair(self):
        """A real request: issues were on files of the request that the plan does not list. An acceptance test is
        never one of them: it does not change after Build (a peer review, 2026-12-22)."""
        data = {"slug": None}
        issue = {"id": "quality:abc:1", "resolved": False, "author": "quality gate", "bot": True, "line": 4,
                 "path": "src/b.py", "body": "Remove this unused import. (py:S1128, MINOR)"}
        locked = dict(issue, id="quality:abc:2", path="tests/CreditAcceptanceTest.java")
        facts = dict(self.facts(), threads=[issue, locked],
                     request_files=["src/a.py", "src/b.py", "tests/CreditAcceptanceTest.java"])
        found = pipeline.items(self.root, facts, None)
        found[10] = (ready.PASS, "")
        act = pipefix.begin(self.root, data, facts, found, [], ["src/a.py"], None, "ABC-7")
        prompt = act["agent"]["prompt"]
        self.assertIn("Remove this unused import. (py:S1128, MINOR) on src/b.py:4", prompt)
        self.assertNotIn("CreditAcceptanceTest", prompt.split("The files that you can change")[0])
        self.assertIn("Do not change an acceptance test", prompt)
        self.assertEqual(data["repair"]["allowed"], ["src/a.py", "src/b.py"])
        self.assertNotIn("quality:abc:2", data["tried"])

    def test_a_repair_that_changes_an_acceptance_test_is_not_committed(self):
        self.write("tests/CreditAcceptanceTest.java", "class CreditAcceptanceTest {}\n")
        git(self.root, "add", ".")
        git(self.root, "commit", "-q", "-m", "acceptance")
        self.write("tests/CreditAcceptanceTest.java", "final class CreditAcceptanceTest {}\n")
        found = pipefix.problems(self.root, ["src/a.py", "tests/CreditAcceptanceTest.java"],
                                 ["tests/CreditAcceptanceTest.java"], [], [])
        self.assertIn("tests/CreditAcceptanceTest.java is an acceptance test: it does not change after Build", found)

    def test_each_fix_prompt_protects_the_acceptance_tests(self):
        row = {"name": "test", "command": "true", "exit": 1, "log": None}
        self.assertIn("Do not change an acceptance test", pipefix.fix_prompt(self.root, 1, "u", row, ["src/a.py"]))
        t = {"author": "bot", "path": "src/a.py", "body": "x"}
        self.assertIn("Do not change an acceptance test", pipefix.thread_prompt(1, "u", t, ["src/a.py"]))


class WaitForBot(Repo):
    """A real request (2026-12-22): CI was green, and the review bot had not read the head yet (item 11). The wait
    for CI ended at once, so the loop asked again after 20 s and never waited. With no question, it would spin."""

    def setUp(self):
        super().setUp()
        self.config(test="true")

    def test_a_wait_for_a_bot_reads_again_after_one_poll(self):
        now = [1000.0]
        data = {"watch": {"since": now[0], "cause": "bot"}}
        pipeline.save(self.root, BRANCH, data)
        slept = []
        with mock.patch.object(hostread, "facts", return_value=self.facts()):
            act = pipeline.watch(self.root, BRANCH, self.data(), clock=lambda: now[0],
                                 sleep=lambda s: (slept.append(s), now.__setitem__(0, now[0] + s)))
        self.assertIsNone(act)
        self.assertEqual(slept, [pipeline.WATCH_POLL])
        self.assertNotIn("watch", self.data())

    def test_the_total_of_the_wait_counts_from_the_first_wait(self):
        data = {"watch": {"since": 0.0, "cause": "bot"}, "waiting_since": 0.0}
        pipeline.save(self.root, BRANCH, data)
        with mock.patch.object(hostread, "facts", return_value=self.facts()):
            act = pipeline.watch(self.root, BRANCH, self.data(), clock=lambda: pipeline.WATCH_TOTAL + 1.0,
                                 sleep=lambda s: None)
        self.assertEqual(act["action"], "done")
        self.assertIn("/temper:temper pipeline", act["show"])

    def test_a_waiting_start_keeps_the_first_time_and_names_the_cause(self):
        data = self.data()
        data["waiting_since"] = 5.0
        pipeline.save(self.root, BRANCH, data)
        self.start(checks=[{"name": "tests", "state": hostread.PENDING}])
        self.assertEqual(self.data()["watch"], {"since": 5.0, "cause": "ci"})

    def test_a_wait_for_a_bot_does_not_say_ci(self):
        line = pipeline.wait_line("bot")
        self.assertIn("Temper waits for the review bot to read the head", line)
        self.assertNotIn("CI", line)
        self.assertIn("Temper waits for CI of the request", pipeline.wait_line("ci"))

    def test_a_merge_state_that_the_host_does_not_give_yet_is_a_bounded_wait(self):
        """Right after CI, gh says UNKNOWN for the merge state: a wait, not needs-human with no advice."""
        act = self.start(conflict=None, update=None)
        self.assertEqual(act["action"], "show")
        self.assertEqual(self.data()["watch"]["cause"], "merge")
        self.assertIn("Temper waits for the host to compute the merge state", act["show"])
        data = dict(self.data(), watch={"since": 0.0, "cause": "merge"}, waiting_since=0.0)
        pipeline.save(self.root, BRANCH, data)
        with mock.patch.object(hostread, "facts", return_value=self.facts()):
            act = pipeline.watch(self.root, BRANCH, self.data(), clock=lambda: pipeline.WATCH_TOTAL + 1.0,
                                 sleep=lambda s: None)
        self.assertEqual(act["action"], "done")
        self.assertIn("the host did not compute the merge state", act["show"])

    def test_a_start_that_does_not_wait_forgets_the_first_time(self):
        data = self.data()
        data["waiting_since"] = 5.0
        pipeline.save(self.root, BRANCH, data)
        self.start()
        self.assertNotIn("waiting_since", self.data())


class Label(unittest.TestCase):
    def test_the_scope_of_a_repair_is_the_ticket_key_like_the_commits_of_the_run(self):
        """A real request: the run committed fix(ABC-1): ..., and the quality repair fix(<slug>): ..."""
        self.assertEqual(pipeline.label("me/ABC-1_flex-usage", "flex-usage-2"), "ABC-1")
        self.assertEqual(pipeline.label("feature/flex", "flex-usage-2"), "flex-usage-2")
        self.assertEqual(pipeline.label("feature/flex", None), "flex")


class Answered(Repo):
    """A real request (2026-12-22): Temper posted its reply on a thread of a bot, and the thread stayed open. Temper
    said nothing more, so item 8 failed with no way forward. Now it asks pipeline-answered."""

    thread = Thread.thread

    def setUp(self):
        super().setUp()
        self.config(test="true")
        data = self.data()
        data.update(self_threads=["TH1"], replied=["TH1"])
        pipeline.save(self.root, BRANCH, data)

    def test_an_open_thread_with_the_reply_of_temper_asks_what_to_do(self):
        action = self.start(threads=self.thread())
        self.assertEqual((action["action"], action["ask"]["id"]), ("ask", "pipeline-answered"))
        self.assertEqual([o["label"] for o in action["ask"]["options"]],
                         ["Resolve the thread", "Change the code", "Leave it open"])
        self.assertIn("src/a.py", action["ask"]["question"])

    def test_resolve_closes_the_thread_on_the_host(self):
        self.start(threads=self.thread())
        with mock.patch("temper_lib.host.resolve_thread", return_value=(True, "ok")) as resolve:
            line = self.answer("pipeline-answered", 1)
        resolve.assert_called_once_with(self.root, "gh", 7, "TH1")
        self.assertIn("Temper resolved the thread", line)
        self.assertEqual(self.data()["log"][-1]["answer"], "resolve")

    def test_change_the_code_starts_a_proposal_that_must_change_files(self):
        self.start(threads=self.thread())
        self.answer("pipeline-answered", 2)
        self.assertEqual(self.data()["proposal"]["want"], "change")
        with mock.patch("temper_lib.host.read_back", return_value="The description."):
            action = self.start(threads=self.thread())
        self.assertEqual(action["agent"]["name"], "review")
        self.assertIn("The person wants a change of files", action["agent"]["prompt"])

    def test_leave_it_open_does_not_ask_again(self):
        self.start(threads=self.thread())
        self.answer("pipeline-answered", 3)
        action = self.start(threads=self.thread())
        self.assertNotEqual((action.get("ask") or {}).get("id"), "pipeline-answered")

    def test_a_thread_of_a_person_is_never_asked(self):
        from test_pipeline import known
        known(self.root, people=["ann"])
        action = self.start(threads=self.thread(author="ann", bot=False))
        self.assertNotEqual((action.get("ask") or {}).get("id"), "pipeline-answered")

    def test_a_posted_reply_is_recorded(self):
        from temper_lib import pipepropose
        data = {"host": "gh", "id": 7}
        with mock.patch("temper_lib.host.reply_thread", return_value=(True, "ok")):
            pipepropose._post(self.root, BRANCH, data, "TH9", "Done.", "")
        self.assertEqual(data["replied"], ["TH9"])


class Checkout(Repo):
    """A real run (2026-12-24): a file in the work tree stopped each repair, with no question and no line."""

    def test_an_untracked_config_of_temper_does_not_stop_the_repairs(self):
        self.write(".claude/temper.config.yaml", "check.commands:\n  test: grep -q 'A = 3' src/a.py\n")
        action = self.start(checks=self.failed())
        self.assertEqual((action["action"], action["agent"]["name"]), ("agent", "fix"))
        self.assertEqual(self.data()["items"]["10"][0], ready.FAIL)

    def test_a_change_in_the_work_tree_asks_and_stash_goes_on(self):
        self.config(test="grep -q 'A = 3' src/a.py")
        self.write("src/a.py", "A = 9\n")
        self.write("notes.txt", "mine\n")
        action = self.start(checks=self.failed())
        self.assertEqual(action["ask"]["id"], "pipeline-dirty")
        self.assertEqual([o["label"] for o in action["ask"]["options"]],
                         ["Stash them and go on", "Commit and push them to the request", "Stop"])
        self.assertIn("  notes.txt (new file, +1)", action["ask"]["question"])
        self.assertIn("  src/a.py (+1 -1)", action["ask"]["question"])
        self.assertIn("The work tree has changes that are not in a commit: notes.txt, src/a.py. Temper repairs "
                      "nothing until they are handled.", action["show"])
        self.assertIn("git stash pop brings them back", self.answer("pipeline-dirty", 1))
        self.assertFalse(os.path.exists(os.path.join(self.root, "notes.txt")))
        with mock.patch("temper_lib.repo.current_branch", return_value=BRANCH):
            self.assertTrue(pipeline.pending(self.root))
        action = self.start(checks=self.failed())  # the same start goes on: the fix agent repairs the check
        self.assertEqual((action["action"], action["agent"]["name"]), ("agent", "fix"))

    def test_commit_and_push_puts_the_changes_in_the_request_and_waits(self):
        self.write("notes.txt", "mine\n")
        self.start(checks=self.failed())
        line = self.answer("pipeline-dirty", 2)
        self.assertIn("Temper pushed the commit", line)
        self.assertEqual(git(self.root, "log", "-1", "--format=%s"), "chore(ABC-7): the changes of the work tree")
        self.assertEqual(git(self.root, "show", "--name-only", "--format=", "HEAD"), "notes.txt")
        self.assertEqual(git(self.root, "rev-parse", "origin/" + BRANCH), self.head())
        self.assertIn(self.head(), self.data()["own_heads"])
        self.assertTrue(self.data()["watch_offer"])

    def test_stop_ends_the_stage_and_says_what_to_do(self):
        self.write("notes.txt", "mine\n")
        self.start(checks=self.failed())
        self.assertIn("Commit or stash them yourself", self.answer("pipeline-dirty", 3))
        self.assertTrue(os.path.exists(os.path.join(self.root, "notes.txt")))
        self.assertEqual(self.direct.call_args[0][2][-1][0], "stage_end")

    def test_a_checkout_behind_the_head_is_updated_and_goes_on(self):
        self.config(test="true")
        head = self.head()
        git(self.root, "reset", "-q", "--hard", "HEAD~1")
        action = self.start(head=head, checks=self.failed())
        self.assertEqual(action["ask"]["id"], "pipeline-checkout")
        self.assertEqual(action["ask"]["options"][0]["label"], "Update the checkout and go on")
        self.assertIn("The checkout is behind the head of the request", action["show"])
        self.assertIn("at the head of the request now", self.answer("pipeline-checkout", 1))
        self.assertEqual(self.head(), head)

    def test_a_checkout_ahead_of_the_head_pushes_and_goes_on(self):
        head = self.head()
        self.write("src/a.py", "A = 5\n")
        git(self.root, "commit", "-q", "-am", "mine")
        action = self.start(head=head, checks=self.failed())
        self.assertEqual(action["ask"]["options"][0]["label"], "Push them and go on")
        self.assertIn("Temper pushed the commits of the checkout", self.answer("pipeline-checkout", 1))
        self.assertEqual(git(self.root, "rev-parse", "origin/" + BRANCH), self.head())
        self.assertTrue(self.data()["watch_offer"])

    def test_a_checkout_that_diverged_asks_with_the_git_command_and_reads_again(self):
        head = self.head()
        git(self.root, "reset", "-q", "--hard", "HEAD~1")
        self.write("README.md", "other\n")
        git(self.root, "commit", "-q", "-am", "other")
        action = self.start(head=head, checks=self.failed())
        self.assertEqual(action["ask"]["id"], "pipeline-checkout")
        self.assertEqual([o["label"] for o in action["ask"]["options"]], ["Read the request again", "Stop"])
        self.assertIn("What to do: join the two: run git pull --no-rebase origin %s" % BRANCH,
                      " ".join(action["ask"]["question"].split()))
        self.assertIn("Temper reads the request again", self.answer("pipeline-checkout", 1))
        self.assertTrue(self.data()["continue"])
        self.assertEqual(self.head(), git(self.root, "rev-parse", "HEAD"))

    def test_a_request_with_no_head_asks_and_does_not_crash(self):
        """The host gave no head commit: Update would run git merge with no commit."""
        action = self.start(head=None, checks=self.failed())
        self.assertEqual(action["ask"]["id"], "pipeline-checkout")
        self.assertEqual(action["ask"]["options"][0]["label"], "Read the request again")
        self.assertIn("Temper reads the request again", self.answer("pipeline-checkout", 1))

    def test_the_screen_of_a_changed_work_tree_says_item_10_once(self):
        """Each line shows once: the line of the question says why the check commands did not run."""
        self.config(test="true")
        self.write("notes.txt", "mine\n")
        show = " ".join(self.start(checks=self.failed())["show"].split())
        self.assertNotIn(ready.TOPICS[10], show)
        self.assertEqual(show.count("changes that are not in a commit"), 1)


class OnlyHere(Repo):
    """A real run (2026-12-24): the test command failed on this computer in files that the request does not change,
    the job test of the host passed on the same head, and Temper started the fix agent."""

    REPORT = ("mkdir -p .temper/reports && printf '<testsuite><testcase classname=\"%s\" name=\"test_x\">"
              "<failure message=\"no\"/></testcase></testsuite>' > .temper/reports/pipeline-test-test.xml; exit 1")

    def host(self):
        return [{"name": "test", "state": hostread.PASS}, {"name": "code-quality", "state": hostread.FAIL}]

    def test_a_check_with_no_report_that_passes_on_the_host_asks_and_starts_no_agent(self):
        self.config(test="exit 1")
        action = self.start(checks=self.host())
        self.assertEqual(action["ask"]["id"], "pipeline-local")
        self.assertEqual([o["label"] for o in action["ask"]["options"]],
                         ["Accept for this request", "Run it again", "Stop"])
        self.assertIn("test fails only on this computer; the host passes on the same commit (Temper could not read "
                      "which tests failed here (the test command writes no report)).", action["show"])
        self.assertEqual(self.data()["attempts"], {})

    def test_accept_counts_the_check_as_accepted_never_as_a_pass(self):
        self.config(test="exit 1")
        self.start(checks=[{"name": "test", "state": hostread.PASS}])
        self.answer("pipeline-local", 1)
        action = self.start(checks=[{"name": "test", "state": hostread.PASS}])
        item = self.data()["items"]["10"]
        self.assertEqual(item[0], ready.ACCEPTED)
        self.assertIn("accepted by you: test (test fails only on this computer", item[1])
        self.assertEqual(self.data()["state"], pipeline.READY)
        self.assertIn(" Accepted  Your check commands on this computer:", action["show"])
        with open(os.path.join(self.root, ".temper", "pipeline", BRANCH + ".md")) as f:
            self.assertIn("Item 10, The check commands pass on the head commit: accepted, ", f.read())  # the report keeps the list

    def test_an_accept_is_for_one_head_and_a_new_head_asks_again(self):
        """A failure on a later head can be a new one: the accept of an older head does not hide it."""
        self.config(test="exit 1")
        passed = [{"name": "test", "state": hostread.PASS}]
        self.start(checks=passed)
        self.answer("pipeline-local", 1)
        self.write("src/a.py", "A = 6\n")
        git(self.root, "commit", "-q", "-am", "more")
        git(self.root, "push", "-q")
        data = self.data()
        data["head"] = self.head()  # the new head is the head of the last start: no pipeline-head
        pipeline.save(self.root, BRANCH, data)
        action = self.start(checks=passed)
        self.assertEqual(action["ask"]["id"], "pipeline-local")
        self.assertEqual(self.data()["items"]["10"][0], ready.FAIL)

    def test_run_it_again_runs_the_check_once_more(self):
        self.config(test="test -f .temper/again")
        self.start(checks=[{"name": "test", "state": hostread.PASS}])
        open(os.path.join(self.root, ".temper", "again"), "w").close()
        self.assertIn("test passes now", self.answer("pipeline-local", 2))
        self.start(checks=[{"name": "test", "state": hostread.PASS}])
        self.assertEqual(self.data()["items"]["10"][0], ready.PASS)

    def test_failed_tests_in_files_that_the_request_does_not_change_name_them(self):
        git(self.root, "checkout", "-q", "main")  # a test file of the base: the request does not change it
        self.write("tests/test_other.py", "x = 1\n")
        git(self.root, "add", ".")
        git(self.root, "commit", "-q", "-m", "a test file")
        git(self.root, "push", "-q", "origin", "main")
        git(self.root, "checkout", "-q", BRANCH)
        git(self.root, "merge", "-q", "--no-edit", "main")
        git(self.root, "push", "-q")
        self.config(test=self.REPORT % "tests.test_other")
        action = self.start(checks=self.host())
        self.assertIn("(failed here: tests/test_other.py)", action["show"])
        self.assertEqual(action["ask"]["id"], "pipeline-local")

    def test_a_failed_test_in_a_file_of_the_request_is_a_repair(self):
        self.config(test=self.REPORT % "src.a")
        action = self.start(checks=[{"name": "test", "state": hostread.PASS}, {"name": "x", "state": hostread.FAIL}])
        self.assertEqual((action["action"], action["agent"]["name"]), ("agent", "fix"))

    def test_no_check_of_the_host_with_the_name_says_so(self):
        self.config(test="grep -q 'A = 3' src/a.py")
        action = self.start(checks=self.failed())
        self.assertEqual(action["action"], "agent")
        self.assertIn("no check of the host has the name test", action["show"])


class GateQuestion(Repo):
    """A real run (2026-12-24): only the job of the quality gate failed, pipeline.quality-gate was not set, and
    nothing read its issues."""

    def setUp(self):
        super().setUp()
        self.config(test="true")

    def host(self):
        return [{"name": "test", "state": hostread.PASS}, {"name": "code-quality", "state": hostread.FAIL}]

    def test_one_failed_job_with_no_gate_asks_and_auto_reads_the_gate(self):
        action = self.start(checks=self.host())
        self.assertEqual(action["ask"]["id"], "pipeline-gate")
        self.assertEqual([o["label"] for o in action["ask"]["options"]],
                         ["Yes: read its problems and repair them", "Yes: I paste the link of its page",
                          "No: leave it failed"])
        text = action["ask"]["question"]
        self.assertIn("The check code-quality of the request fails", text)
        for word in ("Item", "job", "key", "gate", "pipeline.quality-gate"):  # plain words, for each host
            self.assertNotIn(word, text)
        self.assertIn("pipeline.quality-gate: auto", self.answer("pipeline-gate", 1))
        action = self.start(checks=self.host())
        self.assertEqual((action["action"], action["agent"]["name"]), ("agent", "review"))
        self.assertIn("Find the project key", action["agent"]["prompt"])

    def test_the_issues_of_the_gate_go_to_the_fix_agent_while_item_3_fails(self):
        self.start(checks=self.host())
        self.answer("pipeline-gate", 1)
        data = self.data()
        data["quality"] = {"head": self.head(), "gate": "failed", "conditions": [], "issues": [
            {"file": "src/a.py", "line": 1, "rule": "r1", "severity": "MAJOR", "message": "Define a constant."}]}
        pipeline.save(self.root, BRANCH, data)
        action = self.start(checks=self.host())
        self.assertEqual((action["action"], action["agent"]["name"]), ("agent", "fix"))
        self.assertEqual(self.data()["repair"]["kind"], "quality")

    def test_a_typed_project_key_reads_that_project(self):
        self.start(checks=self.host())
        self.answer("pipeline-gate", 2)
        action = self.start(checks=self.host())
        self.assertEqual((action["ask"]["id"], action["ask"]["free_text"]), ("pipeline-gate-key", True))
        self.assertIn("Paste the link", action["ask"]["question"])
        with mock.patch("temper_lib.repo.current_branch", return_value=BRANCH):
            self.assertIn("pipeline.quality-gate: team:service", pipeline.answer(
                self.root, "pipeline-gate-key", None, "https://quality.example.com/dashboard?id=team%3Aservice&x=1"))
        action = self.start(checks=self.host())
        self.assertIn("project team:service", action["agent"]["prompt"])

    def test_a_link_with_no_project_is_refused_and_the_question_waits(self):
        self.start(checks=self.host())
        self.answer("pipeline-gate", 2)
        self.start(checks=self.host())
        with mock.patch("temper_lib.repo.current_branch", return_value=BRANCH):
            with self.assertRaises(store.Stop) as stop:
                pipeline.answer(self.root, "pipeline-gate-key", None, "https://quality.example.com/projects")
        self.assertIn("no project in the link", str(stop.exception))

    def no_project(self):
        """auto found no project: the question of the link waits."""
        self.start(checks=self.host())
        self.answer("pipeline-gate", 1)
        data = self.data()
        data["quality"] = {"head": self.head(), "gate": "no-project", "conditions": [], "issues": []}
        pipeline.save(self.root, BRANCH, data)
        self.assertEqual(self.start(checks=self.host())["ask"]["id"], "pipeline-gate-key")

    def test_a_link_after_no_project_reads_the_gate_again(self):
        self.no_project()
        with mock.patch("temper_lib.repo.current_branch", return_value=BRANCH):
            pipeline.answer(self.root, "pipeline-gate-key", None, "https://quality.example.com/dashboard?id=team")
        self.assertNotIn("quality", self.data())
        action = self.start(checks=self.host())
        self.assertEqual((action["action"], action["agent"]["name"]), ("agent", "review"))
        self.assertIn("project team", action["agent"]["prompt"])

    def test_back_at_the_link_question_asks_the_question_before(self):
        self.no_project()
        with mock.patch("temper_lib.repo.current_branch", return_value=BRANCH):
            pipeline.answer(self.root, "pipeline-gate-key", None, "Back")
        action = self.start(checks=self.host())
        self.assertEqual(action["ask"]["id"], "pipeline-gate")
        self.assertIn("No: leave it failed", [o["label"] for o in action["ask"]["options"]])

    def test_a_typed_text_at_the_gate_question_is_refused(self):
        """A typed yes is no project key: the option Yes: I paste the link leads to the typed question."""
        self.start(checks=self.host())
        with mock.patch("temper_lib.repo.current_branch", return_value=BRANCH):
            with self.assertRaises(store.Stop) as stop:
                pipeline.answer(self.root, "pipeline-gate", None, "yes")
        self.assertIn("Give one option number", str(stop.exception))
        self.assertEqual(self.data()["asked"], "pipeline-gate")  # the question waits
        self.assertNotIn("value", self.data()["gate"])

    def test_the_options_of_the_gate_question_name_no_config(self):
        action = self.start(checks=self.host())
        for o in action["ask"]["options"]:
            self.assertNotIn("pipeline.quality-gate", o["description"])
            self.assertNotIn("temper.config.yaml", o["description"])

    def test_auto_that_finds_no_project_asks_for_the_link(self):
        self.start(checks=self.host())
        self.answer("pipeline-gate", 1)
        data = self.data()
        data["quality"] = {"head": self.head(), "gate": "no-project", "conditions": [], "issues": []}
        pipeline.save(self.root, BRANCH, data)
        action = self.start(checks=self.host())
        self.assertEqual(action["ask"]["id"], "pipeline-gate-key")
        self.assertIn("Temper did not find this repository in the quality service", action["ask"]["question"])


if __name__ == "__main__":
    unittest.main()
