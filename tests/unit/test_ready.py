"""ready.py: the items of "ready" that the facts of the host decide."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import sys
import unittest

from clihelp import ROOT

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import ready  # noqa: E402


def facts(**change):
    base = {"tool": "gh", "id": 7, "url": "u", "state": "open", "draft": True, "head": "abc", "base": "main",
            "conflict": False, "update": False, "checks": [{"name": "tests", "state": "pass"}],
            "threads": [], "comments": []}
    base.update(change)
    return base


class HostItems(unittest.TestCase):
    def states(self, f, head_at=100, names=()):
        return {n: s for n, (s, _) in ready.host_items(f, head_at, names).items()}

    def test_no_facts_is_not_measured_and_never_pass(self):
        self.assertEqual(set(self.states(None).values()), {"not measured"})
        self.assertEqual(sorted(self.states(None)), list(ready.HOST_ITEMS))

    def test_a_clean_draft_fails_only_the_draft_item(self):
        self.assertEqual(self.states(facts()), {1: "pass", 2: "fail", 3: "pass", 4: "pass", 5: "pass", 6: "pass",
                                                8: "pass", 11: "not applicable"})

    def test_a_fact_that_the_host_did_not_give_is_not_measured(self):
        got = self.states(facts(state=None, conflict=None, update=None, checks=None, threads=None, comments=None))
        self.assertEqual(got, {1: "not measured", 2: "fail", 3: "not measured", 4: "not measured",
                               5: "not measured", 6: "not measured", 8: "not measured", 11: "not measured"})

    def test_a_closed_or_merged_request_fails(self):
        self.assertEqual(ready.host_items(facts(state="merged"), 1)[1], ("fail", "the request is merged"))

    def test_a_failed_check_and_a_check_that_waits_are_two_items(self):
        checks = [{"name": "tests", "state": "fail"}, {"name": "lint", "state": "pending"},
                  {"name": "deploy", "state": "manual"}, {"name": "docs", "state": "pass"}]
        got = ready.host_items(facts(checks=checks), 1)
        self.assertEqual(got[3], ("fail", "failed: tests"))
        self.assertEqual(got[4], ("fail", "lint waits; deploy waits for a person to start it"))

    def test_a_conflict_and_an_update_fail(self):
        got = ready.host_items(facts(conflict=True, update=True), 1)
        self.assertEqual((got[5][0], got[6][0]), ("fail", "fail"))
        self.assertIn("main", got[5][1])

    def test_an_open_thread_fails_and_names_who(self):
        threads = [{"id": "1", "resolved": False, "author": "ann", "bot": False, "path": "a.py"},
                   {"id": "2", "resolved": False, "author": "scan", "bot": True, "path": "a.py"},
                   {"id": "3", "resolved": False, "author": "lint-user", "bot": False, "path": "b.py"},
                   {"id": "4", "resolved": True, "author": "ann", "bot": False, "path": "a.py"}]
        self.assertEqual(ready.host_items(facts(threads=threads), 1)[8], ("fail", "3 open: 2 of a person, 1 of a bot"))
        named = ready.host_items(facts(threads=threads), 1, names=("lint-user",))[8]
        self.assertEqual(named, ("fail", "3 open: 1 of a person, 2 of a bot"))

    def test_the_overview_of_a_bot_must_be_newer_than_the_head(self):
        comments = [{"id": "1", "author": "review-bot", "bot": True, "at": 50},
                    {"id": "2", "author": "ann", "bot": False, "at": 10}]
        self.assertEqual(ready.host_items(facts(comments=comments), 100)[11], ("fail", "older than the head: review-bot"))
        comments.append({"id": "3", "author": "review-bot", "bot": True, "at": 150})
        self.assertEqual(ready.host_items(facts(comments=comments), 100)[11], ("pass", "1 of the head"))
        self.assertEqual(ready.host_items(facts(comments=comments), None)[11][0], "not measured")

    def test_a_bot_that_does_not_review_the_head_in_time_does_not_block(self):
        """A real request (2026-12-22): the review bot replied in threads but wrote no new overview for the head of a
        repair, and Temper waited for it until the end of the wait."""
        comments = [{"id": "1", "author": "review-bot", "bot": True, "at": 50}]
        soon = ready.host_items(facts(comments=comments), 100, now=100 + ready.OVERVIEW_GRACE - 1)[11]
        self.assertEqual(soon, ("fail", "older than the head: review-bot"))
        late = ready.host_items(facts(comments=comments), 100, now=100 + ready.OVERVIEW_GRACE)[11]
        self.assertEqual(late, ("not applicable", "review-bot wrote no overview of the head in %d min"
                                % (ready.OVERVIEW_GRACE // 60)))

    def test_a_comment_of_a_person_is_no_overview(self):
        comments = [{"id": "2", "author": "ann", "bot": False, "at": 10}]
        self.assertEqual(ready.host_items(facts(comments=comments), 100)[11][0], "not applicable")
        self.assertEqual(ready.host_items(facts(comments=comments), 100, names=("ann",))[11][0], "fail")


class Waits(unittest.TestCase):
    def test_a_check_that_waits_is_the_condition(self):
        f = facts(checks=[{"name": "tests", "state": "pending"}])
        self.assertEqual(ready.waits(f, ready.host_items(f, 1)), "the checks end: tests")

    def test_an_old_overview_is_the_condition(self):
        f = facts(comments=[{"id": "1", "author": "b", "bot": True, "at": 5}])
        self.assertEqual(ready.waits(f, ready.host_items(f, 9)), "the review bot reads the head commit")

    def test_a_merge_state_that_the_host_does_not_give_yet_is_a_wait_while_nothing_fails(self):
        f = facts(conflict=None, update=None, draft=True)
        self.assertEqual(ready.waits(f, ready.host_items(f, 1)), ready.MERGE)
        f = facts(conflict=None, checks=[{"name": "tests", "state": "fail"}])
        self.assertIsNone(ready.waits(f, ready.host_items(f, 1)))  # a repair can start: no wait

    def test_a_failed_check_is_no_wait(self):
        f = facts(checks=[{"name": "tests", "state": "fail"}])
        self.assertIsNone(ready.waits(f, ready.host_items(f, 1)))


if __name__ == "__main__":
    unittest.main()
