<p align="center"><img src="docs/assets/temper-banner.jpg" alt="Temper. Exactly what you meant. For AI coding agents." width="800"></p>

# Temper

**Exactly what you meant.** You approve. AI writes. Temper enforces.

**Temper holds AI-written code to what you approved: tests that fail first, an independent review, checks that a
script judges from evidence.**

Temper is a plugin for Claude Code. Agents write the intent, the plan, the tests and the code. A script runs each
test, records it, and decides each check and each next step. No project file changes before you approve the plan.

## Watch

### How Temper works (162 s)

Each stage, each approval with See it, and the Pipeline stage, explained with narration.

https://github.com/user-attachments/assets/b090efea-f076-44b1-aa6e-f77af21878f0

### One run, start to finish (24 s)

A feature request goes from the intent to the finish, then the Pipeline stage marks it ready.

https://github.com/user-attachments/assets/1eb99ae2-088e-4a17-bf15-9e9fdb76b18c

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/flow-dark.svg">
  <img alt="The routes of Temper: Intent, Plan, Build, Review, Check and Finish, with three approvals; the review agent reads a large plan before approval 2, or a plan that you ask it to read; the verify agent proves each blocking finding with a test that fails; with a request template, the request agent writes the text of the request before approval 3; the lite route has no plan; the bug route starts with the root cause; after Finish, the Pipeline stage takes the request to ready for review; at an approval of a document, See it draws a picture of the change; the full test suite runs three times in a feature run: at the baseline, in Build and at Check" src="docs/assets/flow-light.svg" width="960">
</picture>

## One run, as you see it

```
> /temper:temper "Limit the quantity of one item in a cart to 10."

  Temper found these commands. Use them?      the first run in a repository only; Use them writes the config
    test: python3 -m pytest -q
                        > Use them   Change them   Stop

━━ Temper · Intent · done ━━            the intent agent read the code
 Criteria  AC-01 an add above 10 raises a ValueError (unit test)
           AC-02 a refused add leaves the cart as it was (unit test)
 Next      Your approval of the intent
━━━━━━
  Approve the intent?   > Approve the intent   See it   More

━━ Temper · Plan · done ━━              the plan agent wrote groups and tasks
 Flow      G1 the limit
           │  T1 refuse an add above 10 (2 files)
 Review    not run: a small plan (1 task, 1 group; plan.review auto).
           To start it: More > Review the plan.     a plan of 3 tasks or 2 groups gets a second agent by itself
 Next      Your approval of the plan
━━━━━━
  Approve the plan?     > Approve: new branch   Approve: current branch   See it   More
                          (More: Change the plan   Review the plan   Grill me, Teach me or Stop   Back to the approval)
                          (until here, Temper changed none of your files; from here, it may change them and commit)

━━ Temper · Build · done ━━             each test failed first, then passed; one commit for each group
━━ Temper · Review · done ━━            a second agent read the change: 0 findings
━━ Temper · Check · done ━━             the script ran your test command: passed
  Approve the result?   > Finish   Finish and push   Change   More
━━ Temper · Finish · done ━━            report.md; a draft request, marked "Made with Temper"; .temper/ is never committed
```

Temper reads each test result from the reports that the run wrote (JUnit XML, the JSON of Jest), never from the
console text. A failed run shows its failed tests and the path of its full output in `.temper/logs`. Each agent reads
`AGENTS.md`, `CLAUDE.md` and `CONTRIBUTING.md` whole; the review also reads your guidelines (`review.guidelines`).

Before the first repair of a Review, the verify agent tries to prove each blocking finding with one new test that
fails on an assertion because of the fault. A proven finding keeps its test: the repair must make it pass, and the
test goes into the repair commit. A finding that nothing confirmed waits for you. `report.md` and the request text
end with a Risk section: the protected paths that changed, the changed files that are not a known test, the open
findings and the checks that were not measured. With a request template, the request agent writes the text in its form.

When each finding of Review or each failed command of Check can be repaired, Temper repairs them one time with no
question. After that, a finding or a file outside the plan stops the run with a question to you first. A repair that
changes the design waits for you. An agent starts at most two times for one failed check, then you decide. Each
question has an option that goes on with no agent start (no dead end), and a run that skipped each test never passes.

| Type | The route |
|---|---|
| `/temper:temper "<feature>"` | Intent, plan, build, review, check, finish: three approvals |
| `/temper:temper lite "<feature>"` | No plan: for a small change, at most 10 files that are not tests, at most 8 criteria and no new decision record |
| `/temper:fix "<bug>"` | Root cause, then a test that fails because of the bug, then the fix |
| `/temper:temper pipeline` | After the request is open (Finish starts it too): the list of "ready" from the host and git, the repairs with your push, then mark it ready |

## Install

`/plugin marketplace add bookingcom/temper`, then `/plugin install temper`. It needs `python3` 3.9 or later
and `git`, on macOS or Linux.

- Start here: [docs/getting-started.md](docs/getting-started.md).
- Each stage and each question: [docs/flow.md](docs/flow.md). What Temper runs and changes on your computer: [plugin/README.md](plugin/README.md).

License: Apache 2.0. Copyright Booking.com.
