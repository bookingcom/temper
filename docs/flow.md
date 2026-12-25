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
4. REVIEW     agent review: review.json; agent verify: a test that proves each blocking finding
5. CHECK      the CLI, no model: your check commands
6. FINISH     the CLI: report.md; agent request: merge-request.md in the form of your template
                                                             >> APPROVAL 3: the result
```

Before approval 2, no project file changes, no branch is made and no commit is made. Only files in `.temper/`
change. A hook (the write guard) denies each other write. From this approval on, Temper may change your files
and commit.

- **Baseline.** At the first run in a repository, the question `commands` shows the commands that Temper
  found, before any of them runs. Use them writes them under `check.commands` of `.claude/temper.config.yaml`,
  and Temper does not ask again in that repository; Change them writes them and stops, so that you can edit
  them. A test tool whose report Temper cannot read gets the flag that writes one (for example
  `--reporter=junit --outputFile=<path>` for Vitest). When Temper finds no command, the question `baseline`
  says so. When the config has no `review.guidelines` and `REVIEW.md` or `.claude/review-profiles/` exists,
  the question `guidelines` asks if the review gets them: Use them writes their paths under
  `review.guidelines`; No writes `review.guidelines: []`. Temper does not ask again, and never uses a guideline
  that you did not choose. The CLI runs the test command of your project one time, before any change. A test of the run
  whose failed tests (from its reports) each failed in a red baseline is not a red. When the baseline is red or there is
  no test command, the question `baseline` comes before the approval that lets Temper change your files. When
  failed tests are in files that git does not track (for example the tests of an abandoned run), it names them
  and says what to do: remove them, then type the test command.
- **Project instructions.** When your project has `AGENTS.md`, `CLAUDE.md` or `CONTRIBUTING.md` at the root, or
  `PRODUCT.md`, `DESIGN.md` (at the root or in `docs/`) and `docs/SECURITY.md`, the prompt of each agent names these files. A security finding still blocks
  as before: these documents guide the agents, they turn off no check. The agent reads each one whole before it works. The build agent
  obeys each rule that touches its code (names, forbidden forms, layers, logs, metrics). When a project
  instruction and a rule of Temper about the code differ, the project instruction wins. The review checks them.
  When an instruction sets the form of a branch name or a check command that the config does not have, the
  intent agent declares it in the optional section `## Project rules`, one fixed line each, with its source:
  ``- Branch: `<form with {user} {key} {slug}>` (source: AGENTS.md:103)`` or ``- Command
  <test|coverage|lint|security>: `<command>` (source: <file>:<line>)``. The intent row "each project rule has
  its form and its source" fails a line of another form, a source that is not a project instruction, or a line
  that does not exist. A declared rule wins over `.claude/temper.config.yaml` for the run. The box of approval 1
  has the row Project rules, and says when a rule differs from the config. A declared test command that is not
  the command of the baseline runs the baseline again before Build, with its screen line.
  When Build starts on a newer commit than the plan, a new file of the plan that main added in between (the same
  path, or the same number in the same folder, such as `docs/decisions/0023-*.md`) is told on the screen; a
  numbered one gets the next free number in plan.md and in the tasks, and the build agent gets the new name.
- **Intent.** The intent agent reads the code and writes `intent.md`: a summary for a reader who is not in the
  run (what, who, why, how, done when), the problem, the users, the entry points (the functions or commands
  that a caller uses; the plan and the acceptance tests use them), the acceptance criteria (`AC-01` ...), the
  scope, the constraints (network access, config, performance, log fields, rollout), the decision records
  that touch the change, the outcome after the release, and the sources. Each fact that Temper checks is a closed
  tag, never free words: each decision record is ``- `<path>` [obeys|changes|supersedes]: <how>`` or
  `- New decision record: <title>`; each source is `[confirmed]` or `[unconfirmed]`; each deferred question has
  `Needed by: [build|review|merge|after merge]`. A criterion that checks a value gives
  `  - Example: <input> -> <expected value> (source: <file, rule or ticket>)`, and the acceptance tests use those
  values. Each criterion says how it is proved: `  - Proved by: running it`, `running it with fakes`,
  `reading the file` or `by hand` (a `[by hand]` criterion only). A run that starts with 0.2.0 FB needs this line;
  the intent of an earlier run stays valid without it, and an unknown value always fails. The acceptance agent gets
  the value of each criterion: only a test of `reading the file` reads the text of a source file.
  A line with no tag or another tag fails the check. An outside contract with no source is
  a blocking question. An open question is blocking or deferred. The blocking
  questions (at most four) come together, as tabs of one question `intent-question`, each with only its question
  line (the notes of the agent go to a nested `Context:` line); a deferred one stays in the document, with when
  it is needed. Before it ends, the agent runs `check intent`: the checks of the CLI,
  with no write. Then the agent makes the document follow your answers. The CLI writes the
  author and the date, and sets the status `accepted` at your approval. The section Decisions names you by
  `git config user.name`. The slug of the run and the branch name come from the title of the intent (at most six
  words), not from the words of the request; the folder of the run starts with the ticket key
  (`.temper/specs/abc-1-<slug of the title>`), and the branch keeps it (`feature/ABC-1-<slug of the title>`). A number
  that makes the folder name unique (`-2`) never goes into the branch name. The config key
  `branch.name` (or a declared project rule) sets another form, with `{user}`, `{key}` and `{slug}`. The box of approval
  1 has the rows Answers (your answers) and Records (each record that the intent changes, supersedes or adds). The answer "Not known yet" to a
  blocking question shows as a failed check that you accepted, and the report and the request list it to confirm
  before the merge.
- **Plan.** The plan agent writes `plan.md`: groups of tasks, each group with its files and its check
  command, each task with its test command, and a scenario for each criterion. Each existing test that the
  change breaks is a file of a group. Each new decision of the intent gets a task that writes a decision record.
  The CLI refuses a source marked `[unconfirmed]`. The plan tags its decision records as the intent does, and
  each line of Choices has a kind (`[design]`, `[record]`, `[cost]`, `[note]`). A task that adds a method to an
  interface or a port has each class that implements it, the test doubles too. A task that replaces an existing
  test on purpose (the behavior changes) has one line for each test: ``- Replaces: `<Class>.<method>`: <why>``.
  When the plan says that a test checks something, the task has a line `- Checks: <case>, <case>` that names
  each test case. At the end of the group, each named case must be a test that ran and passed in the runs of the
  group (task green, acceptance tests, check command, test command of the project), or the group stops: "T3 says
  that its test checks <case>, and no test case <case> ran". A trailing `[..]` or `(..)` of a report name
  (a parametrized pytest test, a JUnit 5 test) does not count in the match. When these runs wrote no report,
  or when the test of the task of a case wrote no report and no other run names the case, Temper cannot tell;
  the summary of the group says so, and it does not block. Temper does not read prose: the plan agent writes the
  line, and the review of the plan finds a claim with no line. A plan with no line `- Checks:` stays valid.
  An acceptance test has a name of its own: a folder named `acceptance`, or the word acceptance as one part of the
  file name (`test_<name>_acceptance.py`, `<name>_acceptance.sh`, `<Name>AcceptanceTest.java`). The plan check fails
  a task file with such a name, or a task file that is an acceptance test of the run (a plan again in Build), and
  `acceptance record` refuses a new acceptance file with another name. An entry recorded before 0.2.0 FA keeps its path.
  Temper does not read free words in the plan; another form of the line fails the plan check. The CLI draws the flow of
  the plan in the summary.
- **The review of the plan.** Before your approval, the review agent reads `plan.md` against the intent: a
  criterion with no task, an item of the scope, a decision record or an operational need that the plan leaves
  out. Each task is one start of the build agent, so Temper also gives it each task whose files another task of
  its group holds, and a small one becomes a finding: merge it. `plan.review` of the config says when it runs by itself: `auto` (the default) for a large plan only (3
  tasks or more, 2 groups or more, a task of more than 12 files, or a file of `autonomy.park-on-touch`), `always` for the first plan of each
  run, or `never`. A changed plan is not reviewed again by itself. When the review ends, a box shows each
  finding, the blocking ones first, and what comes next. A finding at a level of `review.block-on` gives the
  plan agent one more start with the blocking findings only, then a second review; a finding below that level
  is a note for you. A blocking finding that only you can settle (the review agent marks it `decide: person`,
  for example a change of an accepted criterion) does not go to the plan agent: the question `plan-decide`
  comes at once. When the finding names its choices (at most 2), each choice is an option of the question: a
  plan choice goes to the plan agent, an intent choice goes to the intent agent. A blocking finding that is still open after the second review also goes to `plan-decide`,
  with each such finding named, and the plan agent does not start a third time: you never approve a plan
  with an open blocking finding and no question about it. The code review gets each finding of the last
  review of the plan as an item to check in the code. The Review row of the Plan summary shows each finding of the last review, "no finding", or
  why the review did not run. When it did not run, More > Review the plan at approval 2 starts it. You decide
  at the approval.
- **What the plan decides.** The section Choices of `plan.md` lists each choice that the intent does not make.
  The row "each decision record that the plan changes, the intent changes too" compares the tags: it fails when
  the plan tags a record `changes` or `supersedes` (or a group edits it) and the intent tags it `obeys`. A new
  record that the run wrote is not a record of the project: Temper takes the records from git at the base of the
  run; the plan agent does not start again for it, and your approval of the plan
  accepts it. The row Decide comes first in the Plan summary: the choices, the changed records, and each
  finding that you let the plan agent choose for. It shows only the choices of the kinds design, record and cost;
  the notes stay in `plan.md`.
- **Where the run is.** Under the start line of each agent, the screen shows the row Path (the stages of the
  route, with ✓ for a stage that is done and ▶ for the stage of now) and the steps of the stage of now, for
  example `write ✓ › checks ✓ › review ✓ › repair ▶ › review again › your approval`. The steps repair and review
  again show "(if needed)" until a blocking finding makes them run. A start line says why an agent starts again
  ("Intent · update for your 3 answers", "Plan · change for your text (after Build)"); the start line of a
  repair of the plan names the count of its findings, and a start line gives the time of the last start of the
  same agent in the stage when it took a minute or more. Before a long command of the CLI (a group check, a test
  of a task, the baseline again on a new branch), the screen shows its line: "G3 · group check · <command> ·
  started 08:37". Before a step that runs
  commands of your project (the end of a group, the tests after a repair, Check), the screen first shows what
  runs and about how long, from the last run of each command. While a question waits, the screen shows the row
  Path and a wait line. The model gets the start
  line only. The stage time is the time of Temper; when you took a minute or more, the box also gives the time
  with your answers, from the first start of the stage to its last end.
- **Test results.** The CLI reads each test result from the reports that the run wrote, never from the console
  text: the JUnit XML of Maven (Surefire and Failsafe) and Gradle in each module, the report of pytest (the CLI
  adds `--junitxml` with a path in `.temper/reports` to `PYTEST_ADDOPTS`), and the file of the report flag of
  Jest, Vitest or node:test. A run is red when it fails and its reports show a failed test. A failed run shows
  "N tests failed:" with the name and the first lines of each failure, then the path of its full output in
  `.temper/logs`, with the number of its ledger record in the name. A run reads only the report files that it
  wrote or changed (a snapshot of each report file before the command), never a report of an earlier run. A
  failed run with no report says only that: Temper names no cause that it did not read. When
  the baseline wrote reports, a failed run with no report is not a red; when the baseline wrote none (for
  example `go test`), the exit code decides. The command of an acceptance test must name its file, its file name or
  stem, or a folder of it (tokens only). Exit 127 (command not found) and pytest exit 5 (no test collected) ran no
  test: never a red. A test whose red run wrote no report passes at the end of its group by its exit code. When the
  check of a group (a formatter, `lint --fix`) changes an acceptance file, Temper records its digest again and says
  so: no build agent is blamed. Lite skips Build for tests that are already true only when their runs wrote reports.
- **Build.** When a group starts, the acceptance agent writes the acceptance tests of the criteria that the group
  completes (a new start after Change the plan keeps the recorded tests that it does not write again), in new files, from the intent and the code of the earlier groups: a test calls the real names. It
  reads each decision record that the intent tags, and uses the values of the `Example:` lines. Each test stays
  in the project and fails before the code of its group. Each check of it must fail too, not only the whole file.
  When the reports of the red run name the tests of the file, a test that passed is refused, and so is a case of
  the list `cases` that no failed test name has. With no such report, each listed case runs alone with the task
  test command that names it, and a pass is refused. A file that is already true as a whole keeps its path. A
  shell harness with no report and no task test command for a case is a gap: the record says so, and Temper proves
  only that the whole file is red. In a full run, `acceptance record` runs no full test suite: the acceptance files
  are new files, and the full suite of Build runs once, at the end of the last group. A lite run has no end of a
  group: its `acceptance record` runs the full suite one time for each form of the files, and an acceptance file
  that the suite does not run is a check of agent-done acceptance (the acceptance agent repairs it). So a full or a
  lite run has three runs of the full suite (the baseline, Build, Check); a bug run has two (the baseline, Check).
  The acceptance agent also gets the Choices of the plan and the test command of each task of the group. A task
  test command that names an acceptance file and words after it (`sh harness.sh record`, `file.py::test_one`,
  `-Dtest=LimitIT#ac01`) must name one case of the list `cases` of that file in the manifest, and each listed case
  is a word of its file. Temper matches tokens only. A case counts only when it is attached to the file (`File#case`, `File::case`, `File.case`, `-k case` right after the file, or the next word after a script harness); a build goal or a flag after the file (`-Dtest=FooIT test`, `--tests FooIT`) is never a case. A file that no task names with a case needs no list, so an old
  manifest stays valid. A command that ignores its case argument still passes this check.
  Then the build agent starts one time for each task: it writes the test (`task red`: it must fail), then the code
  (`task green`: it must pass). At the start of the task the CLI records the sha256 of each code file of the task
  (its files that are not test files by name, "absent" for a new file; the content, not git, so a new untracked file
  counts), and again at each `task red` and `task green`. A red run does not count when a code file that the task
  changed was not in its final content at that red run and was in it before: at an earlier run of the task, or by
  its time of change (a file moved aside and back keeps it). `task green` then fails, and the task fails with the
  steps for a new red run; a stub that the test fails on is fine. At the end of each group, the CLI runs the check of the group and the due
  acceptance tests of the group, then makes one commit. The full test suite (the test command of the project) runs
  once in Build, at the end of the last group: a failure that no report names counts there only when the tests of
  the project write reports, else Check judges it. A group that breaks a test outside its own tests thus shows at
  the end of Build. Its first repair by rule may change the files of each group of the plan, as the cause can be
  in an earlier group; those files go into the commit of the last group. When that suite passes and its reports
  name tests, an acceptance file that no report names fails the end of Build: the test command does not run it, so
  CI will not run it. No build agent may change an acceptance test, so `build-failed` comes at once, with Write the
  test again first.
  The subject of each group commit has the title of the group, with no group id; its body says
  "Part 1 of 3 of the plan.". Each new helper file of the acceptance tests is in the manifest, and
  goes into the commit with its test. A helper file has the protection of its test: the build agent may not
  change it, and its file question offers no Allow. A file that the run made and that is in no group asks `file-no-group`;
  the question shows its `git diff --stat` line and the reason that the agent declared, or "The agent gave no
  reason". A group check, a green run or an acceptance run that skipped each test, or that wrote no new report
  when the baseline wrote reports, fails with "No test ran"; a test task that Gradle skips as up to date passes
  when each report file is as an earlier pass of the same command left it. A test run that exits 0 with each test
  skipped (for example, a test that needs Docker when Docker is not
  reachable) is never a pass, a red or "already true": the CLI says that no test ran. A `task red` that fails
  with no test report (for example on a compile error) is not a red either: the agent reads the full output
  and writes the signature of the code first. No task changes an acceptance test or its helper files, and the
  plan does not name them. A build agent that finds a wrong test runs `task wrong <id> <path>` with what is
  wrong, and stops: `build-failed` comes at once and shows its reason. When you agree, choose Write the test
  again: the acceptance agent starts at once with the reason of the agent. There is no typed step. A wrong test has one exit: Write the test
  again. A repair of Review does the same with `task wrong R<n> <path> #<n> ...`: the question `findings` then
  offers Write the test again for that test, and the acceptance agent gets the reason. Each `#<n>` names a
  finding of the repair that the test is about. Only those findings go to the test. An unknown number is refused
  (exit 2). With no number, each finding of the repair goes to the test, as before. A repair that stops and
  changes no file leaves its findings with no Repair option, except a finding that `task wrong` did not name:
  the agent stopped before it, so Repair stays possible for it. When an acceptance test fails or
  changed after the one repair, `build-failed` offers it and says what to do: choose it, and the
  acceptance agent starts at once with the facts of Temper (the failed test, its command, the failure) and writes the test again (no plan agent, no approval of the plan), and the end of the group runs
  again. The report and the text of the merge request list each test written again, with its reason.
- **Review.** A different agent reads each changed file whole, its callers, and the decision records that the
  intent names, against the intent, the plan and defects. Its findings have a level: `critical`, `high`,
  `medium` or `low`. A finding against defects at a level of `review.block-on` names its file and its line, else
  the CLI refuses `review.json`. The files of `review.guidelines` add review rules of your project to the
  packs: the review of the code and the review of the plan read each one whole, and a finding from a guideline
  names its file. A guideline never changes the form of `review.json` or the levels. A change that breaks a rule
  of the project instructions is a finding at the level medium or higher, with the file and the line of the rule
  (for example `AGENTS.md:137`). When a repair does less than its finding asks, the finding stays open. A
  criterion that holds only when a flag or a setting is on, while its default is off, is a finding at the level
  high, unless the intent says so.
- **Verify.** After each Review with new blocking findings against defects, and before the first repair by
  rule, the verify agent tries to prove each one: first with one new test file that fails because of the fault,
  run with `verify run <finding> <path>`, else by reading the code. It changes no other file and writes
  `verify.json`. The CLI judges each test run with the same red rule as a task. `verify.json` gives `expect`,
  one line of the failure message: a finding is proven only when the report of its run records a failed
  assertion (not an error) whose message holds it. A report with no kind of failure (the JSON of Jest) gives
  no proof. `proven`: the test stays, no
  repair may change it, the repair must make it pass, and it goes into the repair commit. `confirmed`: proof by
  reading, as before. `not confirmed`: the first repair by rule leaves it, and you decide in `findings`, with
  its evidence. A test that is not a red is removed. No proof test on a path of `autonomy.park-on-touch`. When
  the agent fails two times, each finding goes on as before and `report.md` says that verify did not run. When
  you accept a proven finding, its test is removed and `report.md` names it. A repair runs and commits only the
  proof tests of its own findings; the other proof tests stay out of the work tree until their repair. Write the test
  again keeps the path and the command of the acceptance test, unless the reason needs a new one (for example the
  test command of the project does not run the file): then the acceptance agent declares the new path or command in
  the manifest, with the same criteria. Temper records the test under the new path, the commit holds the new file
  and the removal of the old, and the findings follow the new path. A declared file that is missing, a name that is
  not an acceptance name, an old file still on disk, or a command that does not name the file is refused. When the
  acceptance agent fails two times, Back to the failure puts its files back and asks `build-failed` again.
- **Check.** The CLI runs each command of `check.commands`: `test`, `coverage`, `lint`, `security`. A command
  passes when it exits 0. Against a red baseline, the failed tests of the reports decide `test`: a test that did
  not fail in the baseline fails it, and with no failed test named in the reports it is not measured. Coverage
  passes when it is not below the baseline. The test command must run a test:
  no new report (when the baseline wrote reports) or each test skipped fails with "ran no test". More rows: each
  file that the run made is in a commit; no test file was deleted, and no test that ran in the baseline stopped to
  run or got a skip (the test reports of the baseline and of Check; a task with `Removes:` can delete one, and a
  test that a line `- Replaces:` names can go, and the row lists it); each decision record that the run changed (git) has its tag. git and the reports decide these rows, with no model. A command that is not set and that the build files show (for example spotless, JaCoCo, npm audit) runs at the
  baseline: when it passes there, Check runs it; when it fails there, the summaries of Intent and Plan say so,
  so that you can repair the cause or set another command before Check. Any other command that is not set is
  not measured: the summary and `report.md` say that it did not run, and give the line to add to
  `.claude/temper.config.yaml`. A failed command is a finding, with the same rule as the findings of Review:
  the first repair of Check starts with no question, then Review and Check run again; after that, Check asks
  `findings`. A lost test of the baseline gets no repair by rule: only you know if it went on purpose, so
  `findings` comes at once. The row Check and `findings` say "row" for a failed row of git and the reports, not
  "command".
- **See it.** Each approval of a document (the intent, the plan, the root cause) has the option See it. The
  picture agent (`sonnet`) reads the documents of the run and the code, and draws how the change works in the
  architecture of the repository: the services, calls, APIs, events, topics and data stores. It writes mermaid
  flowcharts in `.temper/specs/<slug>/pictures/`: `today.mmd`, `after.mmd` and, with a plan, `steps.mmd` (which step
  changes which part), and one page `index.html` with the summary, the views and a status band (Draft, or Approved
  with the date). The CLI checks only the form: the files are there, and the first line of each view starts with
  `flowchart`. A fail starts the agent one more time with the reasons; a second fail shows "No picture: <reason>"
  and the approval comes again. When the picture is newer than each document, See it opens it with no agent. The
  CLI gives the action `open`, the main conversation opens the page with the opener of the system, and the question
  `see` comes: Back to the approval, Make a video (15 s), Publish it or Stop. Make a video asks the picture agent for
  a narrated video of about 15 seconds with a video skill or tool of the session; with none, the screen shows "No
  video: <reason>", and the run goes on. Publish it asks where, as typed text, and the main conversation sends the
  page and the files of its folder there. When the change is not simple, the approval says: open the picture
  (See it) before you approve. A view with a fence (```) fails the form: the request holds the view in a fence.
- **Finish.** The CLI writes `report.md`: each criterion, each check, the risk, each finding with its result of
  verify, each repair, each answer of yours, the commits, the times (the section Time: for each stage, the agents, the
  commands and the wait for you), and the loops: each start of an agent again after a failed check, each
  repair and each move back to an earlier stage. A repair of Check is "Check, repair n" in Repairs, Loops and
  Flow. Each line of Repairs gives "#n [level] title"; the full text of each finding stays in Findings. Finish
  makes no commit: the documents of the run stay in `.temper/`, which git
  ignores. Each commit of the run has the trailers `Made-with` and `Temper-Run`, and `merge-request.md` ends with
  "Made with Temper" and the facts of the run in an HTML comment: counts, times, the loops of each agent (`loops=plan:1,build:2`), how often you chose each option, the tasks, `first-pass`, the runs of each agent with its model (`agents=build-sonnet:3,review-opus:1`), the results of verify (`verify=proven:1,confirmed:0,not:0`), the accepted findings that verify did not confirm (`accepted-not-confirmed`), the count of review guidelines (`guidelines`), the new findings after a repair by rule (`repair-new=low:1`), the push (`push=none`, `one` or `stack`), the count of changed files of `autonomy.park-on-touch` (`parks`) and, for a bug run, `fixes-temper`; no name, no path and no text of yours.
  The section Risk of `report.md` and `merge-request.md` comes from the state, git and the config, with no
  model: the changed files of `autonomy.park-on-touch`, the count of changed files that are not a test that the
  run knows, the open and accepted findings by level, the checks that were not measured, and the acceptance tests
  that changed. The section How it is proved lists the runs of the ledger: the last run of each acceptance test
  and of the test command, with the count of tests and the result (for example "mvn -q verify: 1912 tests
  passed").
  When your project has a request template, the request agent writes `merge-request.md` in its form, after Check
  and before approval 3. Temper reads the template by exact path only:
  `Default.md` of the folder `merge_request_templates` of the host (else the one file of that folder),
  `.github/pull_request_template.md`, `.github/PULL_REQUEST_TEMPLATE.md` or `docs/pull_request_template.md`. The
  agent takes each fact from the report, the intent (`rca.md` in a bug run) and the text of Temper. The CLI checks
  that each heading of the template is there in its order, and that no other line of the template stays as it
  is. Then it adds its own footer. Each text of the request has the section How it works: `after.mmd` as it is, in
  a `mermaid` block, before the footer, when you used See it in the run. When the picture is older than the
  documents, the picture agent starts one time before the text is written; when it fails, the request has no such
  section and `report.md` says "No picture: <reason>". With no See it, no picture agent starts at Finish, and the
  request has no section How it works. When the agent fails two times, `agent-failed` offers Use the text of Temper.
  Approval 3 names the text of the request, so that you read it before you approve.
  "Finish and push" pushes the branch and asks the server to open the request as a draft. A server that
  supports push options for requests opens it; when that push fails, the same push runs with no options, and you
  open the draft yourself from the link.
  When `gh` (a GitHub origin) or `glab` is installed and logged in, Temper opens the draft or writes its
  description from `merge-request.md`: the criteria, the items to confirm, the open findings and the checks that
  did not run. After a push with the draft options, the server can open the request a moment after the push:
  Temper asks the program for the request up to 5 times, 2 seconds apart. When a create fails because the
  request came in the meantime, Temper updates that request. Then Temper reads the description back, and the summary says "description verified" only when
  it is the text of the file. With no program, or an origin that is a folder, it prints the text to copy, and
  the summary says "With no gh or glab" only when no program is installed. With "One branch for each group", Temper first rebuilds the
  parts so that each repair goes into the part of its group, and builds each part alone before the push.

## The lite route

`/temper:temper lite "<feature>"`, or option 2 of approval 1 when the intent is simple. Approval 1 has no option 2 when the intent
adds a decision record or has more than 8 criteria. There is no plan:
baseline, Intent, approval 1 (with the branch), the acceptance tests, Build as one task, Review, Check,
approval 3. Before the commit the CLI checks the limits: at most 10 changed files that are not test files, and
no path of `autonomy.park-on-touch`. Above a limit, the question `lite-limit` offers "Make a plan".

## The bug run

`/temper:fix "<bug>"`: Baseline, **Root cause** (agent rca: `rca.md`, the cause with its evidence and the
proposed fix), approval 1 with the branch (from here, Temper may change your files), **Fix** (agent fix: one test that fails because
of the bug, then the fix), Review, Check, Finish. A red baseline is recorded and not asked: a failing test can
be the bug.

## The Pipeline stage

`/temper:temper pipeline`, after Finish opened the request (or on any request of the branch that is checked out).
It works with no active run. One start reads the request with `gh` or `glab`, gives a list of 12 items, does
at most one thing, and stops. Run it again when the checks of the host end.

After Finish and push, with `gh` or `glab`, Temper goes straight into Pipeline, with no question: it reads CI
each 30 s and says that it waits, then runs the Pipeline stage when CI ends (at most 60 min). A start that finds
checks that still run waits the same way, and so does the start after the push of a repair. So Finish and
`/temper:temper pipeline` reach the same result: Pipeline goes on (wait, read, repair, push, wait) until the
request is ready or a person must decide. Press Esc to stop the wait, and run the command later to go on. When CI
is green and a review bot has not read the head yet, Temper reads again each 30 s; the 60 min count from the first
wait. A bot that wrote no overview of the head 20 min after the head commit does not block item 11. Item 3 passes only when no check runs and none failed. The text of a thread shows no HTML comment and
no HTML tag.

The output starts with the state, then each open thread with its author, its place and its text, then what to do.
The 12 items are in the section Pipeline of the report. An author that `pipeline.bot-authors` does not name gets
`pipeline-author` one time: Temper keeps the answer in `.temper/pipeline/authors.json`. For a thread that Temper
cannot repair by rule, `pipeline-thread` offers to read first: the review agent reads the thread, the code and the
documents, and says what is needed (files to change, a new description, a reply) and why. With Do it, the fix
agent changes only the listed files, Temper runs the checks and commits, and the description and the reply go out
after your push. With Keep or Stop, or when the push fails, Temper drops them: a later push does not post them.
Temper does not close a thread that a proposal answers, of a person or of a bot: its author closes it.

| # | Item | From |
|---|---|---|
| 1, 2 | The request is open, and not a draft | the host |
| 3, 4 | Each required check is green; none waits, is cancelled or missing. A check that the host skipped is a pass, as the host counts it (on `glab`, when no job that blocks failed). On `glab`, a job that the host skipped because a job that may not fail failed is not measured: "skipped because <job> failed; they run after it passes". A read of the checks that fails (a timeout, an expired login) is not measured, never green | the checks of the head (GitHub), the pipeline of the head (another host, `glab`) |
| 5, 6 | No conflict with the base; no update from the base is necessary | the host |
| 7 | No blocking finding of the run is open | `run.json` of the run |
| 8 | No comment thread is open | the host |
| 9 | The description holds the run id of the run (a template or a person can change the rest) | the description that the host reads back |
| 10 | The check commands pass on the head (Temper runs them again when the head or a command changes); a command that you accepted with `pipeline-local` is accepted for that head, never pass | the CLI runs `check.commands` (test, lint, security) in the checkout |
| 11 | The newest overview of each review bot is for the head | the host |
| 12 | The quality gate passes (only with `pipeline.quality-gate`) | `quality.json`, from the review agent with the tools of a code quality service |

Items 7 and 9 are "not applicable" for a request that no run of Temper made. Each item is pass, fail, not
measured or not applicable (item 10 also accepted), and only pass, not applicable and accepted count as ready. An
item shows one time in the output: an item in Next is not in Not known again. The start ends in one state:

- **waiting**: a check runs, an overview is older than the head, the host shows a head older than the commit that
  Temper pushed, a new head has no check yet (one wait; with no check after it, the project has no CI), or the
  host computes the merge state. The line says when to run it again.
- **needs-human**: one line for each cause and what you do: an open thread of a person (Temper never answers or
  closes it), a conflict, a check that fails on the host and passes here, a manual job, a repair that needs a
  file outside the scope.
- **bound-reached**: the repairs reached a bound. One line says which; each attempt with its evidence is in the
  report.

While an agent of the stage works, the screen says **working**: you wait for nothing.
- **ready**: each item passes. Temper never merges.

**Before a repair.** The checkout must be at the head of the request with no change. A change in the work tree
(git does not track `.claude/temper.config.yaml`: that file is no change) asks `pipeline-dirty`, with each file and
the size of its change: Stash them and go on (`git stash push --include-untracked`; `git stash pop` brings them
back), Commit and push them to the request (one commit of only these files, then the wait for CI), or Stop. A
checkout that is only behind the head asks `pipeline-checkout`: Update the checkout and go on (`git fetch`, then a
fast-forward); one that is only ahead: Push them and go on. A checkout that diverged, or a request whose head the
host does not give, asks `pipeline-checkout` with Read the request again or Stop; for a diverged checkout,
"What to do" gives the git command. A start while a question waits drops that question and its data, so no later
answer uses them. A check command that fails here, while the check of the host with the same name passes on the
same head, and whose failed tests are only in files that the request does not change (or Temper cannot read which
tests failed: no report), starts no fix agent: `pipeline-local` asks Accept for this request, Run it again, or Stop.
With no check of the host of the same name, a line says so. When no repair can start, one failed required job, no
check command of that name and no `pipeline.quality-gate` ask `pipeline-gate`, in plain words with no word of
the config or of one host: "Is it a code quality check?" Yes: read its problems and repair them, Yes: I paste the link of its page (then the link, as typed text; Temper takes the
project from its `?id=`), or No: leave it failed (the check stays failed, with the reason in the report). When Temper finds no project
by itself, it asks for the link of the page; Back there brings `pipeline-gate` again. With a gate (from the
question or from the config), the review agent reads it, and its issues are a repair also while that job fails
item 3.

**One repair for each start**, in this order: a merge of the base with no conflict (never a rebase); the
command `check.commands.format`; the fix agent for a check that fails here too (the same command must pass after);
the fix agent for the issues of
a failed quality gate, all in one repair, on each file of the request except an acceptance test (each check
command must pass after it); the fix agent for an open thread
of a review bot on a file of the scope (`task red` and `task green` with one
test prove the concern). The scope is the files of the plan or `rca.md`, or the files of the request with no run;
one new test file may be outside it. A change outside the scope, on a path of `autonomy.park-on-touch`, to a
decision record or to an acceptance test, or that deletes or loses a test is not committed. After a repair, each check command runs again,
then one commit (`fix(<scope>): repair of the failed <check> check`, the reason in its body), then the question `pipeline-push`: nothing is pushed without
you. The thread of a bot closes after the push. The bounds: 2 attempts for one failure, 5 for one request. A thread at its bound, or a thread that went to
you (Temper posted its reply, or you took it), does not come again and does not stop the next repair.

**The overview of a review bot.** When each item except the draft passes, the review agent reads each new
overview of a bot and writes one concern for each line. A concern that names a file and a change gets one repair.
A draft then asks `pipeline-ready` with each concern: you decide on the quality, and Temper marks the request
ready with `gh pr ready` or `glab mr update --ready` and reads the draft field back.

## The questions

Each question has two to four options. The first option repairs the cause. An option that cannot work is not
offered. Each question has at least one option that goes on with no agent start: there is no dead end. You can
also type text: text that names an option counts as that option. At an approval, other text counts as "Change",
and the word Stop stops. At a question of typed text, the word Back returns to the question before, and nothing
changes.

A question has at most 1,500 characters, because the question tool of a host refuses more than about 2,000. A
longer question, for example the output of many failed tests or many findings, keeps its first line, the line
"The facts are above." and its line "What to do". The other lines show on your screen just before the question,
in the text of `[temper show]`. The hook of the question compares the short question, so it and the tool agree.

| Id | When | The options |
|---|---|---|
| `commands` | The first run in a repository: the config has no test command, and Temper found one | Use them / Change them / Stop |
| `guidelines` | The first run in a repository: the config has no `review.guidelines`, and `REVIEW.md` or `.claude/review-profiles/` exists | Use them / No / Stop |
| `intent-question` | The intent has open questions | One tab for each question, with two or three ready answers |
| `baseline` | The baseline is red, or there is no test command | Go on / Stop, or type the test command. After exit 127 (command not found), Run it again first |
| `approval-1` | The intent passed its checks | Approve the intent / Approve: no plan (lite) / See it / More: Change, Grill me, Teach me or Stop, Back to the approval |
| `branch` | Lite, after approval 1 | Approve: new branch / Approve: current branch |
| `approval-2` | The plan passed its checks | Approve: new branch / Approve: current branch / See it / More: Change the plan, (Review the plan, when it did not run), Grill me, Teach me or Stop, Back to the approval |
| `plan-decide` | A blocking finding of the review of the plan that only you can settle, or a blocking finding still open after the second review | Change the intent (then type the change) / Let the plan agent choose (not after its one more start) / Go to my approval / Stop. With choices of the review: A: and B: (each choice), then Change the intent (with one choice) / Go to my approval / Stop |
| `see` | "See it": the picture is open | Back to the approval / Make a video (15 s) / Publish it (then where, as typed text) / Stop. After a new video, the page opens again and the menu is Back to the approval / Publish it / Make the video again / Stop |
| `file-other-group` | A task needs a file of a different group | Allow / Change the plan / Stop |
| `file-no-group` | A task changed a file that is in no group | Allow / Remove the change and go on / Change the plan / Stop |
| `build-failed` | A step failed after its one repair (an acceptance file that the test command does not run: at once) | Repair again / Change the plan (Write the test again, when an acceptance test failed or changed; when no build agent can repair it: Write the test again / Change the plan, with no Repair again) / Check again (you changed the files; no agent starts) / Stop (and Accept the task as done, when its red run passed). In lite: Repair again / Make a plan / Check again / Stop |
| `findings` | Review or Check found a fault | Repair these findings / Accept a finding / Stop (and Write the test again, Go on, or Change the plan after a repair by rule left a finding open) |
| `repair-design` | A repair declared that it changes the design (a new setting or flag, a new public behavior, a new class) | Change the plan (full run) / Keep this repair / Undo the repair (when it has no commit) / Stop |
| `lite-limit` | Lite went above a limit | Make a plan / Check again / Stop |
| `approval-3` | Check is done | Finish / Finish and push / Change / More: Teach me, Back to the approval, Stop |
| `agent-failed` | An agent left work of the wrong form two times (a missing file counts; the line of `agent-done` then says that the agent may still run, so wait for its report) | Try again / Check my changed files (you correct the file; the same checks run, no agent starts) / Stop; for the review of the plan also Go on with no review; for Write the test again also Back to the findings, or in Build Back to the failure (the files go back as before the agent); for a repair with no declaration of its design also I decide the design (the question `repair-design`); for the request agent also Use the text of Temper |
| `second-start` | A start while a run is active | Continue the run / Abandon it and start the new one / Stop |
| `abandon` | `/temper:temper abandon` | Yes / No |
| `handoff` | `/temper:temper handoff` | Yes (write `report.md` with the open findings and the failed checks, end the run, open the lock and the commit gate) / No |
| `pipeline-head` | Pipeline: the head of the request changed with no commit of Temper | Continue with the new head / Stop |
| `pipeline-dirty` | Pipeline: before a repair, the work tree has changes that are not in a commit | Stash them and go on / Commit and push them to the request / Stop |
| `pipeline-checkout` | Pipeline: before a repair, the checkout is not at the head of the request | Only behind: Update the checkout and go on / Stop; only ahead: Push them and go on / Stop; diverged, or no head from the host: Read the request again / Stop |
| `pipeline-local` | Pipeline: a check command fails only on this computer; the check of the host with its name passes on the same head | Accept for this request / Run it again / Stop |
| `pipeline-gate` | Pipeline: no repair can start, one required job fails, and `pipeline.quality-gate` is not set | Yes: read its problems and repair them / Yes: I paste the link of its page (then the link, as typed text) / No: leave it failed |
| `pipeline-push` | Pipeline: a repair is committed and each check command passes on it | Push the repair / Keep it on this computer / Stop |
| `pipeline-reset` | Pipeline: the repairs reached a bound | Reset the counters / Stop |
| `pipeline-ready` | Pipeline: each item except the draft passes | Mark the request ready for review / Keep the draft / Stop |
| `pipeline-author` | Pipeline: an open thread has an author that is not a known bot or person | A review bot / A person |
| `pipeline-answered` | Pipeline: Temper posted its reply on a thread of a bot, and the thread is still open | Resolve the thread / Change the code / Leave it open |
| `pipeline-thread` | Pipeline: an open thread that Temper cannot repair by rule (a person, or a bot whose repair stopped) | Let Temper propose an answer / I answer it myself |
| `pipeline-proposal` | Pipeline: the review agent wrote what the thread needs and why | Do it / Reply only / I answer it myself (Post the reply / I answer it myself when nothing changes) |

## When something goes wrong

- **A failed step** (a test, a group check, a commit) gets one repair by the build agent, with the failed tests
  from the reports and the path of the full output. A second failure asks `build-failed`. A test that passes at `task red`, before the code, asks
  `build-failed` at once: a repair cannot help. `task green` with no red run says so at once, in the same start. Its note asks to move the code aside with git
  stash for the red run. The CLI then marks the task (`red_recovered`), and the summary of Build and report.md say
  "<T>: the red run came after the code (recovered with stash)".
- **The file rule.** A builder changes only the files of its group. A file of a different group is put back,
  and the task runs one more time. A file that is in no group asks `file-no-group`.
- **The findings of Review.** When each open finding of the stage can be repaired and none is on a path of
  `autonomy.park-on-touch`, the first repair starts with no question, also for a `medium` or `low` finding:
  a finding repaired now is not a comment on the merge request later. Else, and for each finding that stays
  open after a repair, Review asks `findings`. In Review, a failed row of Check has its own line in `findings`
  ("Check found 1 failed row. Check runs again after Review, and it blocks there"), not under the findings below
  the blocking level. A finding that stays open after a repair by rule gets a line:
  the fault can be in the approach of its task, not only in its code. In a full run, with a blocking finding of
  Review open, `findings` then offers Change the plan: each open finding closes, the plan agent changes the plan for them, and after your approval
  of the plan, Build, Review and Check run again with no old finding. A repair is one start of the build agent, then one commit `fix(<slug>): repair of: <title>` (or "repair of 5
  review findings", with each title in the body). Then the acceptance tests and the proof tests run, Review runs
  again, and Check runs the full test suite. A repair that breaks a test thus fails at Check, which gives the first
  repair by rule, with no question. Before it ends, the build agent of a repair declares its design: `repair design same`, or `repair design changed` with the reason (a new setting or flag, a new public behavior, a new class). A repair that changes files with no declaration fails its check. With `changed`, Temper does not commit: the question `repair-design` shows the reason and the changed files. Keep this repair commits it as before; Undo the repair puts the files back as they were before the agent, and the findings come again with no agent start; Change the plan puts the files back, closes each open finding and gives the reason to the plan agent, then your approval of the plan. When a repair puts a file back as it was before an earlier repair, the repairs go back and forth:
  Temper stops the repairs of that finding and asks you.
  A finding on an acceptance test file is not repaired by the build agent: Write the test again starts the
  acceptance agent, which may change only that test. Its new test can fail until the code is repaired; that failure
  goes to `findings`, never back to the acceptance agent. One more start by rule goes only to an agent that may
  change the failed files. The question `findings` says what to do, for example "1. Write the test again. 2. Then
  Repair these findings."
- **Stop** saves the run. `/temper:temper` with no text continues at the same question.

## The files of a run

| File | Who writes it | In git |
|---|---|---|
| `.temper/specs/<slug>/intent.md` | agent intent | No |
| `.temper/specs/<slug>/plan.md` | agent plan | No |
| `.temper/specs/<slug>/rca.md` | agent rca | No |
| `.temper/specs/<slug>/report.md` | the CLI; the Pipeline stage adds its section at the end | No |
| `.temper/specs/<slug>/run.json` | the CLI, at the end of the run: the run id, the open blocking findings, the summary | No |
| `.temper/pipeline/<branch>.json`, `<branch>.md`, `<branch>.overview.json` | the CLI (the state of the Pipeline stage, its report with no run), agent review (the concerns of an overview) | No |
| `.temper/specs/<slug>/review.json`, `plan-review.json` | agent review | No |
| `.temper/specs/<slug>/verify.json` | agent verify | No |
| `.temper/logs/`, `.temper/reports/` | the CLI: the full output of each failed run, the reports of pytest | No |
| `.temper/prompts/` | the CLI: the prompt of each agent (the agent gets only its path) | No |
| `.temper/specs/<slug>/pictures/` | agent picture: `today.mmd`, `after.mmd`, `steps.mmd`, `index.html`, and `explainer.mp4` or `no-video.txt` | No |
| `.temper/specs/<slug>/merge-request.md` | the CLI, or agent request in the form of your template (the CLI adds the footer) | No |
| `.temper/state.json`, `ledger.jsonl`, `gates.json`, `baseline.json`, `lock`, `runs.jsonl` | the CLI | No |
| The acceptance tests | agent acceptance | Yes, in the test folders of your project |
| The proof tests of proven findings | agent verify | Yes, in the repair commit |
