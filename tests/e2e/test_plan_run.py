"""Scenarios of the Plan stage and approval 2, in each of the three samples."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import subprocess
import sys
import unittest

import conversation
from conversation import (PLAN, ROOT, SAMPLES, changed_paths, cli, git_log, make_sample, plan_fixture, remove,
                          reported, write)
from test_start_run import FIXTURES, INTENT, LEARN, REQUEST, SLUG, TYPED, file_in_prompt

PLAN_LINE = "Temper · Plan · agent: plan (opus) · started"
NEW = "Approve: new branch"
CURRENT = "Approve: current branch"
BACK = "Back to the approval"
MORE_2 = ["Change the plan", LEARN, BACK]
MORE_REVIEW = ["Change the plan", "Review the plan", LEARN, BACK]  # no review ran
LEARN_2 = ["Grill me", "Teach me", BACK, "Stop"]
STOP_2 = [("approval-2", "More"), ("approval-2", LEARN), ("approval-2", "Stop")]  # Stop is in the second menu
SMALL = (" Review    not run: a small plan (1 task, 1 group; plan.review auto).\n"
         "           To start it: More > Review the plan.\n")
TO_PLAN = [("approval-1", 1)]
GUARD = os.path.join(ROOT, "plugin", "scripts", "guard_hold.py")
NO_CHECK = PLAN.replace("- Check: `true`\n", "")


def play(*args, **kwargs):
    """Play to the first agent of Build: these scenarios end at approval 2."""
    return conversation.play(*args, until="acceptance", **kwargs)


def git(path, *args):
    out = subprocess.run(["git", "-C", path] + list(args), capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def plans(*texts):
    """Fixtures: the intent, and a plan agent that writes the next text at each start and keeps each prompt."""
    queue, prompts = list(texts), []

    def fixture(path, prompt):
        prompts.append(prompt)
        plan_fixture(path, prompt, queue.pop(0) if len(queue) > 1 else queue[0])
    return dict(FIXTURES, plan=fixture), prompts


def tail(t):
    """The text of the last shows: an approval prints its lines with the action show, then the agent comes with
    its start line."""
    return "\n".join(e[1] for e in t[-4:] if e[0] == "show")


class Plan(object):
    kind = None

    def setUp(self):
        self.base, self.path = make_sample(self.kind)
        self.log = git_log(self.path)
        self.plan = os.path.join(self.path, ".temper", "specs", SLUG, "plan.md")

    def tearDown(self):
        remove(self.base)

    def summary(self, t):
        shows = [e[1] for e in t if e[0] == "show" and "━━ Temper · Plan · done" in e[1]]
        self.assertEqual(len(shows), 1)
        return shows[0]

    def stopped_at_approval_2(self):
        """Play to approval 2, stop there, and return the question that waits."""
        t = play(self.path, FIXTURES, TO_PLAN + STOP_2, request=REQUEST)
        self.assertIn("Temper stopped", tail(t))
        return t, json.loads(cli(self.path, "next").stdout)["ask"]

    def labels(self, ask):
        return [o["label"] for o in ask["options"]]

    def assert_nothing_changed_outside_temper(self):
        self.assertEqual(git_log(self.path), self.log)
        self.assertEqual([p for p in changed_paths(self.path) if not p.startswith(".temper/")], [])

    def test_the_project_rules_win_over_the_config(self):
        """The owner (2026-12-16): the project instructions are the source of truth of the repository. The intent
        declares each rule with its source line; the box of approval 1 names it, the branch takes its form, and the
        baseline runs again with the declared test command before Build."""
        if self.kind != "python":
            self.skipTest("the rules do not depend on the build tool")
        write(self.path, "AGENTS.md", "# Rules\n\nBranch: feature/<user>/<key>_<slug>\n\nTests: run `true`\n")
        git(self.path, "add", "AGENTS.md")
        git(self.path, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "rules")
        git(self.path, "config", "user.email", "ana@example.invalid")
        prompts = []

        def intent_fixture(path, prompt):
            prompts.append(prompt)
            text = INTENT.format(title="Limit the quantity of one item", request=REQUEST).replace(
                "## Constraints\nNone.\n", "## Constraints\nNone.\n\n## Project rules\n"
                "- Branch: `feature/{user}/{key}_{slug}` (source: AGENTS.md:3)\n"
                "- Command test: `true` (source: AGENTS.md:5)\n")
            write(path, file_in_prompt(prompt), text)
        t = play(self.path, dict(FIXTURES, intent=intent_fixture), TO_PLAN + [("approval-2", 1)], request=REQUEST)
        self.assertIn("add the section ## Project rules after Constraints", prompts[0])
        box = " ".join([e[1] for e in t if e[0] == "show" and "━━ Temper · Intent · done" in e[1]][0].split())
        self.assertIn("Project rules Branch feature/{user}/{key}_{slug} (AGENTS.md:3): wins over the default of "
                      "Temper (feature/{key}-{slug}) Command test true (AGENTS.md:5): wins over the config", box)
        self.assertIn("[pass] each project rule has its form and its source", box)
        self.assertEqual(git(self.path, "rev-parse", "--abbrev-ref", "HEAD"), "feature/ana/" + SLUG)
        self.assertIn("Temper · Baseline · runs again with the commands of the project rules (true, AGENTS.md:5) · "
                      "started", "\n".join(e[1] for e in t if e[0] == "show"))

    def test_the_review_of_the_plan(self):
        """A finding that blocks starts the plan agent one more time; the second review goes to the person."""
        fixtures, prompts = plans(PLAN, PLAN)
        reviews = []

        def review(path, prompt):
            reviews.append(prompt)
            first = {"level": "high", "section": "G1", "title": "no metric for a refusal",
                     "claim": "G1 must count each refused 11th unit"}
            later = {"level": "low", "section": "Sources", "title": "the docs folder is not named",
                     "claim": "name the folder docs/"}
            conversation.plan_review_fixture(path, prompt, [first] if len(reviews) == 1 else [later])
        fixtures["plan-review"] = review
        self.config("plan.review: always\n")
        t = play(self.path, fixtures, TO_PLAN + [("approval-2", 2)], request=REQUEST)
        agents = [e[1] for e in t if e[0] == "agent"]
        self.assertEqual(agents[agents.index("plan"):], ["plan", "plan-review", "plan", "plan-review", "acceptance"])
        self.assertIn(("show", "Temper · Plan · review of the plan · agent: review (opus) · started"), t)
        self.assertIn("route: plan", reviews[0])
        self.assertIn("G1 must count each refused 11th unit", prompts[1])
        self.assertIn("This is the review after the plan agent changed the plan", reviews[1])
        found = [e[1] for e in t if e[0] == "show" and "━━ Temper · Plan · review of the plan" in e[1]]
        self.assertEqual(len(found), 1)  # the findings of the first review, before the repair (a real run)
        self.assertIn(" Blocks    [high] G1: no metric for a refusal", found[0])
        self.assertIn("The plan agent changes the plan for 1 blocking finding", found[0])
        self.assertIn(("show", "Temper · Plan · repair for 1 blocking finding of the review · agent: plan (opus) "
                               "· started"), t)
        self.assertIn(("show", "Temper · Plan · second review of the plan · agent: review (opus) · started"), t)
        box = self.summary(t)
        self.assertIn("The first review found 1", box)
        self.assertIn("[low] Sources: the docs folder is not named", box)
        self.assertNotIn("no metric for a refusal", box)


    def test_an_open_high_finding_of_the_second_review_asks_before_approval(self):
        """FD (a real run): the second review found a new high finding, and approval 2 came with it as a note only.
        Now plan-decide names it first, with no third start of the plan agent."""
        fixtures, prompts = plans(PLAN, PLAN)
        reviews = []

        def review(path, prompt):
            reviews.append(prompt)
            first = {"level": "high", "section": "G1", "title": "no metric for a refusal", "claim": "count it"}
            later = {"level": "high", "section": "T1", "title": "gate step calls bare mvn", "claim": "use ./mvnw"}
            conversation.plan_review_fixture(path, prompt, [first] if len(reviews) == 1 else [later])
        fixtures["plan-review"] = review
        self.config("plan.review: always\n")
        t = play(self.path, fixtures, TO_PLAN + [("plan-decide", "Go to my approval"), ("approval-2", 2)],
                 request=REQUEST)
        agents = [e[1] for e in t if e[0] == "agent"]
        self.assertEqual(agents[agents.index("plan"):], ["plan", "plan-review", "plan", "plan-review", "acceptance"])
        asks = [e for e in t if e[0] == "ask"]
        self.assertEqual([a[1] for a in asks[-2:]], ["plan-decide", "approval-2"])
        self.assertEqual(asks[-2][2], ["Change the intent", "Go to my approval", "Stop"])
        shows = "\n".join(e[1] for e in t if e[0] == "show")
        self.assertIn("[high] T1: gate step calls bare mvn", shows)

    def test_a_finding_that_only_the_person_can_settle_asks_the_person_not_the_plan_agent(self):
        """A blocking finding with decide: person goes to the question plan-decide, with its box first, and the
        plan agent does not start for it. Change the intent starts the intent agent with the finding and the typed
        text, then approval 1, then a new plan with its own review (a real run, 2026-12-14)."""
        fixtures, prompts = plans(PLAN, PLAN)
        reviews, intents = [], []
        person = {"level": "high", "section": "G1", "title": "AC-02 needs a change of the intent",
                  "claim": "AC-02 asks for one unit for each product; only the person can change it",
                  "decide": "person"}

        def review(path, prompt):
            reviews.append(prompt)
            conversation.plan_review_fixture(path, prompt, [person] if len(reviews) == 1 else [])

        def intent_again(path, prompt):
            intents.append(prompt)
            FIXTURES["intent"](path, prompt)
        fixtures.update({"plan-review": review, "intent": intent_again})
        self.config("plan.review: always\n")
        t = play(self.path, fixtures, TO_PLAN + [("plan-decide", 1), ("plan-decide", "AC-02: one product per order"),
                                                  ("approval-1", 1), ("approval-2", 2)], request=REQUEST)
        agents = [e[1] for e in t if e[0] == "agent"]
        self.assertEqual(agents, ["intent", "plan", "plan-review", "intent", "plan", "plan-review", "acceptance"])
        asks = [e for e in t if e[0] == "ask" and e[1] == "plan-decide"]
        self.assertEqual(asks[0][2], ["Change the intent", "Let the plan agent choose", "Go to my approval", "Stop"])
        self.assertIsNone(asks[1][2])  # the typed text of the change
        box = [e[1] for e in t if e[0] == "show" and "━━ Temper · Plan · review of the plan" in e[1]][0]
        self.assertIn(" Blocks    [high] G1: AC-02 needs a change of the intent\n             (needs your decision)", box)
        self.assertIn("AC-02 asks for one unit for each product", intents[1])
        self.assertIn("AC-02: one product per order", intents[1])
        self.assertEqual(len(prompts), 2)  # the plan agent did not start for the finding
        with open(os.path.join(self.path, ".temper", "state.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["plan_reviews"][0]["decided"], "Change the intent")

    def test_the_first_review_of_a_new_plan_is_not_the_second_and_go_to_my_approval_goes_on(self):
        """After Change the intent, the new plan has its own first review: its box says "review of the plan", as its
        start line does, not "second review" (the count of all reviews was 2). Go to my approval goes to approval 2
        with no agent start; Stop at plan-decide saves the run at that question."""
        fixtures, prompts = plans(PLAN, PLAN)
        person = {"level": "high", "section": "G1", "title": "only you can settle it", "claim": "choose A or B",
                  "decide": "person"}
        fixtures.update({"plan-review": lambda path, prompt: conversation.plan_review_fixture(path, prompt, [person]),
                         "intent": FIXTURES["intent"]})
        self.config("plan.review: always\n")
        t = play(self.path, fixtures, TO_PLAN + [("plan-decide", 1), ("plan-decide", "choose A"), ("approval-1", 1),
                                                  ("plan-decide", "Go to my approval"), ("approval-2", "More"),
                                                  ("approval-2", "Grill me, Teach me or Stop"), ("approval-2", "Stop")],
                 request=REQUEST)
        boxes = [e[1].splitlines()[0] for e in t if e[0] == "show" and "━━ Temper · Plan · " in e[1]
                 and "review of the plan · " in e[1].splitlines()[0]]
        self.assertEqual(boxes, ["━━ Temper · Plan · review of the plan · 1 finding ━━"] * 2)
        starts = [e[1] for e in t if e[0] == "show" and "agent: review (opus) · started" in e[1]]
        self.assertEqual(starts, ["Temper · Plan · review of the plan · agent: review (opus) · started"] * 2)
        agents = [e[1] for e in t if e[0] == "agent"]
        self.assertEqual(agents, ["intent", "plan", "plan-review", "intent", "plan", "plan-review"])  # no more start
        self.assertEqual([e[1] for e in t if e[0] == "ask"][-3:], ["approval-2"] * 3)
        with open(os.path.join(self.path, ".temper", "state.json"), encoding="utf-8") as f:
            state = json.load(f)
        self.assertEqual([t["event"] for t in state["times"][-2:]], ["stopped", "paused"])  # paused: run_end
        self.assertEqual(state["times"][-2]["id"], "approval-2")
        self.assertEqual(state["plan_reviews"][-1]["decided"], "Go to my approval")

    def test_stop_at_plan_decide_keeps_the_question(self):
        fixtures, _ = plans(PLAN)
        person = {"level": "high", "section": "G1", "title": "only you", "claim": "choose", "decide": "person"}
        fixtures["plan-review"] = lambda path, prompt: conversation.plan_review_fixture(path, prompt, [person])
        self.config("plan.review: always\n")
        play(self.path, fixtures, TO_PLAN + [("plan-decide", "Stop")], request=REQUEST)
        with open(os.path.join(self.path, ".temper", "state.json"), encoding="utf-8") as f:
            state = json.load(f)
        self.assertEqual([t["event"] for t in state["times"][-2:]], ["stopped", "paused"])  # paused: run_end
        self.assertEqual(state["times"][-2]["id"], "plan-decide")
        t = play(self.path, fixtures, [("plan-decide", "Go to my approval"), ("approval-2", "More"),
                                       ("approval-2", "Grill me, Teach me or Stop"), ("approval-2", "Stop")])
        self.assertEqual([e[1] for e in t if e[0] == "ask"], ["plan-decide"] + ["approval-2"] * 3)

    def test_let_the_plan_agent_choose_writes_the_choice_and_the_summary_shows_it_first(self):
        """Let the plan agent choose: the plan agent gets the blocking findings and the rule to write each choice in
        the section Choices; the summary of Plan has the row Decide first."""
        chosen = PLAN.replace("## Scenarios", "## Choices\n- [design]: One guard for each order and product: the intent "
                                               "leaves it open.\n\n## Scenarios")
        fixtures, prompts = plans(PLAN, chosen)
        person = {"level": "high", "section": "G1", "title": "two designs", "claim": "choose a guard key",
                  "decide": "person"}
        low = {"level": "low", "section": "G1", "title": "a log line", "claim": "log the refusal"}
        reviews = []

        def review(path, prompt):
            reviews.append(prompt)
            conversation.plan_review_fixture(path, prompt, [person, low] if len(reviews) == 1 else [])
        fixtures["plan-review"] = review
        self.config("plan.review: always\n")
        t = play(self.path, fixtures, TO_PLAN + [("plan-decide", 2), ("approval-2", 2)], request=REQUEST)
        self.assertIn("section Choices", prompts[1])
        self.assertIn("choose a guard key", prompts[1])
        self.assertNotIn("log the refusal", prompts[1])  # a note below review.block-on does not go to the plan agent
        box = self.summary(t)
        self.assertIn(" Decide    One guard for each order and product", box)
        self.assertIn("you let the plan agent choose for: [high] G1: two", box)
        self.assertLess(box.index(" Decide"), box.index(" Flow"))

    def test_a_review_of_the_plan_that_fails_two_times_can_go_on(self):
        """The review of the plan only advises: after two starts of the wrong form, the person can go on."""
        def review(path, prompt):
            target = conversation.plan_review_path(prompt)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "w", encoding="utf-8") as f:
                f.write('{"findings": "none"}')
        fixtures = dict(FIXTURES, **{"plan-review": review})
        self.config("plan.review: always\n")
        t = play(self.path, fixtures, TO_PLAN + [("agent-failed", "Go on with no review"), ("approval-2", 2)], request=REQUEST)
        self.assertIn(("ask", "agent-failed", ["Try again", "Go on with no review", "Check my changed files", "Stop"]), t)
        self.assertIn(("ask", "approval-2", [NEW, CURRENT, "See it", "More"]), t)

    def test_summary_and_approval_2(self):
        t = play(self.path, FIXTURES, TO_PLAN + [("approval-2", 2)], request=REQUEST)
        self.assertIn(("show", PLAN_LINE), t)
        self.assertIn(("ask", "approval-2", [NEW, CURRENT, "See it", "More"]), t)
        summary = self.summary(t)
        check = reported(self.path, "- Check: `true`")[len("- Check: `"):-1]  # Maven, Gradle: with a report
        for part in ("━━ Temper · Plan · done ━━\n", " Stage 2 of 6      agent: plan (opus) ",
                     " Made      .temper/specs/%s/plan.md: 1 group, 1 task, 2 files" % SLUG,
                     " Checks    [pass] each task has files and a test command",
                     "           [pass] each criterion has a scenario and a group",
                     "           [pass] each file is in one group",
                     "           [pass] each group has a check command",
                     " Flow      G1 the limit in the cart\n              T1 an 11th unit fails (2 files)\n"
                     "              check: %s\n              completes AC-01, AC-02\n" % check,
                     " Proves    2 scenarios for 2 criteria, 0 by hand\n",
                     " Baseline  "):
            self.assertIn(part, summary)
        end = tail(t)
        for part in ("You approved the plan of %s." % SLUG, "The branch: main, the current branch.",
                     "The commit gate is installed", "Temper · Build · G1 · acceptance tests · agent: acceptance (sonnet)"):
            self.assertIn(part, end)
        self.assertEqual(git(self.path, "branch", "--show-current"), "main")
        self.assert_nothing_changed_outside_temper()
        with open(self.plan, encoding="utf-8") as f:
            self.assertIn("- Status: approved", f.read())

    def test_sources_in_the_summary(self):
        t = play(self.path, FIXTURES, TO_PLAN + [("approval-2", 2)], request=REQUEST)
        self.assertNotIn(" Missing ", self.summary(t))
        self.assertNotIn("cart/: the cart and its tests", self.summary(t))
        self.assertIn("[pass] each source of the plan is confirmed", self.summary(t))

    def test_a_source_that_is_not_confirmed_goes_back_to_the_plan_agent(self):
        """A real run (2026-12-08): the plan listed a field of an outside API as missing, and the code used a guess."""
        gap = PLAN + "- the ticket CART-12 [unconfirmed]: the error text that support wants (no access)\n"
        fixtures, prompts = plans(gap, PLAN)
        t = play(self.path, fixtures, TO_PLAN + [("approval-2", 2)], request=REQUEST)
        self.assertEqual(len(prompts), 2)
        self.assertIn("Sources has a source that is not confirmed: \"the ticket CART-12\"",
                      prompts[1])
        self.assertIn("[pass] each source of the plan is confirmed", self.summary(t))

    def test_a_source_that_stays_unconfirmed_asks_after_two_starts(self):
        """The loop is bounded: two starts of the plan agent, then the question agent-failed."""
        gap = PLAN + "- the shape of the rates field [unconfirmed]: needed for the cap\n"
        fixtures, prompts = plans(gap)
        t = play(self.path, fixtures, TO_PLAN + [("agent-failed", "Stop")], request=REQUEST)
        self.assertEqual(len(prompts), 2)
        self.assertIn(("ask", "agent-failed", ["Try again", "Check my changed files", "Stop"]), t)
        self.assertNotIn("approval-2", [e[1] for e in t if e[0] == "ask"])

    def test_the_overview_in_plan_md(self):
        play(self.path, FIXTURES, TO_PLAN + [("approval-2", 2)], request=REQUEST)
        with open(self.plan, encoding="utf-8") as f:
            text = f.read()
        check = reported(self.path, "- Check: `true`")[len("- Check: `"):-1]  # Maven, Gradle: with a report
        self.assertIn("## Overview\n\nTemper drew this from the groups below.\n\n```text\n"
                      "G1 the limit in the cart\n   T1 an 11th unit fails (2 files)\n   check: %s\n   completes AC-01, "
                      "AC-02\n" % check +
                      "```\n\n```mermaid\nflowchart TD\n"
                      '  subgraph G1["G1 the limit in the cart"]\n    T1["T1 an 11th unit fails"]\n  end\n', text)
        self.assertLess(text.index("## Overview"), text.index("## Groups"))

    def test_registered_file_in_a_group(self):
        registered = PLAN.replace("`cart/limit.txt`, `tests/limit_test.txt`\n- Check",
                                  "`cart/limit.txt`, `tests/limit_test.txt`, `tests/list.txt`\n- Check")
        fixtures, _ = plans(registered)
        t = play(self.path, fixtures, TO_PLAN + [("approval-2", 2)], request=REQUEST)
        self.assertIn("1 group, 1 task, 3 files", self.summary(t))
        with open(os.path.join(ROOT, "plugin", "agents", "plan.md"), encoding="utf-8") as f:
            brief = " ".join(f.read().split())
        self.assertIn("A file that a new file must be registered in (an index, a list of tests, a list of "
                      "modules, a route table) is a file of the group that needs it first.", brief)

    def test_branch_options_order(self):
        git(self.path, "checkout", "-q", "-b", "work")
        t = play(self.path, FIXTURES, TO_PLAN + [("approval-2", 2)], request=REQUEST)
        self.assertIn(("ask", "approval-2", [CURRENT, NEW, "See it", "More"]), t)
        self.assertIn("The branch: feature/%s, made from main (there is no remote origin)." % SLUG, tail(t))
        self.assertEqual(git(self.path, "branch", "--show-current"), "feature/" + SLUG)
        self.assertEqual(git(self.path, "rev-parse", "HEAD"), git(self.path, "rev-parse", "main"))

    def test_no_origin(self):
        t = play(self.path, FIXTURES, TO_PLAN + [("approval-2", 1)], request=REQUEST)
        self.assertIn("made from main (there is no remote origin)", tail(t))
        self.assertEqual(git(self.path, "branch", "--show-current"), "feature/" + SLUG)
        self.assertEqual(git_log(self.path), self.log)

    def test_new_branch_from_origin(self):
        bare = os.path.join(self.base, "origin.git")
        other = os.path.join(self.base, "other")
        git(self.base, "clone", "-q", "--bare", self.path, bare)
        git(self.path, "remote", "add", "origin", bare)
        git(self.base, "clone", "-q", bare, other)
        git(other, "-c", "user.name=o", "-c", "user.email=o@example.invalid", "commit", "-q", "--allow-empty",
            "-m", "a commit of someone else")
        git(other, "push", "-q", "origin", "main")
        local_main = git(self.path, "rev-parse", "main")
        t = play(self.path, FIXTURES, TO_PLAN + [("approval-2", 1)], request=REQUEST)
        self.assertIn("The branch: feature/%s, made from origin/main." % SLUG, tail(t))
        self.assertEqual(git(self.path, "log", "-1", "--format=%s"), "a commit of someone else")
        self.assertEqual(git(self.path, "rev-parse", "main"), local_main)

    def test_branch_that_exists(self):
        git(self.path, "branch", "feature/" + SLUG)
        t = play(self.path, FIXTURES, TO_PLAN + [("approval-2", 1)], request=REQUEST)
        self.assertIn(("ask", "approval-2", [NEW, CURRENT, "See it", "More"]), t)
        self.assertIn("feature/%s-2" % SLUG, tail(t))
        self.assertEqual(git(self.path, "branch", "--show-current"), "feature/%s-2" % SLUG)

    def test_a_ticket_key_names_the_branch(self):
        request = "ABC-123 " + REQUEST
        play(self.path, FIXTURES, TO_PLAN + [("approval-2", 1)], request=request)
        self.assertEqual(git(self.path, "branch", "--show-current"), "feature/ABC-123-limit-the-quantity-of-one-item")

    def test_the_slug_and_the_branch_come_from_the_title(self):
        """The words of the request give no slug (a real run, 2026-12-15): the title of intent.md gives it at the
        first check, before approval 1. The branch keeps the ticket key."""
        play(self.path, FIXTURES, TO_PLAN + [("approval-2", 1)],
             request="implement ABC-1 (don't look at the other branch)")
        self.assertEqual(os.listdir(os.path.join(self.path, ".temper", "specs")), ["abc-1-" + SLUG])  # the key first
        self.assertEqual(git(self.path, "branch", "--show-current"), "feature/ABC-1-" + SLUG)

    def test_a_typed_branch_name(self):
        questions = []
        t = play(self.path, FIXTURES, TO_PLAN + [("approval-2", "branch: bad..name"),
                                                 ("approval-2", "branch: feature/my-limit"), ("approval-2", 1)],
                 request=REQUEST, questions=questions)
        self.assertIn(("refused", "Temper: bad..name is not a valid branch name. The question waits."), t)
        asks = [e for e in t if e[0] == "ask"]
        self.assertEqual([a[1] for a in asks], ["approval-1", "approval-2", "approval-2", "approval-2"])
        self.assertIn("The new branch: feature/my-limit.", tail(t) + "\n".join(e[1] for e in t if e[0] == "show"))
        self.assertEqual(git(self.path, "branch", "--show-current"), "feature/my-limit")
        with open(os.path.join(self.path, ".temper", "state.json"), encoding="utf-8") as f:
            answers = [a["answer"] for a in json.load(f)["answers"]]
        self.assertIn("typed text: branch: feature/my-limit", answers)

    def test_a_typed_branch_name_that_exists_is_refused(self):
        git(self.path, "branch", "feature/taken")
        t = play(self.path, FIXTURES, TO_PLAN + [("approval-2", "branch: feature/taken"), ("approval-2", 2)],
                 request=REQUEST)
        self.assertIn(("refused", "Temper: a branch feature/taken exists already. The question waits."), t)
        self.assertEqual(git(self.path, "branch", "--show-current"), "main")

    def test_dirty_tree(self):
        with open(os.path.join(self.path, "REQUESTS.md"), "a", encoding="utf-8") as f:
            f.write("\nA change of the person.\n")
        _, ask = self.stopped_at_approval_2()
        self.assertEqual(self.labels(ask), [CURRENT, "See it", "More"])
        self.assertEqual(ask["options"][0]["description"],
                         "Build on the current branch main. Temper makes its commits on main.")
        self.assertIn("A new branch is not offered: tracked files have changes that are not committed "
                      "(REQUESTS.md).", ask["question"])

    def test_park_on_touch_named(self):
        write(self.path, ".claude/temper.config.yaml", 'autonomy.park-on-touch: ["cart/**"]\n')
        t, ask = self.stopped_at_approval_2()
        self.assertIn(" Protected cart/limit.txt: a path of autonomy.park-on-touch\n", self.summary(t))
        self.assertIn("The plan changes paths of autonomy.park-on-touch: cart/limit.txt.", ask["question"])

    def test_no_file_changes_before_the_click(self):
        _, ask = self.stopped_at_approval_2()
        self.assertIn("From here, Temper writes project files and makes local commits on the branch. "
                      "Nothing is pushed.", ask["question"])
        self.assertEqual(ask["options"][0]["description"],
                         "Build on a new branch feature/%s, from the updated main. Temper runs git fetch origin; "
                         "your local main does not change." % SLUG)
        self.assert_nothing_changed_outside_temper()
        with open(os.path.join(self.path, ".temper", "state.json"), encoding="utf-8") as f:
            self.assertTrue(json.load(f)["hold"])
        self.assertEqual(git(self.path, "branch", "--list", "feature/*"), "")
        self.assertEqual(subprocess.run(["git", "-C", self.path, "config", "core.hooksPath"],
                                        capture_output=True).returncode, 1)
        self.assertEqual(self.hold_answer(), "deny")
        self.assertEqual(cli(self.path, "answer", "approval-2", "1").returncode, 0)
        with open(os.path.join(self.path, ".temper", "state.json"), encoding="utf-8") as f:
            state = json.load(f)
        self.assertEqual((state["hold"], state["branch"]), (False, "feature/" + SLUG))
        self.assertIsNone(self.hold_answer())
        end = json.loads(cli(self.path, "next").stdout)
        self.assertIn("The commit gate is installed", end["show"])
        self.assertTrue(git(self.path, "config", "core.hooksPath").endswith("temper-hooks"))

    def hold_answer(self):
        """The answer of the write hold to a write of a project file: "deny" or None."""
        data = json.dumps({"cwd": self.path, "tool_name": "Write", "tool_input": {"file_path": "REQUESTS.md"}})
        out = subprocess.run([sys.executable, "-I", GUARD], input=data, capture_output=True, text=True).stdout
        return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out.strip() else None

    def test_a_hook_of_the_person_is_not_changed(self):
        hook = os.path.join(self.path, ".git", "hooks", "pre-commit")
        with open(hook, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(hook, 0o755)
        t = play(self.path, FIXTURES, TO_PLAN + [("approval-2", 2)], request=REQUEST)
        with open(hook, encoding="utf-8") as f:
            self.assertEqual(f.read(), "#!/bin/sh\nexit 0\n")
        self.assertIn("add this line to your pre-commit hook", tail(t))
        self.assertEqual(subprocess.run(["git", "-C", self.path, "config", "core.hooksPath"],
                                        capture_output=True).returncode, 1)

    def test_change_the_plan(self):
        fixtures, prompts = plans(PLAN)
        t = play(self.path, fixtures, TO_PLAN + [("approval-2", "More"), ("approval-2", "Change the plan"), ("approval-2", TYPED),
                                                 ("approval-2", 2)], request=REQUEST)
        asks = [e for e in t if e[0] == "ask"]
        self.assertEqual(asks[1:4], [("ask", "approval-2", [NEW, CURRENT, "See it", "More"]),
                                     ("ask", "approval-2", MORE_REVIEW), ("ask", "approval-2", None)])
        self.assertEqual(len(prompts), 2)
        self.assertIn("<<<\n%s\n>>>" % TYPED, prompts[1])
        self.assertIn("Change plan.md for it", prompts[1])

    def test_typed_text_at_approval_2_counts_as_change(self):
        fixtures, prompts = plans(PLAN)
        play(self.path, fixtures, TO_PLAN + [("approval-2", "Split G1 in two groups."), ("approval-2", 2)],
             request=REQUEST)
        self.assertIn("Split G1 in two groups.", prompts[1])

    def test_see_it_and_skills_then_the_same_approval(self):
        t = play(self.path, FIXTURES, TO_PLAN + [("approval-2", "See it"), ("see", "Publish it"),
                                                 ("see", "the wiki of the team"), ("approval-2", "More"),
                                                 ("approval-2", LEARN), ("approval-2", "Grill me"), ("approval-2", 2)],
                 request=REQUEST)
        page = ".temper/specs/%s/pictures/index.html" % SLUG
        share = t.index(("share", page, "the wiki of the team"))
        self.assertEqual(t[share - 3:share], [("open", page), ("ask", "see", ["Back to the approval",
                                                                              "Make a video (15 s)", "Publish it",
                                                                              "Stop"]), ("ask", "see", None)])
        self.assertEqual(t[share + 1], ("show", "The page of the change: %s" % os.path.join(self.path, page)))
        self.assertIn(("skill", "grill-me"), t)
        for name in ("today.mmd", "after.mmd", "steps.mmd"):  # plan.md exists: the view of the steps too
            self.assertTrue(os.path.exists(os.path.join(self.path, ".temper", "specs", SLUG, "pictures", name)), name)

    def agents(self, t):
        return [e[1] for e in t if e[0] == "agent"]

    def counted(self):
        """Fixtures with a clean review of the plan that the transcript records as the agent plan-review."""
        return dict(FIXTURES, **{"plan-review": conversation.plan_review_fixture})

    def plan_boxes(self, t):
        return [e[1] for e in t if e[0] == "show" and "━━ Temper · Plan " in e[1]]

    def test_a_small_plan_has_no_review_by_itself(self):
        """plan.review auto: a plan of 1 task and 1 group goes to approval 2 with no start of the review agent."""
        t = play(self.path, self.counted(), TO_PLAN + STOP_2, request=REQUEST)
        self.assertNotIn("plan-review", self.agents(t))
        self.assertIn(SMALL, self.summary(t))
        self.assertIn(("ask", "approval-2", MORE_REVIEW), t)
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.plan), "plan-review.json")))

    def test_a_plan_with_a_protected_path_has_a_review_by_itself(self):
        self.config('autonomy.park-on-touch: ["cart/**"]\n')
        t = play(self.path, self.counted(), TO_PLAN + STOP_2, request=REQUEST)
        self.assertIn("plan-review", self.agents(t))
        self.assertIn(" Review    the review agent read the plan: no finding\n", self.summary(t))
        self.assertIn(("ask", "approval-2", MORE_2), t)  # the review ran: More has no Review the plan

    def test_plan_review_never(self):
        self.config("plan.review: never\n")
        t = play(self.path, self.counted(), TO_PLAN + [("approval-2", 2)], request=REQUEST)
        self.assertNotIn("plan-review", self.agents(t))
        self.assertIn(" Review    not run: plan.review is never. To start it: More > Review\n"
                      "           the plan.\n", self.summary(t))

    def test_review_the_plan_from_more(self):
        """More > Review the plan: the review agent runs, then approval 2 comes again with its findings."""
        def review(path, prompt):
            conversation.plan_review_fixture(path, prompt, [{"level": "low", "section": "Sources",
                                                             "title": "the docs folder is not named",
                                                             "claim": "name the folder docs/"}])
        fixtures = dict(FIXTURES, **{"plan-review": review})
        t = play(self.path, fixtures, TO_PLAN + [("approval-2", "More"), ("approval-2", "Review the plan"), ("approval-2", 2)],
                 request=REQUEST)
        self.assertEqual(self.agents(t)[self.agents(t).index("plan"):], ["plan", "plan-review", "acceptance"])
        first, second = self.plan_boxes(t)
        self.assertIn(SMALL, first)
        self.assertIn(" Review    [low] Sources: the docs folder is not named\n", second)
        asks = [e for e in t if e[0] == "ask"]
        self.assertEqual(asks[1:4], [("ask", "approval-2", [NEW, CURRENT, "See it", "More"]),
                                     ("ask", "approval-2", MORE_REVIEW),
                                     ("ask", "approval-2", [NEW, CURRENT, "See it", "More"])])

    def test_grill_me_or_teach_me(self):
        t = play(self.path, self.counted(), TO_PLAN + [("approval-2", "More"), ("approval-2", LEARN),
                                                 ("approval-2", "Teach me")] + STOP_2, request=REQUEST)
        self.assertIn(("ask", "approval-2", LEARN_2), t)
        self.assertIn(("skill", "teach-me"), t)
        self.assertNotIn("plan-review", self.agents(t))

    def test_a_changed_plan_is_not_reviewed_again(self):
        """plan.review always reviews the first plan; after More > Change the plan, no review runs by itself."""
        self.config("plan.review: always\n")
        fixtures, prompts = plans(PLAN)
        fixtures["plan-review"] = conversation.plan_review_fixture
        t = play(self.path, fixtures, TO_PLAN + [("approval-2", "More"), ("approval-2", "Change the plan"), ("approval-2", TYPED),
                                                 ("approval-2", 2)], request=REQUEST)
        self.assertEqual(self.agents(t)[self.agents(t).index("plan"):],
                         ["plan", "plan-review", "plan", "acceptance"])
        self.assertIn(" Review    not run again for the changed plan. To start it: More >\n", self.plan_boxes(t)[-1])

    def config(self, text):
        write(self.path, ".claude/temper.config.yaml", text)

    def test_waits_for_the_baseline(self):
        # The baseline ends only after Temper starts to wait for it (the step plan-ready is on disk), on a slow
        # machine too: a fixed sleep after the review of the plan failed under load.
        slow = "until grep -Eq '\"step\": ?\"plan-ready\"' .temper/state.json; do sleep 0.1; done; sleep 1"
        self.config("plan.review: always\ncheck.commands:\n  test: %s\n" % slow)
        t = play(self.path, FIXTURES, TO_PLAN + [("approval-2", 2)], request=REQUEST)
        shows = [e[1] for e in t if e[0] == "show" and "━━ Temper · Plan · done" in e[1]]
        line = "Temper · Baseline · waits for your project's tests (%s) · started" % slow
        self.assertTrue(shows[0].startswith(line + "\n━━ Temper · Plan · done ━━"), shows[0])
        self.assertEqual(t[t.index(("show", shows[0])) + 1][:2], ("ask", "approval-2"))
        self.assertIn(" Baseline  your project's tests passed before any change", shows[0])
        self.assertNotIn("baseline", [e[1] for e in t if e[0] == "ask"])

    def test_red_baseline_question(self):
        self.config("check.commands:\n  test: echo 'FAIL: one'; exit 1\n")
        t = play(self.path, FIXTURES, TO_PLAN + [("baseline", 1), ("approval-2", 2)], request=REQUEST)
        asks = [e for e in t if e[0] == "ask"]
        self.assertEqual(asks[1:], [("ask", "baseline", ["Go on", "Stop"]),
                                    ("ask", "approval-2", [NEW, CURRENT, "See it", "More"])])
        summary = self.summary(t)
        self.assertEqual(t[t.index(asks[1]) - 1], ("show", summary))  # printed alone, before the question
        self.assertEqual(t[t.index(asks[2]) - 1][0], "ask")
        self.assertIn("You approved the plan", tail(t))

    def test_a_command_that_was_not_found_offers_to_run_it_again(self):
        """A real run (2026-12-24): the baseline ran before the dependencies were there (exit 127), and it was never
        measured again."""
        self.config("check.commands:\n  test: test -f .temper/deps && exit 0; touch .temper/deps; exit 127\n")
        questions = []
        t = play(self.path, FIXTURES, TO_PLAN + [("baseline", 1), ("approval-2", 2)], request=REQUEST,
                 questions=questions)
        asks = [e for e in t if e[0] == "ask"]
        self.assertEqual([a[1:] for a in asks[1:3]], [("baseline", ["Run it again", "Go on", "Stop"]),
                                                    ("approval-2", [NEW, CURRENT, "See it", "More"])])
        self.assertTrue(questions[1].startswith("The command was not found (exit 127): install the dependencies of "
                                                "the project (for example npm ci), then choose Run it again."),
                        questions[1])
        with open(os.path.join(self.path, ".temper", "baseline.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["status"], "passed")

    def test_give_a_command(self):
        self.config("check.commands:\n  test: echo 'FAIL: one'; exit 1\n")
        t = play(self.path, FIXTURES, TO_PLAN + [("baseline", "exit 4"), ("baseline", "true"), ("approval-2", 2)],
                 request=REQUEST)
        asks = [e for e in t if e[0] == "ask"]
        self.assertEqual([a[2] for a in asks[1:4]], [["Go on", "Stop"], ["Go on", "Stop"],
                                                     [NEW, CURRENT, "See it", "More"]])
        note = t[t.index(asks[3]) - 1][1]
        self.assertIn("Temper · Baseline · your project's tests passed before any change (true, 0 s)", note)
        self.assertIn("add these lines to .claude/temper.config.yaml:\ncheck.commands:\n  test: true", note)
        with open(os.path.join(self.path, ".temper", "baseline.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["command"], "true")

    def test_a_failing_plan_goes_back_to_its_agent(self):
        fixtures, prompts = plans(NO_CHECK, PLAN)
        t = play(self.path, fixtures, TO_PLAN + [("approval-2", 2)], request=REQUEST)
        self.assertEqual(len(prompts), 2)
        self.assertIn("- G1 has no check command (- Check: ...)", prompts[1])
        self.assertIn("[pass] each group has a check command", self.summary(t))

    def test_a_plan_that_fails_two_times_asks_agent_failed(self):
        fixtures, _ = plans(NO_CHECK)
        t = play(self.path, fixtures, TO_PLAN + [("agent-failed", "Stop")], request=REQUEST)
        self.assertIn(("ask", "agent-failed", ["Try again", "Check my changed files", "Stop"]), t)
        self.assertNotIn("approval-2", [e[1] for e in t if e[0] == "ask"])
        self.assert_nothing_changed_outside_temper()


for _kind in SAMPLES:
    _name = "Plan" + _kind.capitalize()
    globals()[_name] = type(_name, (Plan, unittest.TestCase), {"kind": _kind})


if __name__ == "__main__":
    unittest.main()
