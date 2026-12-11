"""Scenarios of the Plan stage and approval 2, in each of the three samples."""
import json
import os
import subprocess
import sys
import unittest

import conversation
from conversation import PLAN, ROOT, SAMPLES, changed_paths, cli, git_log, make_sample, plan_fixture, remove
from test_start_run import FIXTURES, REQUEST, SLUG, TYPED

PLAN_LINE = "Temper · Plan · agent: plan (opus) · started"
NEW = "Approve: new branch"
CURRENT = "Approve: current branch"
MORE_2 = ["Change the plan", "Grill me", "Teach me", "Stop"]
MORE_REVIEW = ["Change the plan", "Review the plan", "Grill me or Teach me", "Stop"]  # no review ran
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
        shows = [e[1] for e in t if e[0] == "show" and "━━ Temper · Plan " in e[1]]
        self.assertEqual(len(shows), 1)
        return shows[0]

    def stopped_at_approval_2(self, more=4):
        """Play to approval 2, stop there, and return the question that waits."""
        t = play(self.path, FIXTURES, TO_PLAN + [("approval-2", more), ("approval-2", 4)], request=REQUEST)
        self.assertIn("Temper stopped", tail(t))
        return t, json.loads(cli(self.path, "next").stdout)["ask"]

    def labels(self, ask):
        return [o["label"] for o in ask["options"]]

    def assert_nothing_changed_outside_temper(self):
        self.assertEqual(git_log(self.path), self.log)
        self.assertEqual([p for p in changed_paths(self.path) if not p.startswith(".temper/")], [])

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
        box = self.summary(t)
        self.assertIn("The first review found 1", box)
        self.assertIn("[low] Sources: the docs folder is not named", box)
        self.assertNotIn("no metric for a refusal", box)


    def test_a_review_of_the_plan_that_fails_two_times_can_go_on(self):
        """The review of the plan only advises: after two starts of the wrong form, the person can go on."""
        def review(path, prompt):
            target = conversation.plan_review_path(prompt)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "w", encoding="utf-8") as f:
                f.write('{"findings": "none"}')
        fixtures = dict(FIXTURES, **{"plan-review": review})
        self.config("plan.review: always\n")
        t = play(self.path, fixtures, TO_PLAN + [("agent-failed", 2), ("approval-2", 2)], request=REQUEST)
        self.assertIn(("ask", "agent-failed", ["Try again", "Go on with no review", "Stop"]), t)
        self.assertIn(("ask", "approval-2", [NEW, CURRENT, "Share it", "More"]), t)

    def test_summary_and_approval_2(self):
        t = play(self.path, FIXTURES, TO_PLAN + [("approval-2", 2)], request=REQUEST)
        self.assertIn(("show", PLAN_LINE), t)
        self.assertIn(("ask", "approval-2", [NEW, CURRENT, "Share it", "More"]), t)
        summary = self.summary(t)
        for part in ("━━ Temper · Plan · done ━━\n", " Stage 2 of 6      agent: plan (opus) ",
                     " Made      .temper/specs/%s/plan.md: 1 group, 1 task, 2 files" % SLUG,
                     " Checks    [pass] each task has files and a test command",
                     "           [pass] each criterion has a scenario and a group",
                     "           [pass] each file is in one group",
                     "           [pass] each group has a check command",
                     " Flow      G1 the limit in the cart\n              T1 an 11th unit fails (2 files)\n"
                     "              check: true\n              completes AC-01, AC-02\n",
                     " Proves    2 scenarios for 2 criteria, 0 by hand\n",
                     " Baseline  "):
            self.assertIn(part, summary)
        end = tail(t)
        for part in ("You approved the plan of %s." % SLUG, "The branch: main, the current branch.",
                     "The commit gate is installed", "Temper · Build · acceptance tests · agent: acceptance (sonnet)"):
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
        gap = PLAN + "- missing: the ticket CART-12 (no access) - needed for: the error text that support wants\n"
        fixtures, prompts = plans(gap, PLAN)
        t = play(self.path, fixtures, TO_PLAN + [("approval-2", 2)], request=REQUEST)
        self.assertEqual(len(prompts), 2)
        self.assertIn("Sources has a source that is not confirmed: \"missing: the ticket CART-12 (no access)",
                      prompts[1])
        self.assertIn("[pass] each source of the plan is confirmed", self.summary(t))

    def test_a_source_that_stays_unconfirmed_asks_after_two_starts(self):
        """The loop is bounded: two starts of the plan agent, then the question agent-failed."""
        gap = PLAN + "- unconfirmed: the shape of the rates field - needed for: the cap\n"
        fixtures, prompts = plans(gap)
        t = play(self.path, fixtures, TO_PLAN + [("agent-failed", 2)], request=REQUEST)
        self.assertEqual(len(prompts), 2)
        self.assertIn(("ask", "agent-failed", ["Try again", "Stop"]), t)
        self.assertNotIn("approval-2", [e[1] for e in t if e[0] == "ask"])

    def test_the_overview_in_plan_md(self):
        play(self.path, FIXTURES, TO_PLAN + [("approval-2", 2)], request=REQUEST)
        with open(self.plan, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("## Overview\n\nTemper drew this from the groups below.\n\n```text\n"
                      "G1 the limit in the cart\n   T1 an 11th unit fails (2 files)\n   check: true\n   completes AC-01, AC-02\n"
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
        self.assertIn(("ask", "approval-2", [CURRENT, NEW, "Share it", "More"]), t)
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
        self.assertIn(("ask", "approval-2", [NEW, CURRENT, "Share it", "More"]), t)
        self.assertIn("feature/%s-2" % SLUG, tail(t))
        self.assertEqual(git(self.path, "branch", "--show-current"), "feature/%s-2" % SLUG)

    def test_a_ticket_key_names_the_branch(self):
        request = "ABC-123 " + REQUEST
        play(self.path, FIXTURES, TO_PLAN + [("approval-2", 1)], request=request)
        self.assertEqual(git(self.path, "branch", "--show-current"), "feature/ABC-123-limit-the-quantity-of-one")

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
        _, ask = self.stopped_at_approval_2(more=3)
        self.assertEqual(self.labels(ask), [CURRENT, "Share it", "More"])
        self.assertEqual(ask["options"][0]["description"],
                         "Build on the current branch main. Temper makes its commits on main.")
        self.assertIn("A new branch is not offered: tracked files have changes that are not committed "
                      "(REQUESTS.md).", ask["question"])

    def test_park_on_touch_named(self):
        os.makedirs(os.path.join(self.path, ".claude"))
        with open(os.path.join(self.path, ".claude", "temper.config.yaml"), "w", encoding="utf-8") as f:
            f.write('autonomy.park-on-touch: ["cart/**"]\n')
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
        t = play(self.path, fixtures, TO_PLAN + [("approval-2", 4), ("approval-2", 1), ("approval-2", TYPED),
                                                 ("approval-2", 2)], request=REQUEST)
        asks = [e for e in t if e[0] == "ask"]
        self.assertEqual(asks[1:4], [("ask", "approval-2", [NEW, CURRENT, "Share it", "More"]),
                                     ("ask", "approval-2", MORE_REVIEW), ("ask", "approval-2", None)])
        self.assertEqual(len(prompts), 2)
        self.assertIn("<<<\n%s\n>>>" % TYPED, prompts[1])
        self.assertIn("Change plan.md for it", prompts[1])

    def test_typed_text_at_approval_2_counts_as_change(self):
        fixtures, prompts = plans(PLAN)
        play(self.path, fixtures, TO_PLAN + [("approval-2", "Split G1 in two groups."), ("approval-2", 2)],
             request=REQUEST)
        self.assertIn("Split G1 in two groups.", prompts[1])

    def test_share_and_skills_then_the_same_approval(self):
        t = play(self.path, FIXTURES, TO_PLAN + [("approval-2", 3), ("share", 2), ("approval-2", 4),
                                                 ("approval-2", 3), ("approval-2", 1), ("approval-2", 2)],
                 request=REQUEST)
        share = t.index(("share", ".temper/saved/share/%s-plan.md" % SLUG))
        self.assertIn("The page of the plan: ", t[share + 1][1])
        self.assertIn(("skill", "grill-me"), t)

    def agents(self, t):
        return [e[1] for e in t if e[0] == "agent"]

    def counted(self):
        """Fixtures with a clean review of the plan that the transcript records as the agent plan-review."""
        return dict(FIXTURES, **{"plan-review": conversation.plan_review_fixture})

    def plan_boxes(self, t):
        return [e[1] for e in t if e[0] == "show" and "━━ Temper · Plan " in e[1]]

    def test_a_small_plan_has_no_review_by_itself(self):
        """plan.review auto: a plan of 1 task and 1 group goes to approval 2 with no start of the review agent."""
        t = play(self.path, self.counted(), TO_PLAN + [("approval-2", 4), ("approval-2", 4)], request=REQUEST)
        self.assertNotIn("plan-review", self.agents(t))
        self.assertIn(SMALL, self.summary(t))
        self.assertIn(("ask", "approval-2", MORE_REVIEW), t)
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.plan), "plan-review.json")))

    def test_a_plan_with_a_protected_path_has_a_review_by_itself(self):
        self.config('autonomy.park-on-touch: ["cart/**"]\n')
        t = play(self.path, self.counted(), TO_PLAN + [("approval-2", 4), ("approval-2", 4)], request=REQUEST)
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
        t = play(self.path, fixtures, TO_PLAN + [("approval-2", 4), ("approval-2", 2), ("approval-2", 2)],
                 request=REQUEST)
        self.assertEqual(self.agents(t)[self.agents(t).index("plan"):], ["plan", "plan-review", "acceptance"])
        first, second = self.plan_boxes(t)
        self.assertIn(SMALL, first)
        self.assertIn(" Review    [low] Sources: the docs folder is not named\n", second)
        asks = [e for e in t if e[0] == "ask"]
        self.assertEqual(asks[1:4], [("ask", "approval-2", [NEW, CURRENT, "Share it", "More"]),
                                     ("ask", "approval-2", MORE_REVIEW),
                                     ("ask", "approval-2", [NEW, CURRENT, "Share it", "More"])])

    def test_grill_me_or_teach_me(self):
        t = play(self.path, self.counted(), TO_PLAN + [("approval-2", 4), ("approval-2", 3), ("approval-2", 2),
                                                 ("approval-2", 4), ("approval-2", 4)], request=REQUEST)
        self.assertIn(("ask", "approval-2", ["Grill me", "Teach me"]), t)
        self.assertIn(("skill", "teach-me"), t)
        self.assertNotIn("plan-review", self.agents(t))

    def test_a_changed_plan_is_not_reviewed_again(self):
        """plan.review always reviews the first plan; after More > Change the plan, no review runs by itself."""
        self.config("plan.review: always\n")
        fixtures, prompts = plans(PLAN)
        fixtures["plan-review"] = conversation.plan_review_fixture
        t = play(self.path, fixtures, TO_PLAN + [("approval-2", 4), ("approval-2", 1), ("approval-2", TYPED),
                                                 ("approval-2", 2)], request=REQUEST)
        self.assertEqual(self.agents(t)[self.agents(t).index("plan"):],
                         ["plan", "plan-review", "plan", "acceptance"])
        self.assertIn(" Review    not run again for the changed plan. To start it: More >\n", self.plan_boxes(t)[-1])

    def config(self, text):
        os.makedirs(os.path.join(self.path, ".claude"), exist_ok=True)
        with open(os.path.join(self.path, ".claude", "temper.config.yaml"), "w", encoding="utf-8") as f:
            f.write(text)

    def test_waits_for_the_baseline(self):
        # The baseline runs during the review of the plan: it ends only after plan-review.json exists.
        slow = "until ls .temper/specs/*/plan-review.json >/dev/null 2>&1; do sleep 0.1; done; sleep 2"
        self.config("plan.review: always\ncheck.commands:\n  test: %s\n" % slow)
        t = play(self.path, FIXTURES, TO_PLAN + [("approval-2", 2)], request=REQUEST)
        shows = [e[1] for e in t if e[0] == "show" and "━━ Temper · Plan " in e[1]]
        line = "Temper · Baseline · waits for your project's tests (%s) · started" % slow
        self.assertTrue(shows[0].startswith(line + "\n━━ Temper · Plan · done ━━"), shows[0])
        self.assertEqual(t[t.index(("show", shows[0])) + 1][:2], ("ask", "approval-2"))
        self.assertIn(" Baseline  your project's tests passed before any change", shows[0])
        self.assertNotIn("baseline", [e[1] for e in t if e[0] == "ask"])

    def test_red_baseline_question(self):
        self.config("check.commands:\n  test: echo 'FAIL: one'; exit 1\n")
        t = play(self.path, FIXTURES, TO_PLAN + [("baseline", 1), ("approval-2", 2)], request=REQUEST)
        asks = [e for e in t if e[0] == "ask"]
        self.assertEqual(asks[1:], [("ask", "baseline", ["Go on", "Give a command", "Stop"]),
                                    ("ask", "approval-2", [NEW, CURRENT, "Share it", "More"])])
        summary = self.summary(t)
        self.assertEqual(t[t.index(asks[1]) - 1], ("show", summary))  # printed alone, before the question
        self.assertEqual(t[t.index(asks[2]) - 1][0], "ask")
        self.assertIn("You approved the plan", tail(t))

    def test_give_a_command(self):
        self.config("check.commands:\n  test: echo 'FAIL: one'; exit 1\n")
        t = play(self.path, FIXTURES, TO_PLAN + [("baseline", 2), ("baseline", "exit 4"), ("baseline", 2),
                                                 ("baseline", "true"), ("approval-2", 2)], request=REQUEST)
        asks = [e for e in t if e[0] == "ask"]
        self.assertEqual([a[2] for a in asks[1:6]], [["Go on", "Give a command", "Stop"], None,
                                                     ["Go on", "Give a command", "Stop"], None,
                                                     [NEW, CURRENT, "Share it", "More"]])
        note = t[t.index(asks[5]) - 1][1]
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
        t = play(self.path, fixtures, TO_PLAN + [("agent-failed", 2)], request=REQUEST)
        self.assertIn(("ask", "agent-failed", ["Try again", "Stop"]), t)
        self.assertNotIn("approval-2", [e[1] for e in t if e[0] == "ask"])
        self.assert_nothing_changed_outside_temper()


for _kind in SAMPLES:
    _name = "Plan" + _kind.capitalize()
    globals()[_name] = type(_name, (Plan, unittest.TestCase), {"kind": _kind})


if __name__ == "__main__":
    unittest.main()
