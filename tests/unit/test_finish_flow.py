"""finish.py: the flow of Finish gives each stage the same time as its summary."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "plugin", "scripts"))
from temper_lib import finish, store, words  # noqa: E402


def t(event, epoch):
    """A time event as stamp writes it: "asked approval-1" gives {event: asked, id: approval-1}."""
    kind, _, ident = event.partition(" ")
    return dict({"event": kind, "epoch": epoch, "at": "2026-12-04T10:00:00+0100"}, **({"id": ident} if ident else {}))


class Flow(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)

    def test_a_stage_has_the_time_of_its_summary_not_only_of_its_agents(self):
        state = {"slug": "x", "route": "bug", "findings": [], "answers": [],
                 "agents": [{"stage": "rca", "seconds": 25}, {"stage": "fix", "seconds": 16},
                            {"stage": "review", "seconds": 8}],
                 "times": [t("rca-start", 0), t("rca-done", 40), t("fix-start", 100), t("fix-done", 130),
                           t("review-start", 200), t("review-done", 210), t("review-start", 300),
                           t("review-done", 311), t("check-start", 400), t("check-done", 401)]}
        times = {stage: seconds for stage, _, seconds in finish.flow(self.root, state)}
        self.assertEqual(times["Root cause"], 40)
        self.assertEqual(times["Fix"], 30)
        self.assertEqual(times["Review"], 21)
        self.assertEqual(times["Check"], 1)

    def test_a_stage_leaves_out_the_waits_for_an_answer(self):
        """A Stop does not end the wait; the run waits until the next answer."""
        state = {"times": [t("start", 0), t("build-start", 0), t("asked build-failed", 100),
                           t("answer build-failed", 160), t("asked build-failed", 200), t("stopped build-failed", 210),
                           t("asked build-failed", 3800), t("answer build-failed", 3830), t("build-done", 3900)]}
        self.assertEqual(store.waits(state, 4000), [(100, 160), (200, 3830)])
        self.assertEqual(store.stage_seconds(state, "build"), 3900 - 60 - 3630)
        self.assertEqual(words.seconds(state, 4000), (4000 - 3690, 3690))

    def test_the_total_line(self):
        """The last line of Flow is the total time of the run."""
        state = {"slug": "x", "route": "bug", "findings": [], "answers": [], "agents": [],
                 "times": [t("start", 0), t("rca-start", 0), t("rca-done", 60), t("asked approval-1", 60),
                           t("answer approval-1", 300), t("check-start", 400), t("check-done", 540)]}
        rows = finish.flow(self.root, state, end=540)
        self.assertEqual(rows[-1], ("Total", "9 min: Temper worked 5 min, you answered in 4 min", None))

    def test_a_repair_of_check_is_named_check_and_a_repair_line_is_short(self):
        """A real run (2026-12-16): the report named a repair of Check "Review, repair 4", each line of Repairs
        held the whole text of each finding (4,000 characters), and the row Check said "1 failed" for a row of
        git and reports, not a command."""
        long = "the claim of a finding " * 40
        state = {"slug": "x", "route": "bug", "answers": [], "agents": [], "times": [],
                 "findings": [{"number": 1, "level": "medium", "source": "review", "title": "Back off on conflicts",
                               "claim": long, "status": "repaired", "file": "a.java", "line": 3},
                              {"number": 2, "level": "high", "source": "check", "check": "tests", "claim": long,
                               "status": "accepted", "file": None, "line": None}],
                 "review_repairs": [{"n": 1, "for": [1], "commit": "abc1234", "files": 2, "stage": "review"},
                                    {"n": 2, "for": [2], "commit": "def5678", "files": 3, "stage": "check"}],
                 "check_results": [{"name": "test", "exit": 0, "result": "pass"},
                                   {"name": "tests", "exit": None, "result": "fail", "guard": True}]}
        self.assertEqual(finish._repairs(state), [
            "- Review, repair 1 (abc1234, 2 files): #1 [medium] a.java:3 Back off on conflicts",
            "- Check, repair 2 (def5678, 3 files): #2 [check] %s" % finish.terminal.short(long, 90)])
        self.assertIn("Review: 1 repair", finish.loop_lines(state))
        self.assertIn("Check: 1 repair", finish.loop_lines(state))
        rows = dict((r[0], r[1]) for r in finish.flow(self.root, state, end=0))
        self.assertEqual(rows["Check"], "1 of 4 commands, passed, 1 row failed, 1 repair")



class Push(unittest.TestCase):
    """The row Push has where it went and the links; Next gives the merge link."""

    def test_the_lines_of_a_push(self):
        """The links that the remote prints are shown as they are; Temper decides nothing from them."""
        output = ("remote: \nremote: To create a merge request for b, visit:        \n"
                  "remote:   https://host.example/g/p/-/merge_requests/new?merge_request%5Bsource_branch%5D=b   \n"
                  "remote: \nTo https://host.example/g/p.git\n * [new branch]      b -> b\n"
                  "branch 'b' set up to track 'origin/b'.")
        lines = finish.pushed_lines("b", output)
        self.assertEqual(lines.splitlines(), [
            "pushed to origin/b", "https://host.example/g/p/-/merge_requests/new?merge_request%5Bsource_branch%5D=b"])
        self.assertIsNone(finish.merge_link({"push_result": lines, "branch": "b"}))
        self.assertEqual(finish.pushed_lines("b", "Everything up-to-date"), "pushed to origin/b")

    def test_the_push_options_ask_for_a_draft(self):
        """A request is a draft by default, with git only (principle 4)."""
        self.assertEqual(finish.draft_options("feat: the limit", None),
                         ["merge_request.create", "merge_request.draft", "merge_request.title=feat: the limit"])
        self.assertEqual(finish.draft_options("a\nb", "main-part-1")[-2:],
                         ["merge_request.title=a b", "merge_request.target=main-part-1"])

    def test_a_refused_push_with_options_runs_again_with_none_and_its_exit_decides(self):
        """No decision from the words of git (rule of 2026-12-15): the exit code of each push decides."""
        for first, second, result in (((True, "a"), None, (True, "a", True)),
                                      ((False, "any words"), (True, "b"), (True, "b", False)),
                                      ((False, "any words"), (False, "c"), (False, "c", False))):
            calls = [first] + ([second] if second else [])
            with mock.patch.object(finish.repo, "push", side_effect=calls) as push:
                self.assertEqual(finish._push_draft("/x", "b", "t", None), result)
                self.assertEqual(push.call_count, len(calls))

    def test_a_draft_and_its_link_come_from_the_program_of_the_host(self):
        """A link to a request in the push text is not a draft: only the JSON of gh or glab says so."""
        output = "remote:   https://host.example/g/p/-/merge_requests/12\n"
        self.assertEqual(finish.pushed_lines("b", output).splitlines()[1], "https://host.example/g/p/-/merge_requests/12")
        self.assertFalse(finish.has_draft({"push_result": "pushed to origin/b\ndraft: https://h/g/p/-/merge_requests/3"}))
        state = {"branch": "b", "requests": [{"branch": "b", "url": "https://h/g/p/-/merge_requests/3", "draft": True}]}
        self.assertTrue(finish.has_draft(state))
        self.assertEqual(finish.merge_link(state), "https://h/g/p/-/merge_requests/3")
        self.assertEqual(finish._with("description set with glab", dict(state["requests"][0], verified=False)),
                         ["description: description set with glab", "draft: https://h/g/p/-/merge_requests/3"])

    def test_the_loops_of_a_run(self):
        """Each loop is counted from the state: the person sees how often a stage ran again, and why."""
        state = {"loops": {"plan": 1, "acceptance": 2}, "repairs": [{}], "review_repairs": [{}, {}], "replans": 1}
        self.assertEqual(finish.loop_lines(state), [
            "acceptance: 2 starts again after a failed check", "plan: 1 start again after a failed check",
            "Build: 1 repair", "Review: 2 repairs", "back to Plan: 1 time (your answer)"])
        self.assertEqual(finish.loop_lines({}), [])

    def test_the_questions_to_confirm(self):
        state = {"confirm": [{"question": "Is it the same base?", "took": "Yes"}]}
        self.assertEqual(finish.confirm_lines(state), ["Is it the same base? (the run took: Yes)"])


class Facts(unittest.TestCase):
    """The fields of the facts line that count the run: counts and names of Temper only, no text of the person."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)

    @staticmethod
    def found(n, level, source="review"):
        return {"number": n, "level": level, "file": "a.py", "line": 1, "claim": "claim %d" % n, "status": "open",
                "source": source}

    def test_repair_new_counts_what_comes_after_a_repair_by_rule(self):
        from temper_lib import review
        state = {"stage": "review", "step": "review-checks", "findings": [self.found(1, "high")], "review_repairs": []}
        self.assertEqual(finish.repair_new(state), "none")
        self.assertTrue(review.first_repair(self.root, state, lambda root, state: "the summary"))
        self.assertEqual(finish.repair_new(state), "0")
        state["findings"] += [self.found(2, "low"), self.found(3, "high", "check")]  # the Review and the Check after it
        self.assertEqual(finish.repair_new(state), "high:2")
        review.choose(self.root, state, review.REPAIR)  # a repair that the person chose does not count
        state["findings"].append(self.found(4, "critical"))
        self.assertEqual(finish.repair_new(state), "high:2")

    def test_the_tasks_the_first_pass_and_the_agents_with_their_models(self):
        import json
        acceptance = [{"path": "tests/a1.sh"}, {"path": "tests/a2.sh"}]
        runs = [{"kind": "acceptance", "id": "tests/a1.sh", "exit": 1, "failed": [["a1", "no limit"]]},
                {"kind": "acceptance", "id": "tests/a2.sh", "exit": 1},
                {"kind": "acceptance", "id": "tests/a1.sh", "exit": 0}, {"kind": "acceptance", "id": "tests/a2.sh", "exit": 0}]
        store.write_file(os.path.join(self.root, ".temper", "ledger.jsonl"), "".join(json.dumps(r) + "\n" for r in runs))
        state = {"slug": "run", "route": "full", "request": "r", "tasks": [{}, {}, {}], "acceptance": acceptance, "findings": [],
                 "agents": [{"name": "build"}, {"name": "review"}, {"name": "build"}, {"name": "verify"}]}
        facts = dict(finish.facts(self.root, state))
        self.assertEqual((facts["tasks"], facts["first-pass"]), (3, "yes"))
        self.assertEqual(facts["agents"], "build-sonnet:2,review-opus:1,verify-sonnet:1")
        self.assertNotIn("fixes-temper", facts)
        state["repairs"] = [{"unit": "G1", "group": "G1", "why": "by rule"}]  # a group needed a repair
        self.assertEqual(dict(finish.facts(self.root, state))["first-pass"], "no")
        self.assertEqual(dict(finish.facts(self.root, dict(state, acceptance=[], agents=[])))["first-pass"], "none")
        self.assertEqual(store.agent_starts({}), "none")

    def test_accepted_not_confirmed_counts_the_accepted_findings_that_verify_did_not_confirm(self):
        state = {"slug": "run", "route": "full", "request": "r", "findings": [self.found(1, "high")]}
        self.assertEqual(dict(finish.facts(self.root, state))["accepted-not-confirmed"], "none")
        state["findings"] = [dict(self.found(1, "high"), verify="not-confirmed", status="accepted"),
                             dict(self.found(2, "high"), verify="not-confirmed"),
                             dict(self.found(3, "high"), verify="proven", status="accepted")]
        facts = finish.facts(self.root, state)
        self.assertEqual(dict(facts)["accepted-not-confirmed"], 1)
        self.assertEqual([k for k, _ in facts].index("accepted-not-confirmed"), [k for k, _ in facts].index("verify") + 1)

    def test_the_report_and_the_facts_count_the_review_guidelines(self):
        state = {"slug": "run", "route": "full", "request": "r", "findings": [], "tasks": []}
        self.assertEqual(dict(finish.facts(self.root, state))["guidelines"], "none")
        self.assertIn("- Review guidelines: none\n", finish.report(self.root, state, "finished"))
        state["guidelines"] = ["REVIEW.md", "rules/api.md"]
        self.assertEqual(dict(finish.facts(self.root, state))["guidelines"], 2)
        self.assertIn("- Review guidelines: REVIEW.md, rules/api.md\n", finish.report(self.root, state, "finished"))

    def test_the_push_and_the_parks_of_the_run(self):
        import subprocess

        def git(*args):
            return subprocess.run(["git", "-C", self.root, "-c", "user.name=T", "-c", "user.email=t@example.invalid"]
                                  + list(args), capture_output=True, text=True, check=True).stdout.strip()
        git("init", "-q")
        store.write_file(os.path.join(self.root, "a.py"), "a\n")
        git("add", "-A")
        git("commit", "-q", "-m", "base")
        base = git("rev-parse", "HEAD")
        store.write_file(os.path.join(self.root, ".claude", "temper.config.yaml"), 'autonomy.park-on-touch: ["auth/**"]\n')
        for rel in ("auth/login.py", "auth/token.py", "cart.py"):
            store.write_file(os.path.join(self.root, rel), "x\n")
        git("add", "auth", "cart.py")
        git("commit", "-q", "-m", "change")
        state = {"slug": "run", "route": "full", "request": "r", "findings": [], "base": base}
        facts = dict(finish.facts(self.root, state))
        self.assertEqual((facts["push"], facts["parks"]), ("none", 2))
        self.assertEqual(dict(finish.facts(self.root, dict(state, push=True)))["push"], "one")
        self.assertEqual(dict(finish.facts(self.root, dict(state, push=True, stacked=True)))["push"], "stack")

    def test_after_a_push_the_text_of_the_request_stays_the_text_that_the_server_got(self):
        """A real flake showed it: the end of the run wrote merge-request.md again, with one more minute."""
        from unittest import mock
        text = os.path.join(store.spec_dir(self.root, "run"), finish.TEXT)
        store.write_file(text, "the text of the draft\n")
        with mock.patch.object(finish, "merge_text", return_value="a newer text\n"), \
                mock.patch.object(finish, "summary", return_value="the summary"), \
                mock.patch.object(store, "mark_reported"):
            finish._end(self.root, {"slug": "run", "push": True, "times": []})
            self.assertEqual(open(text).read(), "the text of the draft\n")
            finish._end(self.root, {"slug": "run", "times": []})  # no push: the text of the end
            self.assertEqual(open(text).read(), "a newer text\n")

    def test_fixes_temper_says_when_the_fix_changes_a_line_of_a_run_of_temper(self):
        import subprocess

        def commit(path, text, message):
            store.write_file(os.path.join(self.root, path), text)
            subprocess.run(["git", "-C", self.root, "add", "-A"], check=True)
            subprocess.run(["git", "-C", self.root, "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit",
                            "-q", "-m", message], check=True)
            return subprocess.run(["git", "-C", self.root, "rev-parse", "HEAD"], capture_output=True, text=True,
                                  check=True).stdout.strip()
        subprocess.run(["git", "init", "-q", self.root], check=True)
        commit("cart.py", "LIMIT = 10\nNAME = 'cart'\n", "feat(cart): the limit\n\nMade-with: Temper 0.1.1\nTemper-Run: t-1")
        commit("price.py", "PRICE = 1\n", "the price")
        state = {"route": "bug", "fix_commit": {"commit": commit("price.py", "PRICE = 2\n", "fix: the price")}}
        self.assertEqual(finish.fixes_temper(self.root, state), "no")
        state["fix_commit"]["commit"] = commit("cart.py", "LIMIT = 11\nNAME = 'cart'\n", "fix: the limit")
        self.assertEqual(finish.fixes_temper(self.root, state), "yes")


class Risk(unittest.TestCase):
    """The section Risk of report.md and merge-request.md: from the state, git and the config, with no model."""

    def test_the_risk_of_a_run(self):
        import json
        import subprocess
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)

        def git(*args):
            return subprocess.run(["git", "-C", root, "-c", "user.name=T", "-c", "user.email=t@example.invalid"] +
                                  list(args), capture_output=True, text=True, check=True).stdout.strip()
        git("init", "-q")
        store.write_file(os.path.join(root, ".claude", "temper.config.yaml"), 'autonomy.park-on-touch: ["pay/**"]\n')
        git("add", "-A")
        git("commit", "-q", "-m", "start")
        base = git("rev-parse", "HEAD")
        state = {"slug": "run", "base": base, "findings": [], "acceptance": [], "tasks": [], "check_results": []}
        self.assertEqual(finish.risk_lines(root, state), ["- Temper sees no risk: the run changed no file of "
                                                          "autonomy.park-on-touch and no file that is not a test, no "
                                                          "finding is open or accepted, each check was measured, and no "
                                                          "acceptance test changed."])
        for path in ("pay/card.py", "cart.py", "tests/ac01.sh", "tests/test_cart.py", "tests/test_proof.py",
                     "web/cart.test.js", "tests/test_other.py", "src/test/java/a/LimitTest.java", "limit.py"):
            store.write_file(os.path.join(root, path), "x\n")
        git("add", "-A")
        git("commit", "-q", "-m", "the change")
        store.write_file(os.path.join(root, ".temper", "ledger.jsonl"), json.dumps(
            {"kind": "check", "id": "test", "exit": 0, "files": ["web/cart.test.js"]}) + "\n")
        tasks = [{"test": "python3 -m pytest tests/test_cart.py -k limit"}, {"test": "mvn -q test -Dtest=LimitTest"}]
        state.update(acceptance=[{"path": "tests/ac01.sh"}], tasks=tasks,
                     findings=[{"number": 1, "level": "high", "status": "open", "source": "review",
                                "proof": {"path": "tests/test_proof.py"}},
                               {"number": 2, "level": "low", "status": "accepted", "source": "review"},
                               {"number": 3, "level": "low", "status": "repaired", "source": "review"}],
                     check_results=[{"name": "lint", "result": "not measured"}, {"name": "test", "result": "pass"}],
                     acceptance_changes=[{"path": "tests/ac01.sh", "group": "G2", "files": ["tests/ac01.sh"]}])
        self.assertEqual(finish.risk_lines(root, state), [
            "- Changed files of autonomy.park-on-touch: pay/card.py",
            "- Changed files that are not a test that this run knows: 6 of 9",  # no guess from the words of a command
            "- Findings: open high 1; accepted low 1",
            "- Checks that were not measured: lint",
            "- Acceptance tests that changed: tests/ac01.sh"])


if __name__ == "__main__":
    unittest.main()
