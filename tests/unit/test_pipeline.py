"""pipeline.py: one start reads the request, gives the list of "ready", writes the state file and stops."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from clihelp import ROOT

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import hostread, pipefix, pipeline, ready, store  # noqa: E402


def facts(**more):
    base = {"tool": "gh", "id": 7, "url": "https://github.example/o/r/pull/7", "state": hostread.OPEN,
            "draft": False, "head": "a" * 40, "base": "main", "conflict": False, "update": False,
            "checks": [{"name": "tests", "state": hostread.PASS}], "threads": [], "comments": []}
    base.update(more)
    return base



def known(root, bots=(), people=()):
    """The answers of the person to pipeline-author, on this computer."""
    from temper_lib import store
    store.write_file(pipeline.authors_path(root), json.dumps({"bots": list(bots), "people": list(people)}))

class Start(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        subprocess.run(["git", "init", "-q", "-b", "feature/x", self.root], check=True)

    def start(self, found, accept=False):
        # this folder has no commit: the checkout counts as at the head (tests/unit/test_pipefix.py has the real one)
        with mock.patch.object(hostread, "facts", return_value=found), \
                mock.patch.object(hostread, "head_time", return_value=100), \
                mock.patch.object(pipefix, "head_problem", return_value=None):
            return pipeline.start(self.root, accept)

    def test_a_check_that_runs_gives_waiting_and_waits_for_it(self):
        action = self.start(facts(checks=[{"name": "tests", "state": hostread.PENDING}]))
        self.assertEqual(action["action"], "show")  # no dead end and no question: the loop reads CI again
        self.assertNotIn("ask", action)
        self.assertIn("Temper waits for CI of the request", action["show"])
        self.assertIn("State     waiting", action["show"])
        self.assertEqual(action["show"].count("the checks end: tests"), 1)  # one Next line, not two
        data = pipeline.load(self.root, "feature/x")
        self.assertEqual((data["state"], data["head"], data["id"], data["slug"]), ("waiting", "a" * 40, 7, None))
        self.assertNotIn("asked", data)
        self.assertIn("since", data["watch"])

    def test_ci_green_only_when_no_check_runs(self):
        action = self.start(facts(checks=[{"name": "tests", "state": hostread.PENDING},
                                          {"name": "lint", "state": hostread.PASS}]))
        self.assertNotIn("CI green", action["show"])
        self.assertEqual(pipeline.load(self.root, "feature/x")["items"]["3"][0], ready.NOT_MEASURED)

    def test_a_quality_gate_in_the_config_starts_the_review_agent_then_item_12_reads_its_file(self):
        from temper_lib import pipequality
        os.makedirs(os.path.join(self.root, ".claude"))
        with open(os.path.join(self.root, ".claude", "temper.config.yaml"), "w") as f:
            f.write("pipeline.quality-gate: team:repo\n")
        action = self.start(facts())
        self.assertEqual((action["action"], action["agent"]["name"]), ("agent", "review"))
        self.assertIn("quality gate", action["agent"]["prompt"])
        with mock.patch("temper_lib.repo.current_branch", return_value="feature/x"):
            self.assertTrue(pipeline.repairing(self.root))
        store.write_file(pipequality.path(self.root, "feature/x"), json.dumps(
            {"head": "a" * 40, "gate": "failed", "issues": [],
             "conditions": [{"metric": "new_coverage", "actual": "78.0", "threshold": "80"}]}))
        with mock.patch("temper_lib.repo.current_branch", return_value="feature/x"):
            pipeline.agent_done(self.root, "review")
            self.assertTrue(pipeline.pending(self.root))
        action = self.start(facts())
        data = pipeline.load(self.root, "feature/x")
        self.assertEqual(data["items"]["12"][0], ready.FAIL)
        self.assertEqual(data["state"], pipeline.NEEDS_HUMAN)
        self.assertIn("The quality gate fails: new_coverage 78.0 (needs 80).", action["show"])
        action = self.start(facts())  # the same head: the agent does not start again
        self.assertNotEqual(action["action"], "agent")

    def test_no_quality_gate_in_the_config_is_item_12_not_applicable(self):
        self.start(facts())
        self.assertEqual(pipeline.load(self.root, "feature/x")["items"]["12"][0], ready.NOT_APPLICABLE)

    def test_an_item_in_next_is_not_in_not_known_again(self):
        """A real run (2026-12-24): item 10 was in Next and again in Not known, with the same text."""
        found, covered = pipeline.items(self.root, facts(), None), {}
        state, lines = pipeline.decide(facts(), found, (), covered)
        self.assertIn("%s: %s." % (ready.TOPICS[10], found[10][1]), lines)
        show = pipeline.summary(facts(), found, state, lines, None, covered=covered)
        self.assertEqual(" ".join(show.split()).count(ready.TOPICS[10]), 1, show)
        self.assertNotIn("Not known", show)
        # plain words: the screen names what each line is about, never an item number (a real test, 2026-12-24)
        self.assertIsNone(re.search(r"\b[Ii]tem \d", show), show)

    def test_a_head_with_no_check_yet_waits_one_time_then_has_no_ci(self):
        """Right after a push, glab gives no pipeline and gh no check: not a green CI of 0 checks at once."""
        action = self.start(facts(checks=[]))
        self.assertEqual(action["action"], "show")
        data = pipeline.load(self.root, "feature/x")
        self.assertEqual((data["state"], data["items"]["3"][0], data["watch"]["cause"]),
                         ("waiting", ready.NOT_MEASURED, "ci"))
        data.pop("watch")
        pipeline.save(self.root, "feature/x", data)
        self.start(facts(checks=[]))  # after the wait, still no check: the project has no CI
        self.assertEqual(pipeline.load(self.root, "feature/x")["items"]["3"], [ready.PASS, "0 of 0"])

    def test_a_question_left_with_no_answer_takes_its_payload_away(self):
        """A real review (2026-12-24): a push question left with no answer kept the reply of a proposal, and a
        later push posted it."""
        pipeline.save(self.root, "feature/x", {
            "asked": pipefix.PUSH_ID, "head": "a" * 40, "after_push": {"thread": "T1", "reply": "old"},
            "repair": {"step": "push", "commit": "c" * 40, "thread": None}})
        self.start(facts())
        data = pipeline.load(self.root, "feature/x")
        self.assertEqual([k for k in ("asked", "after_push", "repair") if k in data], [])
        with mock.patch("temper_lib.repo.current_branch", return_value="feature/x"):
            with self.assertRaises(store.Stop):
                pipeline.answer(self.root, pipefix.PUSH_ID, 1)

    def test_the_thread_text_has_no_markup(self):
        t = {"id": "1", "author": "someone", "resolved": False, "path": "a.py", "line": 3,
             "body": "<!-- ccr:reply:review -->\n<b>Use</b> a constant here."}
        known(self.root, people=["someone"])
        action = self.start(facts(threads=[t]))
        self.assertIn('"Use a constant here."', action["show"])
        self.assertNotIn("ccr:reply", action["show"])

    def test_the_state_file_is_not_a_run_file(self):
        self.start(facts())
        self.assertNotIn("pipeline", store.RUN_FILES)
        self.assertTrue(os.path.exists(os.path.join(self.root, ".temper", "pipeline", "feature", "x.json")))

    def test_with_no_run_items_7_and_9_are_not_applicable(self):
        self.start(facts())
        items = pipeline.load(self.root, "feature/x")["items"]
        self.assertEqual(items["7"][0], ready.NOT_APPLICABLE)
        self.assertEqual(items["9"][0], ready.NOT_APPLICABLE)

    def test_a_conflict_and_a_thread_of_a_person_give_needs_human_with_what_to_do(self):
        known(self.root, people=["ann"])
        action = self.start(facts(conflict=True, threads=[{"id": "T", "resolved": False, "author": "ann",
                                                           "bot": False, "path": "a.py"}]))
        self.assertIn("State     needs-human", action["show"])
        self.assertIn("Merge or rebase main", action["show"])
        self.assertIn("Answer the 1 open threads of a person", action["show"])

    def test_a_head_that_changed_outside_temper_asks_and_stops(self):
        self.start(facts())
        action = self.start(facts(head="b" * 40))
        self.assertEqual((action["action"], action["ask"]["id"]), ("ask", "pipeline-head"))
        self.assertEqual([o["label"] for o in action["ask"]["options"]], ["Continue with the new head", "Stop"])
        self.assertEqual(pipeline.load(self.root, "feature/x")["head"], "a" * 40)

    def test_continue_takes_the_new_head_and_keeps_the_counters(self):
        self.start(facts())
        data = pipeline.load(self.root, "feature/x")
        data["attempts"] = {"tests:x": 1}
        pipeline.save(self.root, "feature/x", data)
        self.start(facts(head="b" * 40))
        with mock.patch("temper_lib.repo.current_branch", return_value="feature/x"):
            pipeline.answer(self.root, "pipeline-head", 1)
            self.assertTrue(pipeline.pending(self.root))
        action = self.start(facts(head="b" * 40))
        self.assertEqual(action["action"], "done")
        data = pipeline.load(self.root, "feature/x")
        self.assertEqual((data["head"], data["attempts"]), ("b" * 40, {"tests:x": 1}))
        self.assertNotIn("continue", data)

    def test_stop_keeps_the_old_head_and_asks_again(self):
        self.start(facts())
        self.start(facts(head="b" * 40))
        with mock.patch("temper_lib.repo.current_branch", return_value="feature/x"):
            pipeline.answer(self.root, "pipeline-head", 2)
        self.assertEqual(self.start(facts(head="b" * 40))["action"], "ask")

    def test_a_run_id_with_no_run_json_here_does_not_block(self):
        """A real request (2026-12-21): a run of Temper 0.1.2 writes no run.json. Items 7 and 9 say so and do not
        block: else the request could never be ready."""
        with mock.patch.object(pipeline, "run_ids", return_value=["t-0000abcd"]):
            action = self.start(facts())
        self.assertIn("Run       t-0000abcd", action["show"])
        items = pipeline.load(self.root, "feature/x")["items"]
        self.assertEqual((items["7"][0], items["9"][0]), (ready.NOT_APPLICABLE, ready.NOT_APPLICABLE))
        self.assertIn("before 0.2.0, which writes no run.json", items["7"][1])

    def test_a_failed_events_command_is_a_warning_line(self):
        with mock.patch("temper_lib.events.direct", return_value="stage_end: it ended with the exit code 1"):
            action = self.start(facts())
        self.assertIn("Warning: the events command failed (stage_end: it ended with the exit code 1)", action["show"])
        self.assertIn("State     ", action["show"])

    def test_a_closed_request_gives_one_line(self):
        action = self.start(facts(state=hostread.MERGED))
        self.assertEqual(action["show"], "The request of feature/x is merged. Temper has nothing to do.")

    def test_no_request_gives_the_list_not_measured_and_what_to_do(self):
        action = self.start(None)
        self.assertIn("Install gh or glab and log in", action["show"])
        self.assertFalse(re.search(r"^ +\d+ pass ", action["show"], re.M))

    def test_an_active_run_comes_first(self):
        store.write_file(store.state_path(self.root), json.dumps({"slug": "cart-limit"}))
        with mock.patch.object(store, "load_state", return_value={"slug": "cart-limit"}):
            self.assertEqual(self.start(facts())["show"], "Finish the run cart-limit first.")


class Events(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        subprocess.run(["git", "init", "-q", "-b", "feature/x", self.root], check=True)

    def test_one_start_sends_stage_start_and_stage_end_with_the_state(self):
        with mock.patch.object(hostread, "facts", return_value=facts(checks=[{"name": "t", "state": hostread.PENDING}])), \
                mock.patch.object(hostread, "head_time", return_value=100), \
                mock.patch("temper_lib.events.direct") as direct:
            pipeline.start(self.root)
        run, sent = direct.call_args[0][1], direct.call_args[0][2]
        self.assertIsNone(run)
        self.assertEqual([(e, s) for e, s, _ in sent], [("stage_start", "pipeline")])  # the wait: no stage_end yet
        data = pipeline.load(self.root, "feature/x")
        data["asked"] = pipeline.WATCH_ID  # a state file of a version that asked
        pipeline.save(self.root, "feature/x", data)
        with mock.patch("temper_lib.events.direct") as direct, \
                mock.patch("temper_lib.repo.current_branch", return_value="feature/x"):
            pipeline.answer(self.root, pipeline.WATCH_ID, 2)  # End here: the stage ends with its state
        sent = direct.call_args[0][2]
        self.assertEqual([(e, s) for e, s, _ in sent], [("answer", "pipeline"), ("stage_end", "pipeline")])
        self.assertEqual(sent[1][2], {"pipeline_state": "waiting", "request": 7, "head_sha": "a" * 40,
                                      "source_sha": None, "pipeline_id": None, "status": "unknown"})

    def test_the_question_and_the_answer_are_events(self):
        with mock.patch.object(hostread, "facts", return_value=facts()), \
                mock.patch.object(hostread, "head_time", return_value=100), \
                mock.patch("temper_lib.events.direct") as direct:
            pipeline.start(self.root)
            with mock.patch.object(hostread, "facts", return_value=facts(head="b" * 40)):
                pipeline.start(self.root)
            self.assertEqual(direct.call_args[0][2][-1], ("question", "pipeline", {"question": "pipeline-head"}))
            with mock.patch("temper_lib.repo.current_branch", return_value="feature/x"):
                pipeline.answer(self.root, "pipeline-head", 1)
            self.assertEqual(direct.call_args[0][2], [("answer", "pipeline", {"question": "pipeline-head", "option": "1"})])
            with mock.patch.object(hostread, "facts", return_value=facts(head="b" * 40)), \
                    mock.patch.object(pipefix, "head_problem", return_value=None):
                pipeline.start(self.root)
            self.assertEqual([e for e, _, _ in direct.call_args[0][2]], ["stage_end"])

    def test_a_first_start_at_the_author_question_starts_the_stage_and_its_answer_has_the_run(self):
        """A real run (2026-12-22): the first event of the stage was the author question, with no stage_start. Its
        answer went out with no run, because base was not saved yet, so a reader could not pair the two."""
        runs = lambda root, base: ["t-0defe4cb"] if base else []  # noqa: E731
        thread = {"id": "T", "resolved": False, "author": "some-bot", "bot": False, "path": "a.py"}
        with mock.patch.object(hostread, "facts", return_value=facts(threads=[thread])), \
                mock.patch.object(hostread, "head_time", return_value=100), \
                mock.patch.object(pipeline, "unknown_authors", return_value=["some-bot"]), \
                mock.patch.object(pipeline, "run_ids", side_effect=runs), \
                mock.patch("temper_lib.events.direct") as direct:
            self.assertEqual(pipeline.start(self.root)["action"], "ask")
            self.assertEqual(direct.call_args[0][1], "t-0defe4cb")
            self.assertEqual(direct.call_args[0][2], [("stage_start", "pipeline", {}),
                                                      ("question", "pipeline", {"question": "pipeline-author"})])
            with mock.patch("temper_lib.repo.current_branch", return_value="feature/x"), \
                    mock.patch.object(pipeline, "authors_path", return_value=os.path.join(self.root, "a.json")):
                pipeline.answer(self.root, "pipeline-author", 1)
            self.assertEqual(direct.call_args[0][1], "t-0defe4cb")


class Scope(unittest.TestCase):
    """P3: a request with no run of Temper. A repair changes only files that the request already changes."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        git = lambda *a: subprocess.run(["git"] + list(a), cwd=self.root, check=True, capture_output=True)  # noqa
        self.git = git
        git("init", "-q", "-b", "main")
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "base")
        git("update-ref", "refs/remotes/origin/main", "HEAD")
        git("checkout", "-q", "-b", "feature/x")
        for name in ("src/a.py", "tests/test_a.py"):
            os.makedirs(os.path.dirname(os.path.join(self.root, name)), exist_ok=True)
            with open(os.path.join(self.root, name), "w") as f:
                f.write("x\n")
        git("add", "-A")
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "change")

    def test_with_no_run_the_scope_is_the_files_of_the_request(self):
        self.assertEqual(pipeline.scope(self.root, "main", None), (["src/a.py", "tests/test_a.py"], "the request"))

    def test_a_repair_outside_the_files_of_the_request_is_outside(self):
        self.assertEqual(pipeline.outside(self.root, "main", None, ["src/a.py", "src/b.py"]), ["src/b.py"])

    def test_with_a_run_the_scope_is_the_files_of_rca_md(self):
        store.write_file(os.path.join(store.spec_dir(self.root, "cart"), "rca.md"), "# RCA\n\n## Files\n\n- src/cart.py\n")
        self.assertEqual(pipeline.scope(self.root, "main", "cart"), (["src/cart.py"], "rca.md"))
        self.assertEqual(pipeline.outside(self.root, "main", "cart", ["src/a.py"]), ["src/a.py"])

    def test_with_a_run_the_plan_comes_first(self):
        store.write_file(os.path.join(store.spec_dir(self.root, "cart"), "plan.md"), "# Plan\n")
        with mock.patch("temper_lib.plan.files", return_value=["src/limit.py"]):
            self.assertEqual(pipeline.scope(self.root, "main", "cart"), (["src/limit.py"], "plan.md"))

    def test_no_scope_that_temper_can_read_permits_no_repair(self):
        self.assertEqual(pipeline.scope(self.root, "gone", None), (None, "the request"))
        self.assertEqual(pipeline.outside(self.root, "gone", None, ["src/a.py"]), ["src/a.py"])
        self.assertEqual(pipeline.scope(self.root, "main", "no-files")[0], None)


class Status(unittest.TestCase):
    def found(self, three):
        out = {n: (ready.PASS, "") for n in range(1, 12)}
        out[3] = (three, "")
        return out

    def test_the_status_is_for_the_head_that_temper_delivered(self):
        self.assertEqual(pipeline.status("ready", self.found(ready.PASS), "a", "a"), "success")
        self.assertEqual(pipeline.status("needs-human", self.found(ready.FAIL), "a", "a"), "failure")
        self.assertEqual(pipeline.status("waiting", self.found(ready.PASS), "a", "a"), "unknown")
        self.assertEqual(pipeline.status("ready", self.found(ready.PASS), "b", "a"), "unknown")
        self.assertEqual(pipeline.status("ready", self.found(ready.PASS), "b", None), "success")


class Decide(unittest.TestCase):
    def all_pass(self):
        return {n: (ready.PASS, "ok") for n in range(1, 12)}

    def test_each_item_pass_is_ready(self):
        self.assertEqual(pipeline.decide(facts(), self.all_pass())[0], pipeline.READY)

    def test_an_item_not_measured_is_never_ready(self):
        found = self.all_pass()
        found[10] = (ready.NOT_MEASURED, "x")
        self.assertEqual(pipeline.decide(facts(), found)[0], pipeline.NEEDS_HUMAN)

    def test_an_accepted_check_command_is_not_called_a_pass(self):
        """A check fails on the host, and the person accepted the failed command here: the line says so."""
        found = self.all_pass()
        found[3], found[10] = (ready.FAIL, "failed: tests"), (ready.ACCEPTED, "accepted by you: test")
        lines = pipeline.decide(facts(), found)[1]
        self.assertIn("you accepted the check commands that fail on this computer", lines[0])
        self.assertNotIn("each check command passes", " ".join(lines))

    def test_two_attempts_for_one_signature_or_five_in_all_reach_the_bound(self):
        self.assertTrue(pipefix.at_bound({"a": 2}, "a"))
        self.assertTrue(pipefix.at_bound({"a": 1, "b": 1, "c": 1, "d": 1, "e": 1}, "f"))
        self.assertFalse(pipefix.at_bound({"a": 1, "b": 1}, "a"))


if __name__ == "__main__":
    unittest.main()
