# The flow of a Temper run

A run goes from your request to commits on a branch. A script (the CLI) decides each step, each check and
each question. Agents write the documents and the code. You decide three times in a feature run: the intent,
the plan and the result.

## The full route

```
/temper:temper "<feature>"

   BASELINE   the CLI, in the background: the tests of your project, one time, on the code as it is
1. INTENT     agent intent: intent.md                         >> APPROVAL 1: the intent
2. PLAN       agent plan: plan.md; agent review of a large plan  >> APPROVAL 2: the plan and the branch
3. BUILD      agent acceptance, then agent build, group after group
4. REVIEW     agent review: review.json
5. CHECK      the CLI, no model: your check commands
6. FINISH     the CLI: report.md                              >> APPROVAL 3: the result
```

Before approval 2, no project file changes, no branch is made and no commit is made. Only files in `.temper/`
change. A hook denies each other write. This approval "lifts the hold".

- **Baseline.** At the first run in a repository, the question `commands` shows the commands that Temper
  found, before any of them runs. The CLI runs the test command of your project one time, before any change. A test of the run
  that fails with only the failing lines of a red baseline is not a red. When the baseline is red or there is
  no test command, the question `baseline` comes before the approval that lifts the hold.
- **Intent.** The intent agent reads the code and writes `intent.md`: a summary for a reader who is not in the
  run (what, who, why, how, done when), the problem, the users, the entry points (the functions or commands
  that a caller uses; the plan and the acceptance tests use them), the acceptance criteria (`AC-01` ...), the
  scope, the constraints (network access, config, performance, log fields, rollout), the decision records
  that touch the change, the outcome after the release, and the sources. An outside contract with no source is
  a blocking question. An open question is blocking or deferred. The blocking
  questions (at most four) come together, as tabs of one question `intent-question`; a deferred one stays in the
  document, with when it is needed. Before it ends, the agent runs `check intent`: the checks of the CLI,
  with no write. Then the agent makes the document follow your answers. The CLI writes the
  author and the date, and sets the status `accepted` at your approval. The answer "Not known yet" to a
  blocking question shows as a failed check that you accepted, and the report and the request list it to confirm
  before the merge.
- **Plan.** The plan agent writes `plan.md`: groups of tasks, each group with its files and its check
  command, each task with its test command, and a scenario for each criterion. Each existing test that the
  change breaks is a file of a group. Each new decision of the intent gets a task that writes a decision record.
  The CLI refuses a source marked missing or unconfirmed. The CLI draws the flow of the plan in the summary.
- **The review of the plan.** Before your approval, the review agent reads `plan.md` against the intent: a
  criterion with no task, an item of the scope, a decision record or an operational need that the plan leaves
  out. `plan.review` of the config says when it runs by itself: `auto` (the default) for a large plan only (3
  tasks or more, 2 groups or more, a task of more than 12 files, or a file of `autonomy.park-on-touch`), `always` for the first plan of each
  run, or `never`. A changed plan is not reviewed again by itself. A finding at a level of `review.block-on`
  gives the plan agent one more start, then a second review. The Review row of the Plan summary shows each
  finding of the last review, "no finding", or why the review did not run. When it did not run, More > Review
  the plan at approval 2 starts it. You decide at the approval.
- **Build.** The acceptance agent writes the acceptance tests from the intent only, in new files. Then the
  build agent starts one time for each task: it writes the test (`task red`: it must fail), then the code
  (`task green`: it must pass). At the end of each group, the CLI runs the check of the group and the due
  acceptance tests, then makes one commit. Each new helper file of the acceptance tests is in the manifest, and
  goes into the commit with its test. A file that the run made and that is in no group asks `file-no-group`.
  A test run that exits 0 with each test skipped (for example, a test that needs Docker when Docker is not
  reachable) is never a pass, a red or "already true": the CLI says that no test ran. A `task red` that stops
  on a compile or import error is not a red either. Until its group, an acceptance test is out of the project;
  at the end of each earlier group, the CLI puts it back for one run and checks that it still builds. A group
  that changed a name that the test calls fails there, and its repair keeps the name. An acceptance test
  changes only when a task of the approved plan names it (and each of its changed helper files) in its Files:
  the group end records the new form, and the report and the text of the merge request list the change.
- **Review.** A different agent reads each changed file whole, its callers, and the decision records that the
  intent names, against the intent, the plan and defects. Its findings have a level: `critical`, `high`,
  `medium` or `low`.
- **Check.** The CLI runs each command of `check.commands`: `test`, `coverage`, `lint`, `security`. A command
  passes when it exits 0. Coverage passes when it is not below the baseline. Two more rows: each file that the
  run made is in a commit, and no test of the project was deleted, lost a test, skips more tests or has fewer
  assertions (a task with `Removes:` can delete one). git and a count decide these rows, with no model. A command that is not set and that the build files show (for example spotless, JaCoCo, npm audit) runs at the
  baseline: when it passes there, Check runs it; when it fails there, the summaries of Intent and Plan say so,
  so that you can repair the cause or set another command before Check. Any other command that is not set is
  not measured: the summary and `report.md` say that it did not run, and give the line to add to
  `.claude/temper.config.yaml`. A failed command is a finding, with the same rule as the findings of Review:
  the first repair of Check starts with no question, then Review and Check run again; after that, Check asks
  `findings`.
- **Finish.** The CLI writes `report.md`: each criterion, each check, each finding, each repair, each answer
  of yours, the commits, the times, and the loops: each start of an agent again after a failed check, each
  repair and each move back to an earlier stage. Finish makes no commit: the documents of the run stay in `.temper/`, which git
  ignores. Each commit of the run has the trailers `Made-with` and `Temper-Run`, and `merge-request.md` ends with
  "Made with Temper" and the facts of the run in an HTML comment: counts, times, the loops of each agent (`loops=plan:1,build:2`) and how often you chose each option, no text of yours.
  "Finish and push" pushes the branch and asks the server to open the request as a draft. A server that
  supports push options for requests opens it; with any other server, open it yourself as a draft from the link.
  When `gh` (a GitHub origin) or `glab` is installed and logged in, Temper opens the draft or writes its
  description from `merge-request.md`: the criteria, the items to confirm, the open findings and the checks that
  did not run. Then Temper reads the description back, and the summary says "description verified" only when
  it is the text of the file. With no program, or an origin that is a folder, it prints the text to copy. With "One branch for each group", Temper first rebuilds the
  parts so that each repair goes into the part of its group, and builds each part alone before the push.

## The lite route

`/temper:temper lite "<feature>"`, or option 2 of approval 1 when the intent is simple. Approval 1 has no option 2 when the intent
adds a decision record or has more than 8 criteria. There is no plan:
baseline, Intent, approval 1 (with the branch), the acceptance tests, Build as one task, Review, Check,
approval 3. Before the commit the CLI checks the limits: at most 10 changed files that are not test files, and
no path of `autonomy.park-on-touch`. Above a limit, the question `lite-limit` offers "Make a plan".

## The bug run

`/temper:fix "<bug>"`: Baseline, **Root cause** (agent rca: `rca.md`, the cause with its evidence and the
proposed fix), approval 1 with the branch (it lifts the hold), **Fix** (agent fix: one test that fails because
of the bug, then the fix), Review, Check, Finish. A red baseline is recorded and not asked: a failing test can
be the bug.

## The questions

Each question has two to four options. The first option repairs the cause. An option that cannot work is not
offered. You can also type text: text that names an option counts as that option. At an approval, other text
counts as "Change", and text that starts with "Share it" shares the document.

| Id | When | The options |
|---|---|---|
| `guidelines` | The first run in a repository: the config has no `review.guidelines`, and `REVIEW.md` or `.claude/review-profiles/` exists | Use them / No / Stop |
| `intent-question` | The intent has open questions | One tab for each question, with two or three ready answers |
| `baseline` | The baseline is red, or there is no test command | Go on / Stop, or type the test command |
| `approval-1` | The intent passed its checks | Approve the intent / Approve: no plan (lite) / Share it / More: Change, Grill me, Teach me, Stop |
| `branch` | Lite, after approval 1 | Approve: new branch / Approve: current branch |
| `approval-2` | The plan passed its checks | Approve: new branch / Approve: current branch / Share it / More: Change the plan, Grill me, Teach me, Stop. When the review of the plan did not run, More is: Change the plan, Review the plan, Grill me or Teach me, Stop |
| `share` | "Share it" | Publish it (then where) / Keep the file |
| `file-other-group` | A task needs a file of a different group | Allow / Change the plan / Stop |
| `file-no-group` | A task changed a file that is in no group | Allow / Remove the change and go on / Change the plan / Stop |
| `build-failed` | A step failed after its one repair | Repair again / Change the plan / Stop (and Accept the task as done, when its red run passed) |
| `findings` | Review or Check found a fault | Repair these findings / Accept a finding / Stop (and Write the test again, or Go on) |
| `lite-limit` | Lite went above a limit | Make a plan / Stop |
| `approval-3` | Check is done | Finish / Finish and push / Change / More: Teach me, Stop |
| `agent-failed` | An agent left work of the wrong form two times | Try again / Stop; for the review of the plan also Go on with no review |
| `second-start` | A start while a run is active | Continue the run / Abandon it and start the new one / Stop |
| `abandon` | `/temper:temper abandon` | Yes / No |

## When something goes wrong

- **A failed step** (a test, a group check, a commit) gets one repair by the build agent, with the failing
  output. A second failure asks `build-failed`. A test that passes at `task red`, before the code, asks
  `build-failed` at once: a repair cannot help. `task green` with no red run says so at once, in the same start.
- **The file rule.** A builder changes only the files of its group. A file of a different group is put back,
  and the task runs one more time. A file that is in no group asks `file-no-group`.
- **The findings of Review.** When each open finding of the stage can be repaired and none is on a path of
  `autonomy.park-on-touch`, the first repair starts with no question, also for a `medium` or `low` finding:
  a finding repaired now is not a comment on the merge request later. Else, and for each finding that stays
  open after a repair, Review asks `findings`. A repair is one start of the build agent, then one commit `fix(<slug>): <the first finding>`. Then the checks of Build, Review and Check
  run again. When a repair puts a file back as it was before an earlier repair, the repairs go back and forth:
  Temper stops the repairs of that finding and asks you.
- **Stop** saves the run. `/temper:temper` with no text continues at the same question.

## The files of a run

| File | Who writes it | In git |
|---|---|---|
| `.temper/specs/<slug>/intent.md` | agent intent | No |
| `.temper/specs/<slug>/plan.md` | agent plan | No |
| `.temper/specs/<slug>/rca.md` | agent rca | No |
| `.temper/specs/<slug>/report.md` | the CLI | No |
| `.temper/specs/<slug>/review.json`, `plan-review.json` | agent review | No |
| `.temper/specs/<slug>/merge-request.md` | the CLI | No |
| `.temper/state.json`, `ledger.jsonl`, `gates.json`, `baseline.json`, `lock`, `runs.jsonl` | the CLI | No |
| The acceptance tests | agent acceptance | Yes, in the test folders of your project |
