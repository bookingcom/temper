"""Scenarios of Finish: report.md, approval 3, no commit of its own, the push and a change."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import re
import subprocess
import sys
import unittest

from conversation import (AFTER_MMD, SAMPLES, changed_paths, cli, git_log, make_sample, picture_fixture, play,
                          prompt_list, remove, write)
from test_review_run import TO_REVIEW, builder, fixtures, git, reviewer
from test_start_run import REQUEST, SLUG

FINISH = [("approval-3", 1)]
SEE_IT = [("approval-1", "See it"), ("see", "Back to the approval")]  # the picture of the intent, then approval 1
CHANGE_TEXT = "The error must name the item, for example: pen: at most 10"


def changer(*changes):
    """A builder: each task does its normal work; change n writes the files of changes[n - 1]."""
    base, prompts = builder(), []

    def fixture(path, prompt):
        found = re.search(r"^Your change: change (\d+) ", prompt, re.M)
        if not found:
            return base(path, prompt)
        prompts.append(prompt)
        for rel, text in changes[int(found.group(1)) - 1]:
            write(path, rel, text)
    fixture.prompts = prompts
    return fixture
NO_ORIGIN = ["Finish", "Change", "More"]
TEMPLATE = ("## What changes\n\n<!-- Say what changes and why. -->\n\n## How it was tested\n\n- [ ] Unit tests\n\n"
            "| Check | Result |\n|---|---|\n")
FILLED = ("## What changes\n\nA unit of the cart stops at 10.\n\n## How it was tested\n\n- [x] Unit tests: make test "
          "passed\n\n| Check | Result |\n|---|---|\n| test | pass |\n")
FOOTER = "\n---\nMade with [Temper](https://example.invalid) 0\n"
HOW = ("approval-3", ["One branch", "One branch for each group", "Stop"])


class Finish(object):
    kind = None

    def setUp(self):
        self.base, self.path = make_sample(self.kind)

    def tearDown(self):
        remove(self.base)

    def play(self, answers, build=None, review=None, request=REQUEST):
        self.questions = []
        return play(self.path, fixtures(review or reviewer(), build), (TO_REVIEW if request else []) + list(answers),
                    request=request, questions=self.questions)

    def asks_text(self, t):
        return "\n".join(self.questions)

    def asks(self, t):
        return [(e[1], e[2]) for e in t if e[0] == "ask"]

    def shows(self, t):
        return [e[1] for e in t if e[0] == "show"]

    def spec(self, name):
        return os.path.join(self.path, ".temper", "specs", SLUG, name)

    def read(self, path):
        with open(path, encoding="utf-8") as f:
            return f.read()

    def test_the_events_command_gets_each_event_in_order(self):
        # A1: a command that writes each line to a file. The config is committed: a clean tree at the start.
        out = os.path.join(self.base, "events.jsonl")
        write(self.path, "tools/events.py", "import sys\nwith open(sys.argv[1], 'a') as f:\n    f.write(sys.stdin.read())\n")
        write(self.path, ".claude/temper.config.yaml", "events.command: %s tools/events.py %s\n" % (sys.executable, out))
        git(self.path, "add", "-A")
        git(self.path, "commit", "-q", "-m", "events")
        self.play(FINISH)
        with open(out, encoding="utf-8") as f:
            text = f.read()
        lines = [json.loads(l) for l in text.splitlines()]
        names = [l["event"] for l in lines]
        self.assertEqual((names[0], names[-1]), ("run_start", "run_end"))
        self.assertEqual(lines[-1]["end"], "finished")
        self.assertEqual(names.count("run_start"), 1)
        starts = [l["stage"] for l in lines if l["event"] == "stage_start"]
        self.assertEqual([s for s in ("intent", "plan", "build", "review", "check", "finish") if s in starts],
                         ["intent", "plan", "build", "review", "check", "finish"])
        asked = [l["question"] for l in lines if l["event"] == "question"]
        self.assertEqual([q for q in asked if q.startswith("approval-")], ["approval-1", "approval-2", "approval-3"])
        answers = [l for l in lines if l["event"] == "answer"]
        self.assertTrue(all(set(a) == {"event", "format", "option", "question", "run", "stage", "temper", "ticket",
                                       "time"} for a in answers))
        self.assertEqual(len({l["run"] for l in lines}), 1)
        # An answer keeps the stage of its question, and comes before the start of the next stage.
        stage_of = {}
        for i, l in enumerate(lines):
            if l["event"] == "question":
                stage_of[l["question"]] = l["stage"]
            elif l["event"] == "answer":
                self.assertEqual(l["stage"], stage_of[l["question"]], l)
        for gate, nxt in (("approval-1", "plan"), ("approval-2", "build")):
            answer = max(i for i, l in enumerate(lines) if l["event"] == "answer" and l["question"] == gate)
            start = min(i for i, l in enumerate(lines) if l["event"] == "stage_start" and l["stage"] == nxt)
            self.assertLess(answer, start, gate)
        # Approval 3 is a question of Finish: the start of Finish comes before it, so that a reader that follows
        # stage_start sees it inside Finish, not inside Check (a real bridge, 2026-12-21).
        asked = min(i for i, l in enumerate(lines) if l["event"] == "question" and l["question"] == "approval-3")
        start = min(i for i, l in enumerate(lines) if l["event"] == "stage_start" and l["stage"] == "finish")
        self.assertLess(start, asked)
        self.assertEqual(lines[asked]["stage"], "finish")
        self.assertNotIn(REQUEST[:20], text)  # no text of the person

    def test_three_approvals_only(self):
        t = self.play(FINISH)
        self.assertEqual([a for a, _ in self.asks(t)], ["approval-1", "approval-2", "approval-3"])
        self.assertEqual(self.asks(t)[-1], ("approval-3", NO_ORIGIN))
        self.assertEqual(t[-1], ("done",))

    def test_report(self):
        t = self.play([])  # the person stops at approval 3: report.md waits for the approval
        self.assertEqual([s for s in self.shows(t) if "# Temper report: " in s], [])
        question = [q for q in self.questions if q.startswith("Approve the result of ")][0]
        self.assertEqual(question, "Approve the result of %s?\nThe report: .temper/specs/%s/report.md\n"
                                   "The text of the request: .temper/specs/%s/merge-request.md\n"
                                   "Nothing is pushed without your click." % (SLUG, SLUG, SLUG))
        self.assertNotIn(" Next      ", question)
        report = [self.read(self.spec("report.md"))]
        text = report[0]
        # C1: the section Time, one row for each stage, with the agents, the commands and the wait.
        table = text[text.index("## Time"):text.index("## Criteria")]
        self.assertIn("| Stage | Agents | Commands | Wait for you |", table)
        for stage in ("Intent", "Plan", "Build", "Review", "Check", "Total"):
            self.assertRegex(table, r"\| %s \| \d+ (min|s) \| \d+ (min|s) \| \d+ (min|s) \|" % stage, stage)
        for part in ("- Status: waits for your approval of the result",
                     "- Route: full", "- Branch: main", "- Time worked: ", " min. Time waited: ",
                     "## Flow\n\n- Intent  2 criteria, ", "\n- Plan    2 groups, 3 tasks, ",
                     "\n- Build   2 commits, 2 acceptance tests, ", "\n- Review  0 findings, 0 repairs, ",
                     "\n- Check   1 of 4 commands, passed, ", "\n- You     2 answers, waited ", "\n- Total   ",
                     "## Criteria\n\n- AC-01 to add an 11th unit fails with a clear error (unit test)\n"
                     "- AC-02 the cart stays as it was after the error (unit test)\n\nHow each criterion is proved:\n\n"
                     "- AC-01: acceptance test tests/acceptance/ac01.sh (red before the code, then passed), "
                     "tests/acceptance/ac02.sh (red before the code, then passed). Review: implemented, and the test "
                     "proves it.\n- AC-02: acceptance test tests/acceptance/ac02.sh",
                     "## Checks", "- [pass] Plan: each task has files and a test command",
                     "- [pass] Check: the tests of your project pass (test)",
                     "- [not measured] Check: the lint command passes (lint)",
                     "## Findings\n\nNone.", "## Repairs\n\nNone.", "## Files that you allowed\n\nNone.",
                     "## Acceptance tests written again\n\nNone.",
                     "## Tasks\n\n- T1: red, then green", "## Answers of the person", "approval-1: Approve the intent",
                     "approval-2: Approve: current branch",
                     "## Commits\n\n- %s feat(%s): the limit in the cart\n" % (
                         git(self.path, "rev-parse", "--short", "HEAD~1"), SLUG),
                     "\n- no commit of the record: this report and the documents of the run stay in "
                     ".temper/specs/%s, not committed" % SLUG):
            self.assertIn(part, text)

    def test_finish(self):
        t = self.play(FINISH)
        self.assertTrue(git_log(self.path)[0].startswith("feat(%s): the error text" % SLUG), git_log(self.path)[0])
        for name in ("intent.md", "plan.md", "report.md", "run.json"):
            self.assertTrue(os.path.exists(self.spec(name)), name)
        record = json.loads(self.read(self.spec("run.json")))
        self.assertEqual((record["format"], record["slug"], record["blocking"]), (1, SLUG, []))
        self.assertRegex(record["run_id"], r"^t-[0-9a-f]+$")
        report = self.read(self.spec("report.md"))
        self.assertIn("- Status: finished", report)
        self.assertIn("approval-3: Finish", report)
        for name in ("state.json", "lock"):
            self.assertFalse(os.path.exists(os.path.join(self.path, ".temper", name)), name)
        self.assertEqual(changed_paths(self.path), [])
        box = self.shows(t)[-1]
        self.assertTrue(box.startswith("━━ Temper · Finish · done ━━"), box)
        self.assertNotIn("# Temper report", box)
        self.assertNotIn("tokens", box)
        self.assertIn("\n Flow      Intent  2 criteria, ", box)
        self.assertIn("\n           You     3 answers, waited ", box)
        self.assertRegex(box, r"\n           Total   \d+ (s|min): Temper worked \d+ (s|min), you answered in "
                              r"\d+ (s|min)\n")
        self.assertIn("\n Report    .temper/specs/%s/report.md\n" % SLUG, box)
        self.assertTrue(all(len(line) <= 74 for line in box.splitlines()), box)
        self.assertIn("Made no commit: the record of the run stays in .temper/specs/%s/, not committed" % SLUG,
                      " ".join(box.split()))
        for part in ("━━ Temper · Finish · done ━━\n Stage 6 of 6      the CLI, no model      ",
                     " Branch    main\n",
                     " Next      Open a merge request as a draft, with the text in\n"):
            self.assertIn(part, box)
        self.assertNotIn(" Push ", box)
        self.assertEqual(cli(self.path, "next").stdout.count("No run is active"), 1)

    def origin(self, url=None):
        """A remote origin: a local bare repository with main, or a url where no repository is."""
        if url is None:
            url = os.path.join(self.base, "origin.git")
            subprocess.run(["git", "init", "-q", "--bare", url], check=True)
            git(self.path, "remote", "add", "origin", url)
            git(self.path, "push", "-q", "origin", "main")
        else:
            git(self.path, "remote", "add", "origin", url)
        return url

    def test_no_file_of_temper_is_in_git(self):
        """Finish makes no commit of its own: git ignores all of .temper/, so no document of the run is in git."""
        t = self.play(FINISH)
        self.assertEqual(t[-1], ("done",))
        self.assertIn("- Status: finished", self.read(self.spec("report.md")))
        self.assertEqual(git(self.path, "ls-files", ".temper"), "")
        self.assertEqual([s for s in git(self.path, "log", "--format=%s").splitlines() if s.startswith("docs(")], [])
        status = git(self.path, "status", "--porcelain", "--untracked-files=all", "--ignored=no")
        self.assertEqual([line for line in status.splitlines() if ".temper" in line], [])

    def test_finish_and_push(self):
        bare = self.origin()
        t = self.play([("approval-3", 2), ("approval-3", 1)])
        self.assertEqual(self.asks(t)[-2:], [("approval-3", ["Finish", "Finish and push", "Change", "More"]), HOW])
        self.assertTrue(git_log(self.path)[0].startswith("feat(%s): the error text" % SLUG), git_log(self.path)[0])
        remote = subprocess.run(["git", "--git-dir", bare, "rev-parse", "main"], capture_output=True, text=True)
        self.assertEqual(remote.stdout.strip(), git(self.path, "rev-parse", "HEAD"))
        self.assertEqual(git(self.path, "rev-parse", "--abbrev-ref", "main@{upstream}"), "origin/main")
        box = self.shows(t)[-1]
        self.assertIn(" Push      pushed to origin/main\n", box)
        self.assertNotIn("To %s" % bare, box)
        self.assertIn(" Next      Open a merge request as a draft, with the text in\n", box)
        self.assertIn("approval-3: Finish and push", self.read(self.spec("report.md")))

    def drafting_origin(self):
        """An origin that takes push options and answers like a server that opens a draft request; the options
        that it gets go to a file."""
        bare = self.origin()
        subprocess.run(["git", "--git-dir", bare, "config", "receive.advertisePushOptions", "true"], check=True)
        got = os.path.join(self.base, "push-options.txt")
        hook = os.path.join(bare, "hooks", "post-receive")
        with open(hook, "w") as f:
            f.write('#!/bin/sh\ni=0\nwhile [ "$i" -lt "${GIT_PUSH_OPTION_COUNT:-0}" ]; do\n'
                    '  eval "echo \\"\\$GIT_PUSH_OPTION_$i\\"" >> "%s"; i=$((i+1))\ndone\n'
                    'echo "---" >> "%s"\necho "View merge request for the branch:" >&2\n'
                    'echo "  https://host.example/g/p/-/merge_requests/$(grep -c -- --- "%s")" >&2\n' % (got, got, got))
        os.chmod(hook, 0o755)
        return got

    def test_finish_and_push_opens_a_draft(self):
        """A server that takes the push options opens the request as a draft."""
        got = self.drafting_origin()
        t = self.play([("approval-3", 2), ("approval-3", 1)])
        options = self.read(got).split("---")[0].split()
        self.assertEqual(options[:2], ["merge_request.create", "merge_request.draft"])
        self.assertTrue(any(o.startswith("merge_request.title=") for o in options), options)
        box = self.shows(t)[-1]
        # The origin is a folder: no gh or glab can read the request, so the link of the remote stays as it printed it.
        self.assertIn(" Push      pushed to origin/main\n           https://host.example/g/p/-/merge_requests/1\n", box)
        self.assertNotIn("draft: ", box)
        self.assertIn("The push asked the remote for a draft request. With no gh or glab, Temper cannot read the "
                      "request", " ".join(box.split()))

    def test_the_draft_gets_the_text_of_the_run_and_temper_reads_it_back(self):
        """A real run (2026-12-08): the requests opened with only the template of the repository. Here the origin is
        on GitHub (its push url is a local folder) and gh is a fake that keeps the body: the body of the request is
        the text of merge-request.md, byte for byte, and Temper says so only after it read it back."""
        import sys
        import tempfile
        self.origin()
        bare = os.path.join(self.base, "origin.git")
        git(self.path, "remote", "set-url", "origin", "https://github.com/o/r.git")
        git(self.path, "remote", "set-url", "--push", "origin", bare)
        folder = tempfile.mkdtemp(prefix="temper-gh-")
        body = os.path.join(folder, "body")
        write(folder, "gh", "#!%s\nimport os, sys\nargs = sys.argv[1:]\n"
                            "if args[:2] == ['pr', 'view'] and 'body' in args:\n    print(open(%r).read())\n"
                            "elif args[:2] == ['pr', 'view'] and os.path.exists(%r):\n"
                            "    print('{\"url\": \"https://github.example/o/r/pull/7\", \"isDraft\": true}')\n"
                            "elif args[:2] == ['pr', 'view']:\n    sys.exit(1)\n"
                            "elif args[:2] == ['pr', 'create']:\n    open(%r, 'w').write(args[args.index('--body') + 1])\n"
                            % (sys.executable, body, body, body))
        os.chmod(os.path.join(folder, "gh"), 0o755)
        path = os.environ["PATH"]
        os.environ["PATH"] = folder + os.pathsep + path
        try:
            t = self.play([("approval-3", 2), ("approval-3", 1)])
        finally:
            os.environ["PATH"] = path
        self.assertEqual(self.read(body), self.read(self.spec("merge-request.md")))
        # With gh, the push goes straight into the wait for CI of Pipeline, with no question (B727).
        self.assertNotIn("pipeline-watch", [a[0] for a in self.asks(t)])
        self.assertTrue(any("Temper waits for CI of the request" in x for x in self.shows(t)))
        box = " ".join([x for x in self.shows(t) if "Finish · done" in x][-1].split())
        self.assertIn("description: description verified: gh reads back the text of the file", box)
        self.assertIn("draft: https://github.example/o/r/pull/7", box)

    def test_stacked_drafts_target_the_part_before(self):
        got = self.drafting_origin()
        t = self.play([("approval-3", 2), ("approval-3", 2)])
        first, second = self.read(got).split("---")[:2]
        self.assertNotIn("merge_request.target=", first)
        self.assertIn("merge_request.target=main-part-1", second)
        box = self.shows(t)[-1]
        self.assertIn("https://host.example/g/p/-/merge_requests/2", box)  # as the remote printed it
        self.assertIn("Open one merge request for each part", " ".join(box.split()))

    def test_push_that_fails(self):
        missing = self.origin(os.path.join(self.base, "missing.git"))
        t = self.play([("approval-3", 2), ("approval-3", 1), ("approval-3", 1), ("approval-3", 2)])
        failed = ("approval-3", ["Push again", "Finish with no push", "Stop"])
        self.assertEqual(self.asks(t)[-3:], [HOW, failed, failed])
        question = self.questions[-1]
        self.assertTrue(question.startswith("git push -u origin main failed. The commits of the run are on the branch "
                                            "main. The output of git:\n"), question)
        self.assertIn(missing, question)
        self.assertEqual([l for l in git_log(self.path) if l.startswith("docs(")], [])
        box = self.shows(t)[-1]
        self.assertIn(" Push      not pushed: you chose Finish with no push\n", box)
        self.assertFalse(os.path.exists(os.path.join(self.path, ".temper", "state.json")))

    def test_stacked_merge_requests(self):
        """One pushed branch for each group, each on top of the one before."""
        bare = self.origin()
        t = self.play([("approval-3", 2), ("approval-3", 2)])
        self.assertEqual(self.asks(t)[-1], HOW)
        g1 = [l for l in git(self.path, "log", "--format=%h %s").splitlines() if " the limit in the cart" in l][0].split()[0]
        remote = subprocess.run(["git", "--git-dir", bare, "rev-parse", "--short", "main-part-1"],
                                capture_output=True, text=True)
        self.assertEqual(remote.stdout.strip(), g1)
        box = self.shows(t)[-1]
        self.assertIn(" Push      part 1 of 2, base main: pushed to origin/main-part-1\n", box)
        self.assertIn("           part 2 of 2, base main-part-1: pushed to origin/main\n", box)
        self.assertIn("           description: no description set: the origin is a folder on\n", box)
        part = self.read(self.spec("merge-request-part-1.md"))
        self.assertIn("Part 1 of 2: G1 ", part)
        self.assertTrue([s for s in self.shows(t) if s.startswith("Temper · Finish · part 1 (main-part-1) builds "
                                                                  "alone: ")], self.shows(t))
        self.assertTrue(all(len(line) <= 74 for line in box.splitlines()), box)
        text = self.read(self.spec("merge-request.md"))
        self.assertIn("## Parts\n\nOpen one merge request for each part, in this order. Each one targets the part "
                      "before it.\n\n- Part 1 of 2: main-part-1, target main: G1 ", text)
        self.assertIn("- Part 2 of 2: main, target main-part-1: G2 ", text)

    def test_the_text_of_the_merge_request(self):
        """Finish writes merge-request.md, and does not commit it."""
        self.play(FINISH)
        text = self.read(self.spec("merge-request.md"))
        for part in ("# %s: " % SLUG, "\n## Summary\n\n- What: ", "\n## Changes\n\n- feat(%s): the limit" % SLUG,
                     "\n## How it is proved\n\n- AC-01 ", "\n## Open points\n\nNone.",
                     "\nThe runs of the ledger:\n\n- Acceptance test tests/acceptance/ac01.sh: ",
                     "\n## Tests\n\n- [pass] Check: the tests of your project pass (test)"):
            self.assertIn(part, text)
        self.assertIn("\n- The record of the run: .temper/specs/%s (on this computer, not committed)\n" % SLUG, text)
        self.assertIn("## For the merge request\n\n- Its text: .temper/specs/%s/merge-request.md (not committed: copy "
                      "it)" % SLUG, self.read(self.spec("report.md")))
        self.assertNotIn("merge-request.md", git(self.path, "ls-files", ".temper"))

    def test_the_request_shows_how_it_works(self):
        """See it at approval 1 drew the intent; the plan came after it, so Finish draws the picture again one time,
        and the request has after.mmd as it is."""
        prompts = []

        def picture(path, prompt):
            prompts.append(prompt)
            picture_fixture(path, prompt)
        t = play(self.path, dict(fixtures(reviewer()), picture=picture), SEE_IT + TO_REVIEW + FINISH,
                 request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertEqual([e for e in t if e[0] in ("agent", "agent-done") and e[1] == "picture"],
                         [("agent", "picture"), ("agent-done", "picture", 0)] * 2)
        self.assertIn(("show", "Temper · Finish · the picture of the change · agent: picture (sonnet) · started"), t)
        self.assertIn("When plan.md exists, add a third view", prompts[1])
        text = self.read(self.spec("merge-request.md"))
        self.assertIn("\n## How it works\n\n```mermaid\n%s```\n\n---\n" % AFTER_MMD, text)
        self.assertEqual(text.count("## How it works"), 1)

    def test_with_no_see_it_finish_starts_no_picture_agent(self):
        """The section How it works costs one agent start: only a run that used See it gets it."""
        t = play(self.path, fixtures(reviewer()), TO_REVIEW + FINISH, request=REQUEST)
        self.assertEqual(t[-1], ("done",))
        self.assertFalse([e for e in t if e[0] in ("agent", "agent-done") and e[1] == "picture"])
        self.assertNotIn("## How it works", self.read(self.spec("merge-request.md")))

    def test_no_picture_leaves_out_the_section_and_the_report_says_why(self):
        def picture(path, prompt):
            picture_fixture(path, prompt, views=["today.mmd"])
        t = play(self.path, dict(fixtures(reviewer()), picture=picture), SEE_IT[:1] + TO_REVIEW + FINISH,
                 request=REQUEST)  # No picture: the approval comes again at once
        self.assertEqual(t[-1], ("done",))  # no stop
        self.assertEqual([e for e in t if e[0] == "agent-done" and e[1] == "picture"],
                         [("agent-done", "picture", 1), ("agent-done", "picture", 0)] * 2)
        self.assertNotIn("## How it works", self.read(self.spec("merge-request.md")))
        self.assertIn("\n- No picture: pictures/after.mmd does not exist; pictures/steps.mmd does not exist\n",
                      self.read(self.spec("report.md")))

    def template(self):
        write(self.path, ".github/pull_request_template.md", TEMPLATE)
        git(self.path, "add", ".github")
        git(self.path, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "template")

    def test_the_request_follows_the_template_of_the_project(self):
        """A real review (2026-12-16): the text of the request did not follow the template of the project. The
        request agent writes it in that form after Check; the CLI checks the form and adds its own footer."""
        self.template()
        prompts = []

        def request(path, prompt):
            prompts.append(prompt)
            write(path, os.path.join(".temper", "specs", SLUG, "merge-request.md"), FILLED + FOOTER)
        self.questions = []
        t = play(self.path, dict(fixtures(reviewer()), request=request), SEE_IT + TO_REVIEW + FINISH, request=REQUEST,
                 questions=self.questions)  # See it: the text has How it works too
        self.assertEqual(t[-1], ("done",))
        self.assertIn("Temper · Finish · the text of the request in the form of .github/pull_request_template.md · "
                      "agent: request (sonnet) · started", " ".join(self.shows(t)))
        self.assertIn("The template: %s." % os.path.join(self.path, ".github", "pull_request_template.md"), prompts[0])
        question = [q for q in self.questions if q.startswith("Approve the result of ")][0]
        self.assertIn("The text of the request: .temper/specs/%s/merge-request.md (in the form of "
                      ".github/pull_request_template.md)" % SLUG, question)
        text = self.read(self.spec("merge-request.md"))
        self.assertTrue(text.startswith(FILLED.rstrip("\n") + "\n\n## How it works\n\n```mermaid\n" + AFTER_MMD
                                        + "```\n\n---\n"), text)
        self.assertEqual(text.count("Made with [Temper]"), 1)
        self.assertTrue(text.rstrip("\n").splitlines()[-1].startswith("<!-- temper format="), text)

    def test_a_request_text_that_keeps_a_placeholder_can_use_the_text_of_temper(self):
        self.template()

        def request(path, prompt):
            write(path, os.path.join(".temper", "specs", SLUG, "merge-request.md"), TEMPLATE)
        self.questions = []
        t = play(self.path, dict(fixtures(reviewer()), request=request), TO_REVIEW + [("agent-failed", 2)] + FINISH,
                 request=REQUEST, questions=self.questions)
        self.assertEqual(t[-1], ("done",))
        self.assertIn(("agent-failed", ["Try again", "Use the text of Temper", "Check my changed files", "Stop"]),
                      self.asks(t))
        failed = [q for q in self.questions if q.startswith("The request agent failed two times")][0]
        self.assertIn('the line "<!-- Say what changes and why. -->" of the template stays as it is', failed)
        self.assertTrue(self.read(self.spec("merge-request.md")).startswith("# %s: " % SLUG))

    def test_the_marks_of_temper(self):
        """Each commit has the two trailers, and the text ends with "Made with Temper" and the facts of the run, with
        the runs that stopped before it, counted one time."""
        import re
        os.makedirs(os.path.join(self.path, ".temper"), exist_ok=True)
        with open(os.path.join(self.path, ".temper", "runs.jsonl"), "w") as f:
            f.write(json.dumps({"run": "t-00000001", "stage": "plan", "end": "stop", "question": "approval-2",
                                "at": "2026-12-10T10:00:00+0100", "reported": False}) + "\n")
        self.play(FINISH)
        text = self.read(self.spec("merge-request.md"))
        lines = text.rstrip("\n").split("\n")
        self.assertEqual(lines[-3], "---")
        self.assertRegex(lines[-2], r"^\U0001F528 Made with \[Temper\]\(https://github.com/bookingcom/temper\) \d+\.\d+\.\d+$")
        facts = dict(p.split("=", 1) for p in lines[-1][len("<!-- temper "):-len(" -->")].split(" "))
        self.assertEqual((facts["format"], facts["route"], facts["result"], facts["criteria"], facts["groups"]),
                         ("1", "full", "finished", "2", "2"))
        self.assertEqual((facts["stopped"], facts["stopped-at"]), ("1", "plan:stop-approval-2"))
        self.assertEqual((facts["plan-review-start"], facts["plan-findings"], facts["large-tasks"]),
                         ("auto", "c0,h0,m0,l0", "0"))
        self.assertRegex(facts["loops"], r"^(none|[a-z]+:\d+(,[a-z]+:\d+)*)$")  # the starts again of each agent
        self.assertRegex(facts["run"], r"^t-[0-9a-f]{8}$")
        self.assertNotIn(SLUG, lines[-1])  # no word of the request
        for sha in git(self.path, "log", "--format=%H", "-%d" % int(facts["commits"])).split():
            body = git(self.path, "log", "-1", "--format=%(trailers:only,unfold)", sha)
            self.assertEqual(body.splitlines()[:2], ["Made-with: Temper %s" % facts["v"], "Temper-Run: %s" % facts["run"]])
        runs = [json.loads(l) for l in open(os.path.join(self.path, ".temper", "runs.jsonl"))]
        self.assertEqual([r["reported"] for r in runs], [True])
        self.assertTrue(re.search(r"stages=intent:\d+m,plan:\d+m", lines[-1]), lines[-1])

    def test_change(self):
        build, review = changer([("cart/error.txt", "pen: the limit is 10, the cart stays\n")]), reviewer()
        t = self.play([("approval-3", 2), ("approval-3", CHANGE_TEXT), ("approval-3", 1)], build=build, review=review)
        self.assertEqual(self.asks(t)[-3:], [("approval-3", NO_ORIGIN), ("approval-3", None), ("approval-3", NO_ORIGIN)])
        self.assertEqual(self.questions[-2], "What must change in the result of %s? Type it.\nOr type Back: the question before comes again, "
                                                "and nothing changes." % SLUG)
        log = git_log(self.path)
        self.assertEqual(log[0], "fix(%s): change 1" % SLUG)
        self.assertEqual(git(self.path, "show", "--name-only", "--format=", "HEAD"), "cart/error.txt")
        prompt = build.prompts[0]
        self.assertIn(CHANGE_TEXT, prompt)
        self.assertIn("There is no task and no group.", prompt)
        self.assertIn("Do not change these files: tests/acceptance/ac01.sh, tests/acceptance/ac02.sh "
                      "(acceptance tests).", prompt)
        self.assertIn("This is the review after change 1.", review.prompts[1])
        self.assertEqual(prompt_list(review.prompts[1], "The changed files"), ["cart/error.txt"])
        starts = [line for s in self.shows(t) for line in s.splitlines() if line.startswith("Temper · Finish")]
        self.assertEqual(starts, ["Temper · Finish · change 1 · agent: build (sonnet) · started"])
        checks = [s for s in self.shows(t) if "━━ Temper · Check · done ━━" in s]
        self.assertEqual(len(checks), 2)
        self.assertIn("\n           Change  1 change, ", self.shows(t)[-1])
        sha = git(self.path, "rev-parse", "--short", "HEAD")
        report = self.read(self.spec("report.md"))
        self.assertIn("- Finish, change 1 (%s, 1 file): %s" % (sha, CHANGE_TEXT), report)
        self.assertIn("- %s fix(%s): change 1\n" % (sha, SLUG), report)
        box = " ".join([s for s in self.shows(t) if "Review · done" in s][-1].split())
        self.assertIn("Changes change 1 (%s, 1 file): %s" % (sha, CHANGE_TEXT), box)

    def test_typed_text_is_change(self):
        build = changer([("cart/error.txt", "pen: the limit is 10, the cart stays\n")])
        t = self.play([("approval-3", CHANGE_TEXT), ("approval-3", 1)], build=build)
        self.assertEqual([a for a, _ in self.asks(t)], ["approval-1", "approval-2", "approval-3", "approval-3"])
        self.assertIn(CHANGE_TEXT, build.prompts[0])
        self.assertEqual(git_log(self.path)[0], "fix(%s): change 1" % SLUG)

    def test_park_on_touch_named_after_a_change(self):
        """A change at approval 3 that changes a path of autonomy.park-on-touch: approval 3 names it."""
        write(self.path, ".claude/temper.config.yaml", 'autonomy.park-on-touch: ["cart/**"]\n')
        git(self.path, "add", ".claude/temper.config.yaml")
        git(self.path, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "config")
        build = changer([("cart/error.txt", "pen: the limit is 10, the cart stays\n")])
        self.play([("approval-3", 2), ("approval-3", CHANGE_TEXT), ("approval-3", 1)], build=build)
        self.assertIn("Change 1 changed a path of autonomy.park-on-touch: cart/error.txt.", self.questions[-1])

    def test_change_that_fails_a_build_check(self):
        """A change of approval 3 that fails a check of Build two times (its start and one more start by rule): the
        findings come to the person at once, with no second Review (a real run, 2026-12-15)."""
        build = changer([("cart/error.txt", "pen: at most 10\n")])
        t = self.play([("approval-3", 2), ("approval-3", CHANGE_TEXT), ("findings", "Stop")], build=build)
        agents = [e[1] for e in t if e[0] == "agent"]
        self.assertEqual(agents[agents.index("review") + 1:].count("review"), 0)  # no Review after the change
        self.assertEqual([a for a, _ in self.asks(t)].count("findings"), 1)
        self.assertEqual(self.asks(t)[-1], ("findings", ["Repair these findings", "Accept a finding", "Stop"]))
        question = self.questions[-1]
        self.assertIn("#1 [build check] tests/acceptance/ac02.sh the acceptance test failed (sh "
                      "tests/acceptance/ac02.sh, exit 1)", " ".join(question.split()))
        self.assertTrue(all(len(line) <= 74 for line in question.splitlines()), question)
        self.assertEqual(len(build.prompts), 2)  # one more start by rule, with the failing output
        self.assertIn("The CLI committed your work and ran the tests, and a step failed.", build.prompts[1])

    def test_teach_me_and_stop(self):
        t = self.play([("approval-3", "More"), ("approval-3", "Teach me"), ("approval-3", "More"), ("approval-3", "Stop")])
        self.assertIn(("skill", "teach-me"), t)
        self.assertEqual(self.asks(t)[3], ("approval-3", ["Teach me", "Back to the approval", "Stop"]))
        self.assertEqual(t[-1], ("done",))
        self.assertIn("Temper stopped.", self.shows(t)[-1])
        t = self.play(FINISH, request=None)
        self.assertEqual(self.asks(t), [("approval-3", NO_ORIGIN)])
        self.assertIn("- Status: finished", self.read(self.spec("report.md")))
        self.assertFalse(os.path.exists(os.path.join(self.path, ".temper", "state.json")))


for _kind in SAMPLES:
    _name = "Finish" + _kind.capitalize()
    globals()[_name] = type(_name, (Finish, unittest.TestCase), {"kind": _kind})


if __name__ == "__main__":
    unittest.main()
