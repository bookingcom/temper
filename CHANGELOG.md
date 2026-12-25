# Changelog

## Unreleased

- 0.2.1 Documents: the diagrams show See it at each approval of a document, and the three runs of the full test
  suite (the baseline, the end of Build, Check). The explainer video (162 s) shows the three runs and See it at
  approval 2; the one-run video shows See it in the plan approval.
- 0.2.1 Pipeline: a change in the work tree no longer stops each repair with no word. A config of Temper that git
  does not track is no change. Other changes ask `pipeline-dirty` with each file and the size of its change: Stash
  them and go on, Commit and push them to the request, or Stop. A checkout that is only behind or only ahead of the
  head asks `pipeline-checkout` (Update the checkout and go on, or Push them and go on); one that diverged, or a
  request whose head the host does not give, asks `pipeline-checkout` with Read the request again or Stop.
- 0.2.1 Pipeline: an item shows one time in the output: an item in Next is not in Not known again. Temper compares
  item numbers for it, never the text of a line.
- 0.2.1 Pipeline is less fragile:
  - A read of the checks that fails (a timeout, an expired login) is not measured, never green. A new head with no
    check yet waits one time; the host computing the merge state is a wait; after a push, a head of the host older
    than the pushed commit counts as running.
  - A check that the host skipped is a pass, as the host counts it (on `glab`, when no job that blocks failed).
  - Item 9 reads only the run id, so a template or a person can change the rest of the description.
  - The check commands run again when a command changes on the same head. Accept for this request is for one head.
  - A start while a question waits drops that question and its data, so no later answer uses them.
  - The link of the project after "no project found" reads the gate again; Back there asks `pipeline-gate` again;
    `pipeline-gate` takes no typed text; its options name no config. A gate in the config gets its issues repaired
    also while its job fails.
  - An accepted check command is never shown as passing. Each agent of the stage gets the project instructions.
- 0.2.1 Pipeline: on `glab`, a job that the host skipped because a job that may not fail failed is not a fault of
  item 4 of its own: "skipped because <job> failed; they run after it passes". A failed job that may fail is no
  cause.
- 0.2.1 Pipeline: when no repair can start, one failed required job and no `pipeline.quality-gate` ask
  `pipeline-gate`, in plain words for each host: is it a code quality check? Yes: read its problems and repair them, Yes: I paste the link of its page, or No: leave it failed. When
  Temper finds no project by itself, it asks for the link of the page. With a gate, its issues are a repair also
  while that check fails. The Pipeline screen names what each line is about, never an item number.
- 0.2.1 Pipeline: a check command that fails only on this computer (the check of the host with the same name passes
  on the same head, and no failed test is in a file of the request) starts no fix agent: `pipeline-local` asks
  Accept for this request (item 10 accepted, never pass), Run it again, or Stop. The baseline question after exit
  127 says to install the dependencies and offers Run it again.

- 0.2.1 See it: in place of Share it, each approval of a document has See it. The new picture agent (`sonnet`)
  draws how the change works in the architecture of the repository (today, after the change, and the steps of the
  plan) as mermaid views and one page in `.temper/specs/<slug>/pictures/`, and Temper opens it (the action `open`).
  The CLI checks only the form, with one start again; a fail shows "No picture" and the approval comes again. The
  question `see`: Back to the approval, Make a video (15 s) with a video tool of the session, Publish it to a place
  that you type, or Stop. A change that is not simple asks you to open the picture before you approve. After See it,
  the merge request has the section How it works with `after.mmd`; Finish draws it again one time when a document
  is newer than the picture. With no See it, no picture agent starts at Finish. A view with a fence (```) fails the
  form, so the view cannot end its block in the request. The copy of the document and the HTML page that the model
  wrote for Share it are gone.
  Make a video removes an old video first, so the video of the plan is new; "No video" then says that the agent made
  no new video file. After a new video, the page opens again, and the menu offers Make the video again, not a first
  video. The picture shows the parts and the calls between them, at most about 12 boxes, with named arrows,
  and never a group, a task or a criterion as a box; the video shows the real example of the intent.
- 0.2.1 Project documents: each agent also reads the product, design and security documents of the project
  (`PRODUCT.md`, `DESIGN.md`, at the root or in `docs/`, and `docs/SECURITY.md`), at the rank of `AGENTS.md`. A
  security finding still blocks as before. A root `SECURITY.md` is not read: on GitHub it is the report policy.
- 0.2.1 Shorter prompts: the agent files and the two commands go from 950 to 768 lines (793 with the new picture agent): they lose the rules that repeated the prompt
  of the CLI, the templates or a pack, or only told the model how to work. Each tag that the CLI checks, each safety
  rule and each guard of a real run stays. Four conflicts with the CLI are repaired: acceptance record runs no full
  suite, no code moved aside for a red run, an undone repair is a finding, and the request agent reads its inputs as
  data, not instructions.
- 0.2.1 The principles of Temper are in the repository: `PRODUCT.md` (the product and the design rules), and the
  threat model as the section "Threat model" of `SECURITY.md`. `CONTRIBUTING.md` links them.
- 0.2.1 Faster runs: the full test suite runs three times in a full or lite run (the baseline, Build, Check) and
  two times in a bug run, not after each acceptance record, at the end of each group and after each repair. In a
  full run, Build runs it at the end of the last group; its first repair by rule may change the files of each group,
  as the cause can be in an earlier group, and the commit of the last group holds them. An acceptance file that the
  suite does not run asks `build-failed` at once, with Write the test again first: no build agent may change it. A
  lite run has no end of a group, so its `acceptance record` runs the suite one time, and an acceptance file that
  the suite does not run goes back to the acceptance agent. A repair runs its acceptance and proof tests; a repair
  that breaks a test fails at Check, which gives the first repair by rule. In a real run of 3 groups, the suite ran
  15 times, about 45 of 63 minutes of commands.
- 0.2.1 Names: the intent title has at most six words, and the slug takes six words, cut between words. The folder
  of a run with a ticket key starts with the key (`.temper/specs/abc-1-<slug>`). The number that makes a folder name
  unique (`-2`) no longer goes into the branch name.
- 0.2.1 TypeScript and Node: the commands use the tool of the lockfile (pnpm, yarn, bun, else npm). When the script
  test is one call of Vitest, Jest or `node --test` with no path, the test command adds its report option, so
  Temper reads each test (after a path, node gives the options to the tests). The type check (the script typecheck, else `tsc --noEmit` with `tsconfig.json`) joins the lint command.
  Temper makes the folder of each report path of a command before it runs. The tests of Temper have a TypeScript
  sample (`make_sample.py --ts`, Node 22.18 or later) with a copy of the end-to-end tests, and the release has the
  job `tests-typescript`.
- 0.2.1 Simpler: Temper no longer stops on files of Temper 9 in `.temper/`, and no longer reads the typed step of
  Write the test again of a run saved before 0.2.0. `tests/BEHAVIORS.md` merges the rows that share one test, and has a row for each new behavior: 721 rows,
  not 697.
- 0.2.1 Config: the file rule and the guards of a run see a change of `.claude/temper.config.yaml` also when git
  does not track it, as it holds the commands of Check. Only the Pipeline stage leaves out an untracked config, and
  a fix agent of the Pipeline that changes it is not committed.
- 0.2.1 Prompts: the build and fix agents wait for each command in the foreground; the build agent moves its code
  aside only with the steps that the prompt gives for a missing red run; the main conversation adds no option and
  changes no word of a question; the plan agent knows that a note stays hidden in plan.md. The templates of the
  intent and of the root cause give the same rules as the prompts (an `Example:` line for each criterion with a
  test tag; a title of at most six words).
- 0.2.1 Acceptance tests are less fragile:
  - Write the test again keeps the path and the command, unless the reason needs a new one (for example the test
    command of the project does not run the file): the acceptance agent then declares the new path or command in the
    manifest, with the same criteria. The commit holds the new file and the removal of the old; the findings follow.
    When it fails two times in Build, Back to the failure puts its files back.
  - The command of an acceptance test must name its file, its name or stem, or a folder of it. Exit 127 and pytest
    exit 5 ran no test, so they are never a red. The name rule no longer offers `*AcceptanceIT.java` (mvn test skips
    it). Lite skips Build for already true tests only when their runs wrote reports.
  - A test whose red run wrote no report passes at the end of its group by its exit code. A group check that
    changes an acceptance file (a formatter) gets its digest recorded again, with no blame on the build agent. Build
    output does not refuse Write the test again. A new start of the acceptance agent keeps the recorded tests that
    it does not write again, and a test never waits for a group that is done.
  - The verify agent gets the findings as data, not instructions.
- 0.2.1 Acceptance tests: each criterion with a test has an `Example:` line, and an acceptance test never computes
  its expected value with the logic that it tests.

## 0.2.0 (2026-12-23)

- 0.2.0 Pipeline quality gate: with `pipeline.quality-gate: auto` (as a user file sets it for each repository), a
  repository that the quality service has no project of gets the gate no-project, and item 12 is not applicable,
  so the request can reach ready. A named project key that the quality service does not have stays not known.
- 0.2.0 Pipeline quality gate: `pipeline.quality-gate: auto` with no project key lets the review agent find
  the project key of the repository, and the user file `~/.config/temper/config.yaml` may hold the key, so a
  profile turns on item 12 in each repository; the file of the repository wins. A new head gets 5 min for its
  first check, not 2 min, so a slow runner does not make CI look ended.
- 0.2.0 Pipeline thread: when Temper posted its reply on a thread of a bot and the thread is still open, Temper
  asks pipeline-answered: Resolve the thread (with gh or glab), Change the code (the review agent proposes a change
  of files), or Leave it open. In a real request the thread stayed open after the reply, and item 8 failed with no
  way forward.
- 0.2.0 Pipeline repair: no repair of the Pipeline stage changes an acceptance test after Build: each fix prompt
  says so, a change to one is not committed, and an issue of the quality gate in an acceptance test is named as
  yours. A wait for a review bot that has not read the head polls each 30 s, and the 60 min of the wait count
  from the first wait: in a real request CI was green, the wait ended at once, and the question came back each
  minute. A review bot that writes no overview of the head within 20 min does not block item 11 (a bot that
  only replies in threads never writes one). The line of a wait says what Temper waits for: CI, or the review
  bot. The scope of a repair commit is the ticket key, like each commit of the run.
- 0.2.0 Pipeline after Finish: after Finish and push, Temper goes straight into the Pipeline loop with no
  question, and so does a start that finds checks that still run and the start after the push of a repair. Finish
  and /temper:temper pipeline reach the same result; Esc stops the wait. The question pipeline-watch is gone; an
  open one of an older state file still takes its answer.
- 0.2.0 Pipeline repair: a thread of a bot that went to the person (Temper posted its reply, the person took it,
  or its repair stopped) does not go to the fix agent again, and a thread at its bound does not stop the other
  repairs. The issues of a failed quality gate are one repair of the fix agent, before the threads, with no test
  that must fail first, on each file of the request except an acceptance test; each check command must pass after
  it. The screen says working while an agent works, and
  the bound shows one line: each attempt is in the report. In a real request one thread that needed a decision
  came back after each reset and blocked the repair of 19 issues of the quality gate.
- 0.2.0 Pipeline wait: the wait after Finish and push sends the start of the stage one time, with the run of the
  base. A failed read of the host after a good read in the wait for CI does not end the wait: Temper reads again until
  60 min. A host that never answers ends the wait at once.
- 0.2.0 Pipeline quality gate: with pipeline.quality-gate: <project key>, the review agent reads the quality
  gate of the request with the tools of a code quality service in its session when CI of a head ends, and writes
  quality.json (with no direct tool, it finds the tools in the tool catalog of the session). Item 12 reads only
  that file. A failed gate shows each failed condition and the first issues; the
  issues go to the fix agent as one repair. A real request failed its gate (8 new issues,
  78% coverage on new code), and Temper did not see it.
- 0.2.0 Pipeline loop: a start that finds checks that still run, and the start after the push of a repair, wait
  for CI, so the loop goes on until the request is ready or a person must decide. Item 3 (CI green)
  passes only when no check runs. The waiting state has one Next line. The text of a thread shows no HTML comment
  or tag. End here sends the end of the stage with its state.
- 0.2.0 Build repair: when Build starts on a newer commit than the plan, a new numbered file of the plan that main
  took in between gets the next free number in plan.md and in the tasks, and the build agent gets the new name. In a
  real run the plan made a new decision record 0023 after main added another 0023, and two repairs did not rename it.
- 0.2.0 Acceptance repair: a new acceptance test whose own run ran no test (it does not compile yet) is not called
  "not run by the test command" when the run of the project fails: its module stops, so the reports cannot name it.
  In a real run Temper told the acceptance agent to write a Java test again for this reason.
- 0.2.0 Plan review repair: a finding that only the person can settle can name at most 2 choices, and the
  question plan-decide offers each choice as an option, with a line that says what to do. A plan choice starts the
  plan agent with it; an intent choice starts the intent agent with it. In a real run the claim named two choices,
  and the question offered only the general options.
- 0.2.0 Pipeline repair: with glab, the trigger jobs of child pipelines are checks of the request. In a real run
  the CI ran in child pipelines, so Temper saw 0 checks, item 3 passed, and the wait for CI ended at once.
- 0.2.0 Pipeline repair: task red of a thread repair obeys the rule of Build: a run whose reports show no failed
  test, or that wrote no report, is not a red. In a real run, a build failure with no test counted as a red. The
  prompt of the fix agent also shows the task test commands of the plan of the run, as the form of one test.
- 0.2.0 Pipeline repair: a first start that stops at the author question sends stage_start first. Its answer goes
  out with the run of the question, so a reader can pair the two (a real run, 2026-12-22).
- 0.2.0 FG repair: the review after Write the test again is told that the acceptance agent wrote the test again,
  and that this repair may change it. In a real run, the review said that the repair did not touch the test.
- 0.2.0 FG repair: a later review is told which kept finding has a file that an earlier repair of the run changed.
  It judges that finding against the file as it is now, not against the diff of the last repair only.
  The line names only the repairs after the review that found the finding.
- 0.2.0 FF repair: a JUnit 5 parametrized case with its types and its index, name(String, int)[1], matches its
  case of a line - Checks: (a real run, 2026-12-22). Before, only one trailing group came off.
- 0.2.0 FK repair: a failed test whose name has a class word of the harness before the file name (acceptance.
  acceptance_limit) counts as the acceptance test again. Only words of another folder of the path block it.
- 0.2.0 FK repair: the checks of the acceptance agent skip build output that the project does not ignore. The
  project test run after acceptance record writes target/ in such a Maven project, so the step could never pass.
- 0.2.0 FE repair: after a missing red run, the order check starts again, so the recovery that Temper advises
  (move the code aside, red, put it back, green) counts. The summary says "recovered with stash" only when the code
  of the task was there at the refused green run.
- 0.2.0 FK repair: after a failed project test, acceptance record runs the test command again, also when the
  acceptance files did not change: the cause can be outside them. Only a pass is kept.
- 0.2.0 FI repair: a task test command that names an acceptance class with its package (com.x.FooIT.case,
  com.x.FooIT#case), with a star or quotes, or a path with backslashes, names the file and its case.
- 0.2.0 FK repair: a failed test counts as an acceptance test only when the name has the file name first or after
  the last folders of the file, so tests.unit.test_api is not tests/acceptance/test_api.py.
- 0.2.0 FG repair: two `task wrong` calls in one repair of Review keep the test and the reason of each call, so
  each finding goes to Write the test again with its own test. In Build, the acceptance agent gets the reason of
  each test. A call that names a finding wins for it; a call with no number covers each other
  finding.
- 0.2.0 FD: the code review prompt calls the plan findings "the findings of the last review of the plan", as the
  code sends each one.
- 0.2.0 FF repair: Temper reads the lines `- Checks:` after the acceptance tests ran at the end of the group,
  so a case that an acceptance test checks counts. When the test of a task wrote no report and no other run names
  its case, the summary says that Temper cannot tell; it does not stop the group.
- 0.2.0 FJ repair: when the reports name the acceptance file or its cases, a passed test of another file (an
  earlier group, in a run of a whole folder) does not make the new file weak.
- 0.2.0 Pipeline: the push of a proposal no longer closes the thread of a bot. The proposal and the reply say that
  Temper does not close the thread, and now it does not.
- 0.2.0 Pipeline: the stage_end of an answer to pipeline-ready or pipeline-push carries source_sha, pipeline_id
  and status, as the stage_end of a start does.
- 0.2.0 Pipeline: Temper reads each page of the review threads on GitHub, not only the first 100. With more than
  20 pages, the open threads are not measured.
- 0.2.0 Pipeline: Keep, Stop or a failed push at pipeline-push drop the reply and the description of a proposal.
  A later push no longer posts the old reply or replaces the description of the request.
- 0.2.0 FF: a case of a line `- Checks:` matches a report name that ends with `[..]` or `(..)`, so a
  parametrized pytest test or a JUnit 5 test that ran and passed no longer stops the group.
- 0.2.0: a run saved before that change, which waits at the typed step of Write the test again, asks about the
  test, and its typed text goes to the acceptance agent, not to the plan agent. Back and Change the plan drop the
  old key.
- 0.2.0: Write the test again starts the acceptance agent at once, with no typed step and no ok. The agent gets
  the reason of the build agent from task wrong, or else the facts of Temper: the failed test, its command and
  the failure.
- 0.2.0 FF: a plan task line `- Checks: <case>` names the test cases that its test checks. At the end of the
  group, a named case that no test of the group ran and passed stops the group. With no reports, the summary of
  the group says that Temper cannot tell. The plan agent writes the line; the review of a plan finds a claim with
  no line. A plan with no line `- Checks:` stays valid.
- 0.2.0 FB: each criterion of intent.md has a line `  - Proved by: <running it | running it with fakes | reading
  the file | by hand>`. The intent check refuses an unknown value, and a missing value in a run that starts now
  (state `proof_required`); the intent of an earlier run stays valid. The acceptance agent gets the value of each
  criterion, and only a test of `reading the file` reads the text of a source file. The intent agent writes each
  criterion as an observable result; a placement or order rule only when it matters, with the reason.
- 0.2.0 FA: acceptance tests have a name of their own: a folder named `acceptance`, or the word acceptance as one
  part of the file name (`test_<name>_acceptance.py`, `<name>_acceptance.sh`, `<Name>AcceptanceTest.java`,
  `<Name>AcceptanceIT.java`). The plan check fails a task file with such a name, or one that is an acceptance test of
  the run; `acceptance record` refuses a new acceptance file with another name. The plan agent and the acceptance agent
  know the pattern. A recorded entry keeps its path; the samples in `tests/acceptance/` match already.
- 0.2.0 FK repair: after acceptance record, a failed project test command whose reports name no test counts
  only when the baseline of that command wrote reports. A command that writes no report cannot show that the
  failure is not a red acceptance test of now; Check judges it.
- 0.2.0 FM: when the output file of an agent does not exist at `agent-done`, the line says that the agent may
  still run and that the caller must wait for its report. The commands say to run `agent-done` only after the
  report of a background agent. A missing file still counts as an attempt.
- 0.2.0 FL: `acceptance record` refuses a new acceptance file that the test command of the project does not run:
  the reports of the project test run after the record name tests, and none of the file. CI would never run it.
  When the reports name no test, or the tests failed in the baseline, the record says that Temper cannot tell,
  and goes on.
- 0.2.0 FG repair: `task wrong R<n> <path> #3 #5` names the findings of the repair that the wrong test is
  about. Only those go to Write the test again, and Repair stays possible for the others. An unknown number is
  refused (exit 2). With no number, each finding of the repair goes to the test, as before.
- 0.2.0 FE: when Temper asked for the red run of a task after its code (task green with no red run, or
  a repair for a missing red run), the summary of Build and report.md say that the red run came after the code
  (recovered with stash). The CLI sets the flag `red_recovered` on the task.
- 0.2.0 FJ: `acceptance record` proves that each check can go red, not only the whole file. With reports, a
  test that passes before the code, or a listed case that no failed test names, is refused. With no report, each
  listed case runs alone with its task test command and must fail. A harness with neither is named as a gap.
- 0.2.0 FI repair: the case check took the build goal `test` after `-Dtest=FooIT` or `--tests FooIT` as a case
  name, and blocked a valid Maven or Gradle run. Now only a word attached to the file counts.
- 0.2.0 FI: the acceptance agent gets the Choices of the plan and the test command of each task of its group. At
  `acceptance record` and agent-done, a task test command that names an acceptance file and words after it must
  name one case of the new optional list `cases` of that file in the manifest, and each listed case must be a
  word of the file. Temper matches tokens only; a manifest with no `cases` stays valid when no task names a case.
- 0.2.0 FG repair: a real run crashed in the question `findings` after `task wrong R<n>`: a finding with no
  file (a criterion not implemented) and a finding on a code file were sorted together. Write the test again now
  names the test files only.
- 0.2.0 FE: the red run of a task must come before its code. Temper records the sha256 of each code file of the task at task start, at each task red and at each task green (the content, so new untracked files count). A red run does not count when a code file had its final content before it and not at it (code written first, moved aside for the red run, put back); a stub before the red run is fine.
- 0.2.0 FD: a blocking finding of the plan review that is still open after the second review goes to the
  question plan-decide, which names each one, before approval 2. The plan agent does not start a third time. The
  code review gets each finding of the last plan review as an item to check.
- 0.2.0 FC: a question has at most 1,500 characters. A longer one (a group failure with many failed tests, many
  findings) keeps its first line, "The facts are above." and its What to do line; the other lines go to the show
  text before the question. Before, the question tool refused it and the hook refused any shorter form.
- EP3: the pack stage `pipeline`. A pack with `stages: [pipeline]` reaches the agents of the Pipeline stage (the
  fix agent that repairs a failed check or a bot thread, and the review agent that reads a thread or an overview).
- 0.2.0 FK: Build runs the test command of the project after `acceptance record` and at the end of each group. A new failed test that is not an acceptance test of now, and that did not fail in the baseline, goes back to the acceptance agent, or fails the group.
- 0.2.0 FG: a repair of Review can declare `task wrong R<n> <path>` when the fault is in an acceptance test.
  The question `findings` then offers Write the test again, and the acceptance agent gets the reason. Before, a
  build check that failed because of a line in an acceptance test had no route in Review: two repairs stopped,
  and only Accept and Stop were left.
- 0.2.0 FH: a new end state, `/temper:temper handoff`. It writes `report.md` with the open findings and the
  failed checks as handed to a person, ends the run, and opens the lock and the commit gate. Before, after Stop
  the commit gate refused each commit, and only abandon was left, which kept no record. The commit gate and the
  Stop text name it.
- Pipeline commits say what changed and why, from a real request: `fix(<scope>): repair of the failed test
  check`, `style(<scope>): the format command of the project`, `chore(<scope>): merge main into the branch`,
  `fix(<scope>): answer the review thread on <path:line>`, and for a proposal its own line, with the reason in
  the body. Before: `fix(<scope>): pipeline thread`.
- Pipeline output, from a real request: the state comes first, then each open thread with its author, place and
  text, then what to do; the 11 items are in the report. An unknown author of a thread gets the question
  `pipeline-author` (a review bot or a person). For a thread that Temper cannot repair by rule, `pipeline-thread`
  offers to read first: the review agent says what is needed (files, the description, a reply) and why, and
  `pipeline-proposal` (Do it / Reply only / I answer it myself) acts only after your yes. A run of Temper before 0.2.0 has no run.json: items 7 and 9 say so and do not block.
- Pipeline after Finish and push: with `gh` or `glab`, Temper waits for CI. It reads CI each 30 s and runs the
  Pipeline stage when CI ends (at most 60 min). Esc stops the wait; `/temper:temper pipeline` goes on later.
- Events, from a real run of an events command: a repair of the plan after its review sends `repair` with the
  stage `plan`. Finish starts when Check ends, so `stage_start` of `finish` comes before approval 3 and the
  request agent. The tests never read the user file (`tests/isolate.py`), also in a run of one folder: a user
  file with `events.command` sent test events to the real command.
- Events: each stamp of a run is an event. New events `unit_start` and `unit_end` (a task, a group, the acceptance
  agent, the request agent). `repair` comes also when an agent starts again after failed checks, and has the
  optional fields `why`, `unit`, `group` and `agent`. A repair of a group has the stage `build`, not
  `build · g1`. The stage `pipeline` sends `stage_start` and `stage_end` with `pipeline_state`, `status`,
  `request` and `head_sha`, and its question and answer. `format` stays 1. A test checks each stamp of the code.
- More events for a metrics tool: `check` (each check row of a stage, with its result), `milestone`
  (`spec-approved`, `review-ready` with the number of the request), `wait_start` and `wait_end` (Temper waits for
  the baseline), `run_end` with `end: paused` at a Stop and `run_start` with `resumed` at the continue, and
  `stage_start`/`stage_end` of `build` with `rework` for a repair of review findings. `repair` has the number of
  the request when one is open. The end of the pipeline stage has `source_sha` (the commit that Temper delivered)
  and `pipeline_id` (`glab`); `status` is `unknown` when the head is not that commit.
- Pipeline repairs (in work): item 10 runs the check commands on the head. One start makes at most one repair:
  a merge of the base with no conflict, the new `check.commands.format`, or the fix agent for a check that fails
  here too. Each check command runs again, one commit, then the question `pipeline-push`; nothing is pushed
  without the person. A file outside the scope, a path of `autonomy.park-on-touch`, a decision record or a lost
  test stops the repair with no commit. The bounds: 2 attempts for one signature, 5 for one request, then the
  question `pipeline-reset`. The event `repair` has `attempt` and `check`.
- Pipeline threads (in work): the twelfth config key `pipeline.bot-authors` names review bots that the host does
  not mark. An open thread of a bot on a file of the scope is a repair of the fix agent, proved with `task red`
  and `task green` with the same command. After the push, Temper closes that thread. A thread of a person is
  never repaired and never closed.
- Pipeline ready (in work): when each item except the draft passes, the review agent reads each new overview of a
  review bot and writes `.temper/pipeline/<branch>.overview.json` (one concern for each line). A concern with a
  file and a change is a repair of the fix agent, one time. A draft gives the question `pipeline-ready` with the
  concerns: Mark the request ready (`gh pr ready` or `glab mr update --ready`, then the draft field is read back),
  Keep the draft, or Stop. Temper never merges.
- Each finished run writes `run.json` in its folder: the run id, the open blocking findings and the summary
  lines. With it, the Pipeline stage measures item 7 (no open blocking finding) and item 9 (the description that
  the host reads back holds the run id and the summary). The section Pipeline is the last section of
  `report.md`, or `.temper/pipeline/<branch>.md` with no run: the list, each attempt and each answer.
- Documents of the Pipeline stage: the README, the page, `docs/flow.md` (a section, four questions, the files),
  `docs/getting-started.md` (step 8, the word `pipeline`), `plugin/README.md`, the diagrams (a row Pipeline),
  the explainer video (a scene "To ready for review", 143 s) and the one-run video (the last lines).

## 0.1.2 (2026-12-19)

- An event of an answer keeps the stage of its question and comes before the start of the next stage; each time
  event keeps the stage of its stamp (the rehearsal of 2026-12-18).
- `events.command` expands a `~` at the start of each part, as a pack path does: `~/bridge.py` works.
- The tests never read the user file of the developer: `tests/run.py` points `TEMPER_USER_FILE` to no file.
- `docs/extension-points.md` and `plugin/README.md` list what an outside tool can rely on: the config keys, the
  user file, the packs, the rule files, the event line, the run files and the hooks. Each point has a test; a break
  comes only with a new `y` and a line here.
- A workflow guard: `guard.skills` names the skills that cannot start while a run is active (a hook on the tool
  `Skill`; exact names, empty by default). It denies with a message to the model, with no question to you. The
  skills `temper:*` always pass.
- The agents read each `.md` file of `.claude/rules/` with `AGENTS.md` and `CLAUDE.md`, at the same rank. The intent
  can declare a rule of such a file in Project rules, with its path and line as the source.
- A pack can be a `.md` file of the project: `packs: [tdd, ./team-rules.md]`. The agents of the stages of its front
  matter line `stages:` read it; with no such line, each agent. A path that does not exist stops the start with what
  to change. The project rules win over a pack file, and a pack file wins over a built-in pack.
- `request.labels`: `gh` or `glab` adds the labels to the draft request. A label that the host does not have is a
  warning, never a stop; with no `gh` or `glab`, the report says that the labels were not set.
- `report.md` has a section Time: for each stage, the time of the agents, of the commands and of the wait for you.
- The events command (`events.command`): one JSON line (`format: 1`) on stdin at `run_start`, `stage_start`,
  `stage_end`, `question`, `answer`, `repair` and `run_end`, with ids and times only. No shell, a 5 s limit; a failure
  never stops a run and gives one warning line in `report.md`.
- A user file, `~/.config/temper/config.yaml`, with only `events.command`, `guard.skills` and `packs`: a profile on
  the machine of a person needs no change in each repository. The repository file wins for `events.command`; the
  lists add up. Each other key there stops with where to move it. `report.md` names the file of each key.
- The release runs four jobs at the same time: the tag check and the tests of Python, Maven and Gradle
  (`tests/run.py --all --only python|maven|gradle`). The release waits for the four; a failed job cancels the others.
- A new headline, "Exactly what you meant.", in the README, the home page and the banner, with the line "You approve.
  AI writes. Temper enforces." in the text. A new sentence about Temper in each description: "Temper holds AI-written code to
  what you approved: tests that fail first, an independent review, checks that a script judges from evidence."
  The two videos and the poster of the teaser show the new headline; the teaser starts with the logo and the name.

## 0.1.1 (2026-12-17)

Lessons of a second real run, a passive measure of use, and a review of the plan before you approve it.

- Simpler acceptance tests, from real runs 4 to 6 (2026-12-16): most bugs came from the hidden tests and from the
  exceptions for a changed test.
  - The acceptance agent writes the tests of a group when that group starts, for the criteria that the group
    completes, from the intent and the code of the earlier groups: so a test calls the real names. Each test
    stays in the project; no file moves into `.temper/acceptance/files/`, and the check "a hidden test still
    builds" is gone.
  - No task changes an acceptance test or its support files, and the plan does not name them. A wrong test has
    one exit: Write the test again, with the text of the person. In Build, `build-failed` of a failed or changed
    acceptance test offers it and says what to do; the acceptance agent writes the test again, with no plan agent
    and no approval of the plan, and the end of the group runs again. "Correct the acceptance test" is gone. The
    report and the text of the merge request list each test written again, with the reason.
  - The build agent declares a wrong acceptance test with `task wrong <id> <path>` and its reason (a field, not a
    text that Temper reads): `build-failed` comes at once, with the reason as evidence, and offers Write the test
    again. After it, the task runs again. The question of typed text shows the reason of the agent, and the answer
    `ok` gives it to the acceptance agent (real run 7: the person did not know what to type).
  - An e2e sample has a support file: it goes into the commit of its group, and a task that changes it gets the
    file question with no Allow.
  - The question `findings` advises Write the test again first only for a blocking finding on a test. A lower
    finding on a test stays a note: the advice is Repair these findings, or Go on (real run 5: one start of the
    acceptance agent for a low finding).
  - Write the test again in Build and in Review uses one check: a change in place, or a rename that the manifest
    declares, and no other changed file.
- The question `baseline` names the failed tests that are in files that git does not track, and says what to do:
  remove them, then type the test command (a real run, 2026-12-16: the test files of an abandoned run made the
  baseline red). Temper matches the names of the test reports to the paths of git, and reads no text of a file.
- CI: the secrets scan takes the gitleaks image from the GitHub registry (Docker Hub refused the pull on the
  runner), and the job `quality`, which only repeated the result of the other jobs, is removed. The job
  `release` restores the Maven and Gradle files of `quality` and builds each Java sample one time before the
  suite (the first release run of 0.1.1 failed: the Java copies downloaded them at the same time).
- Fewer agent starts, from a real run (2026-12-16: one enum value was a task of its own, about 1M tokens): the
  plan agent puts a task of one value, one record or one signature into the task that uses it, and the review of
  the plan gets the list of the tasks whose files another task of their group holds, to ask for a merge.
- No dead end, from a real run (2026-12-15): each question has an option that goes on with no agent start.
  `agent-failed` offers Check my changed files (you correct the file, the same checks run again); `build-failed`
  of each route and `lite-limit` offer Check again (you change the files, the checks run again); a file question
  with no Allow offers Remove the change and go on; the More menus offer Back to the approval, and Grill me,
  Teach me and Stop are in one submenu; each question of typed text takes the answer Back. A table test lists each
  question in each state that asks it.
  The typed word Stop stops the run at a question with options; at an approval it is no longer a change request.
- Temper never decides by a free string search (a real run, 2026-12-15). The document form of 0.1.1 changes, and
  an old document with no tags fails its check:
  - Each line of Decision records in `intent.md` and `plan.md` has a closed tag: ``- `<path>`
    [obeys|changes|supersedes]: <how>``, `- New decision record: <title>`, or `None apply: <reason>.` The words of
    a line never count ("with no schema change" counted as a change).
  - A criterion that checks a value has a line `Example: <the input> -> <the expected value> (source: ...)`; the
    intent agent reads the rule of the code that gives the value, and the acceptance agent uses these values.
    Temper checks the form of the line (a real run, 2026-12-15: an acceptance test guessed 100.00 where the rule
    gives 80.00).
  - `Needed by:` of a deferred question is `[build|review|merge|after merge]`; a question needed before Build is
    a blocking question.
  - Each line of Sources in `plan.md` is `[confirmed|unconfirmed]`, and each line of Choices is
    `[design|record|cost|note]`; the row Decide of the Plan summary shows only design, record and cost.
  - The plan row "each decision record that the plan changes, the intent changes too" compares the tags of the
    plan with the tags of the intent. A record that a group edits needs the tag changes or supersedes.
  - The records of the project come from git at the base of the run: a record that the run writes is not a
    record that the intent only obeys.
  - Check has the new row "each decision record that the run changed has its tag", from git: a changed record, or
    a record that a new record supersedes (its header `Supersedes:`), needs its tag.
  - A record that the review says the change does not obey needs a high finding with the field `record`.
  - The acceptance agent reads each decision record of the intent.
  - The guard of the tests reads git (a deleted test file) and the names of the test reports (a test of the
    baseline that did not run, or is skipped, in the last run of the test command). It reads no text of a test
    file: no count of test functions, skip marks or assertions. With no report names, the row is not measured.
  - The check of an acceptance test that names a removed file is gone: the acceptance run at the group end is
    the truth.
  - The proposals of check commands read the build files as data (the plugins of each pom, the scripts of
    `package.json`, the tables of `pyproject.toml`, requirement names, `setup.cfg` sections); for Gradle, the
    baseline asks Gradle for its task names. A word in a comment proposes nothing.
  - Temper reads the fields that it stored (the effect and the criterion of a finding, the kind of a failure, an
    answer and a commit), never the words of a text that it wrote.
  - A draft request and its link come from the JSON of `gh` or `glab`, never from the push text. With no program,
    the Finish summary says that the push asked for a draft and Temper cannot read the request.
  - Coverage comes only from a report file (JaCoCo, Cobertura, lcov, Istanbul), never from a percent in the
    output; the proposal for pytest-cov writes `coverage.xml`, and Go gets no coverage proposal.
  - The section Risk counts as known tests only the acceptance tests, the proofs and the files of the reports.
- A review repair runs and commits only the proof tests of its own findings; the proof test of each other open
  finding waits in `.temper/review/proofs/` until the repair of its finding, so the test command does not run it.
  A failed proof test is linked to its finding (`proof_of`): the question findings says that it comes from that
  finding, and Repair does not offer it.
- Write the test again can rename the acceptance test: git shows the old file deleted and one new test file in its
  folder, the manifest names the new path and its command, and the acceptance entry follows.
- A review repair or a change of approval 3 whose one more start by rule fails again brings the question findings
  at once, with no second Review (a real run, 2026-12-15: a Review of 8 minutes came first, with no result).
- After Write the test again fails two times, `agent-failed` offers Back to the findings: Temper puts back the
  files that the acceptance agent changed and asks the findings again with the line Tried.
- The slug and the branch come from the title of the intent (`rca.md` in the bug run) at its first check, before
  approval 1, not from the words of the request. The branch keeps the ticket key: `feature/ABC-1-<slug of the
  title>`.
- A test run reads only the report files that it wrote or changed (a stamp before and after the command, no time
  window), so a record no longer takes the report of the run before it; coverage reads its report files the same
  way.
- The log of a failed run has the line number of its ledger record in its name, so a second run of the same kind
  and id keeps the log of the first.
- A group check, task green, task guard, acceptance or proof run that skipped each test, or that wrote no new report
  when the baseline wrote reports, fails with "No test ran"; a test task that Gradle skips as up to date (each
  report file as the last pass of the same command, or the baseline, left it) still passes, on a new commit too.
  The plan agent writes check commands that run tests.
- No impossible task (a real run, 2026-12-16): after Write the test again, the new test failed as it must, because
  the code was not repaired yet. Temper sent that failure to the acceptance agent, which may change only the test,
  refused its correct "no change", and started it again: a loop. Now one more start by rule goes only to an agent
  that may change the failed files. A rewritten test that fails goes to the question findings, and the code gets
  its repair there.
- A finding that Review keeps open after Write the test again took it is not locked to the test any more: its test
  half is done, and the next repair of the build agent takes the rest (a real run, 2026-12-16: Temper offered
  Write the test again for the same finding, with nothing left in the test to change).
- Fewer tokens in the main conversation (a real run, 2026-12-16: its context grew to 259K tokens, and each turn
  read it again). The prompt of each agent goes to a file under `.temper/prompts/`; the agent gets one line with
  its path, so the prompt never enters the main conversation. `next` prints compact JSON.
- A support file of an acceptance test has the protection of the test (a real run, 2026-12-16: a repair changed
  the helper of two acceptance tests so that a test passed, and `file-no-group` offered Allow for it). Its file
  question offers no Allow, as for the test: Remove the change and go on puts it back with no agent start. The
  group end names each changed file of a test, its support files too. `build-failed` of a changed
  acceptance test says what to do: Change the plan when the test is wrong, Repair again when the code is wrong.
- The report keeps wall time and names each gap of more than 30 minutes with no step, no test run and no wait for
  an answer (a real run, 2026-12-16: the laptop slept 3 hours in Build): "Gaps: 3 h 3 min ... (16:25 to 19:28)".
- A Check row that passed and failed again gets a new finding; the repairs of that row now count for it, so Repair
  is not offered after two repairs (a real run, 2026-12-15).
- The question findings says what to do, from its options and the fields of the findings: for example "1. Write
  the test again. The new test can fail until the code is repaired: that is right. 2. Then Repair these
  findings."
- The acceptance agent never mocks a class, an interface or a port of the project (for example
  `mock(SomeProvider.class)`); the prompts of Build and of Write the test again say so (a real run, 2026-12-16: a
  mocked quota provider let a test pass while the real flow refused the claim).
- The intent agent runs on opus (it was sonnet): the intent is the base of each later stage, and two real runs
  (2026-12-15) missed a rule of the code in the intent, so an acceptance test was wrong (the owner, 2026-12-15).
- From a review of a real merge request (2026-12-16): each agent prompt names the project instructions
  (`AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`) to read whole; the build agent obeys their rules, and the review
  gives a finding (medium or higher) for each broken rule, with the file and line of the rule. The review keeps a
  finding open when its repair does less than it asked, and gives a high finding for a criterion that holds only
  when a flag or setting is on while its default is off.
- A repair may not change the design without you (a real run, 2026-12-16: a repair of a medium finding added a
  feature flag, a config key and a test class of 165 lines). Before it ends, the build agent of a repair runs
  `repair design same` or `repair design changed` with the reason; a repair that changes files with no
  declaration fails its check. With `changed`, Temper does not commit: the new question `repair-design` offers
  Change the plan, Keep this repair, Undo the repair (the files go back, the findings come again) and Stop.
- The text of the request follows the template of the project (a real review, 2026-12-16). Temper reads the template
  by exact path only: `Default.md` of the folder `merge_request_templates` of the host (else the one file of that
  folder), `.github/pull_request_template.md`, `.github/PULL_REQUEST_TEMPLATE.md`, `docs/pull_request_template.md`.
  After Check, the new request agent (sonnet) writes `merge-request.md` in that form from the report, the intent and
  the facts; the CLI checks that each heading of the template is there in its order and that no other line of the
  template stays as it is, then adds its own footer. When the agent fails two times, `agent-failed` offers Use the
  text of Temper. Approval 3 names the text, so you read it before you approve.
- The section How it is proved of `merge-request.md` lists the runs of the ledger: each acceptance test and the
  test command, with the count of tests and the result (for example "mvn -q verify: 1912 tests passed").
- The project instructions are the source of truth of the repository (the owner, 2026-12-16). The intent agent
  declares each rule of `AGENTS.md`, `CLAUDE.md` or `CONTRIBUTING.md` that the config of Temper does not have, in
  the optional section `## Project rules`, one fixed line each with its source: ``- Branch: `<form>` (source:
  AGENTS.md:103)`` or ``- Command <test|coverage|lint|security>: `<command>` (source: <file>:<line>)``. The new
  intent row "each project rule has its form and its source" checks the form, that the source is a project
  instruction and that its line exists. A declared rule wins over `.claude/temper.config.yaml` for the run; the
  box of approval 1 has the row Project rules, and says when a rule differs from the config. A declared test
  command that is not the command of the baseline runs the baseline again before Build. When the config gives
  coverage the same command as test, a declared test command is the coverage command too, so the suite runs one
  time for both (a real run, 2026-12-16: it ran two times, at the baseline and at Check).
- The new config key `branch.name` sets the form of the branch name, with the fields `{user}` (the local part of
  `git config user.email`), `{key}` (the ticket key) and `{slug}`. The default is `feature/{key}-{slug}`
  (`fix/{key}-{slug}` for a bug run). With no key, the field goes with the `-` or `_` next to it. A name that git
  refuses falls back to the default form.
- The report, from a real run (2026-12-16): a repair of Check is named "Check, repair n" in Repairs, Loops and
  Flow, not a repair of Review; each line of Repairs gives "#n [level] title", and the full text stays in
  Findings; the row Check and the question findings name a failed row of git and reports a row, not a command.
- A test that a task replaces on purpose has its own line in the plan: ``- Replaces: `<Class>.<method>`: <why>``.
  The guard of lost tests accepts a declared name and Check lists it; another form fails the plan check. A lost
  test gets no repair by rule: the question comes at once (a real run, 2026-12-16: the repair by rule renamed new
  tests back to the old names, so a test named `...IsNotClaimable` asserted that the item is accepted).
- After a push with the draft options, Temper asks the host for the request up to 5 times, 2 seconds apart, and a
  create that fails because the request came in the meantime updates that request (a real run, 2026-12-16: the
  host made the request a moment after the push, `glab mr create` failed, and the description stayed empty).
  The Next row says "With no gh or glab" only when no program is installed.
- From an audit of the claims of 0.1.1 (2026-12-15), Temper reads fields, git and the manifest, not words:
  - The form of a ticket key is in one place (`repo.KEY`), and the start keeps the key of the request in the
    state; the scope of the commits and the branch name use it.
  - A push with the draft options that fails runs again with none, and its exit code decides.
  - A time event of a question keeps its kind and the id of the question in two fields (`{"event": "asked",
    "id": "build-failed"}`); the waits, the report and runs.jsonl read the fields.
  - The rename of an acceptance test takes its new file from git and the manifest of the acceptance agent, not
    from the words of a file name.
  - The build agent reads the check of lost tests as the CLI makes it: from the test reports, with no count of
    cases or assertions.
- The plan agent puts each class that implements a changed interface or port, the test doubles too, in the task
  that adds the method (a real run, 2026-12-15: a missed test double made the task ask question B).
- The Check run of the test command in a Gradle project passes when Gradle skips its test task as up to date:
  Build changed no input of the tests (a full suite run, 2026-12-15: the rule of the commit and the work tree
  failed each Check run of the Gradle sample).
- With Python 3.9 and 3.10 (no TOML parser), a table header `[tool.coverage.run]` of pyproject.toml also gives
  the table `tool.coverage`, as the parser does (CI of Python 3.9, 2026-12-15).
- The screen, from a real run (2026-12-15):
  - The start line says why an agent starts again: "Intent · update for your 3 answers", "Plan · change for your
    text (after Build)", "· change for your text".
  - The steps repair and review again show "(if needed)" until a blocking finding makes them run.
  - Before a step that runs commands of your project (the end of a group, the checks after a repair, Check), the
    screen first shows what runs and about how long, from the last run of each command in the ledger: "Temper ·
    Review · checks after repair 5: 3 acceptance tests, the test command · about 5 min · started 06:39" (a real
    run, 2026-12-16: these steps ran for minutes with nothing new on the screen). No setting is needed.
  - A start of the agent of a stage after failed checks says so: "Plan · again for 1 failed check".
  - In Review, a failed row of Check has its own line in the question findings ("Check found 1 failed row.
    Check runs again after Review, and it blocks there"), not under "below the blocking level".
  - While the questions of the intent wait, the steps show "your answers ▶", not "your approval ▶".
  - The box of approval 1 has the rows Answers and Records. A file name longer than the box breaks after a "-"
    inside the box.
  - A blocking question holds only the question; the notes of the agent go to a nested line `Context:`, and the
    section Decisions gets only the question.
  - The stage time shows the time of Temper and, when you took a minute or more, the time with your answers, from
    the first start of the stage to its last end.
  - An answer in the section Decisions names the person by `git config user.name`, not "the person".
  - The Check run of the test command, and the test run after a repair, fail with "ran no test" when they write no
    new report (the baseline wrote reports) or skip each test.
  - The commit of a group has no group id in its subject ("Part 1 of 3 of the plan." is in its body); the commit
    of a review repair says "repair of: <title>" or "repair of 5 review findings".
  - The end of a stage counts one time, and the question of typed text after Change the plan has its own time
    event: the report counts each question once, and the time of Build pairs its starts and ends.
  - `acceptance record` does not run again a test that did not change since its last record.
  - During a long command of the CLI (a group check, an acceptance test, a task green or guard run, the baseline
    again at the start of Build), the screen
    shows `Temper · Build · G3 · group check · <command> · started 08:37`.
  - Question B (`file-no-group`) shows the size of each change from git (`+10 -1`, `new file`, `deleted`) and the
    reason that the agent declared with `task need`, or "The agent gave no reason".
  - While a question waits, the screen says "Temper · Build · waits for your answer (build-failed)", under the box
    of the question or with the rows of where the run is, not the start line of the last agent.
  - A reason of an agent longer than 300 characters ends at a word with "…" and the path of a file under
    `.temper/reasons/` that holds the whole text.
  - The box of a review of the plan names the round of that review: after Change the intent, the first review of
    the new plan no longer says "second review".
- The review of the plan: before your approval of the plan, the review agent reads `plan.md` against the
  intent. A finding that blocks gives the plan agent one more start, then a second review. The Review row of
  the Plan summary shows each finding of the last review, "no finding", or why the review did not run; you
  decide at the approval. When the review agent fails two times, `agent-failed` also offers Go on with no
  review.
- The new config key `plan.review` (`auto`, `always`, `never`; default `auto`) limits the cost of the review of
  the plan. With `auto`, the review runs by itself for a large plan only: 3 tasks or more, 2 groups or more, a task
  of more than 12 files, or a file of `autonomy.park-on-touch`. A changed plan is not reviewed again by itself. When the review did not
  run, More > Review the plan at approval 2 starts it; in that menu, Grill me and Teach me are one option.
- The review of the plan, from a real run: a box shows its findings before the plan agent starts again; only the
  blocking findings go to the plan agent; a blocking finding that only you can settle (`decide: person`) comes
  to you in the new question `plan-decide` (Change the intent / Let the plan agent choose / Go to my approval /
  Stop). The start line of a repair of the plan names the count of its findings.
- The section Choices of `plan.md`, the new plan row "each decision record that the plan changes, the intent
  changes too" (your approval accepts it), and the row Decide first in the Plan summary show what the plan
  decided that the intent did not.
- A deferred question of the intent whose Needed by is before the approval of the intent fails the check of the
  blocking questions.
- Under the start line of each agent, the screen shows where the run is: the stages of the route and the steps
  of the stage of now, with ✓ and ▶, and the time of the last start of the same agent when it took a minute or
  more. The model gets the start line only.
- The plan agent gives a task at most 12 files, except for a change of a name and its callers. The Plan summary
  marks a task with more files as large, and shows it also after the first four tasks of its group.
- `report.md` says why the review of the plan did not run, and marks a review that you started from More. The facts
  of the run add `plan-review-start` (auto, asked, small, never, failed, changed or none), `plan-findings` (by
  level, over each review of the plan) and `large-tasks`.
- Each commit of Temper ends with two trailers: `Made-with: Temper <version>` and `Temper-Run: <run id>`. The
  run id is random and holds nothing of the request.
- `merge-request.md` ends with the line "Made with Temper <version>" and an HTML comment with the facts of the
  run: counts and times only, with no name, no text of the person and no code.
- A run that you abandon leaves one line in `.temper/runs.jsonl`: its stage and how it ended (a Stop at a named
  question, an agent that failed, a failed Check, or left). The next run that finishes counts them in its
  facts, one time.
- A commit that takes each changed path (lite, the bug run, a repair, a change) leaves out a file that was
  changed before the run and that the run did not touch.
- A commit after an agent ran `git rm` no longer fails.
- A `task red` that fails with no test report (for example on a compile or import error) is not a red: the agent
  reads the full output and writes the signature of the code first, so that the test fails on its assertion.
- A changed acceptance test gets a repair note that says to undo the change, or to stop with the reason. Its
  `build-failed` question names the exit: Write the test again.
- One rule says what a red run is (`ledger.not_red`): `task red`, the evidence of a task, the acceptance tests
  and lite use it. Before, `task red` called a compile error "fails, as it must" and the evidence of the task
  then refused the same run.
- One failure path for the three routes (`failure.py`): full, lite and the bug run share the repair by rule, the
  repair note and the `build-failed` question. Each route gives only its own options. Before, each route had its
  own copy, and the fixes of a real run reached only the full route.
- One function for each check that two places ran: park-on-touch, the checks of intent.md and the checks of the
  acceptance tests.
- The build agent reads one list of what the CLI checks, also the checks that no prompt stated (a hidden
  acceptance test still builds, coverage, skips and asserts), and runs tests through the `task` commands: the
  shell of an agent can differ from the shell of Temper. The other prompts say each rule one time, shorter.
- The facts add `choices`: how often the person chose each option, by question, with no typed text or path.
- `task green` refuses a task with no red run at once, with the steps to make the red run. Before, the missing
  red run cost one repair round.
- A test that passes at `task red` before the code asks the person at once, with "Accept the task as done"
  first. Before, a repair by rule started the agent again with "Repair the code", which could not help.
- The options of `build-failed` keep one order. Before, the same failure moved "Change the plan" first.
- Check measures more with no config line. Each lint, security or coverage command that the build files show
  and that the config does not set runs at the baseline; Check runs it when it passed there. When it failed
  there, the summaries of Intent and Plan say so, so you can repair the cause or set another command before
  Check. Before, a real run measured no lint while its poms had spotless.
- Review starts its first repair with no question when each open finding can be repaired (and none is on a
  path of `autonomy.park-on-touch`), also for `medium` and `low` findings: fewer comments on the merge request.
  A failed command of Check follows the same rule: one rule for each stage. While a repair waits, the Next line
  of the summary names it.
- The facts give the loops of each agent (`loops=plan:1,build:2`), not only a total, so a team sees which stage
  loses time.
- Each request takes its name (the slug) from the title of the intent when the intent first has one, not at
  approval 1 and not from the words of the request: the summary, the questions and approval 1 of a real run with
  a request that was only a URL named it "run".
- A long title of a finding of the review of the plan is cut at a word and ends with an ellipsis, as each title of a finding is: a real run read
  "AC-06 is marked complete while the wire is", the opposite of the finding.
- When no red run of a task is a red, the last red run gives the reason. A real test-only task first failed to
  build, then its test passed at each red run; Temper said "it did not build", so it offered no Accept.
- The question `baseline` takes the test command as typed text. The option "Give a command" and its second
  step are gone.
- One form for each question (`terminal.ask`) in the place of three copies.
- The repair note of an agent that ran `task stop` gives its reason first, and says to stop again when it is
  still true.
- A task with no `task red` run gets a repair note that asks for the red run (keep the test, undo the code for a
  moment, run `task red`, restore the code), not "Repair the code". The note has no output of the test run, and
  the output in each note leaves out the banners of code generators and the JVM warnings about `sun.misc.Unsafe`.
- When the coverage command is the test command (for example `mvn verify` with JaCoCo), the baseline and Check run
  it one time, not two times, and read the coverage from that run.
- In lite, a request that is only a URL gives a commit title from the title of the intent, not the URL.
- A test command that exits 0 with each test skipped (for example Testcontainers with no Docker) is never a pass,
  a red or "already true". Temper reads the test reports of the run, and says that no test ran when each test of
  the reports was skipped.
- Temper does not offer lite when the intent adds a decision record or has more than 8 criteria, even when the
  intent agent wrote `simple`. The summary of Intent says why.
- The intent agent runs `temper.py check intent` before it ends: the checks of the CLI, with no write. In a real
  run, 3 of 5 starts of the intent agent only repaired the form. `acceptance record` also prints the checks of
  `agent-done acceptance`, so the acceptance agent repairs them before it ends.
- When an answer or the scope leaves a criterion of the ticket unmet, the intent agent writes it in Not in scope
  and names the ticket that owns it only after it read that ticket.
- A new run starts with no check and no acceptance test of the last run. Before, `report.md` listed the checks of
  an earlier run, and a failed check of that run could block a commit.
- When a repair fixes the finding of a criterion, `report.md` and `merge-request.md` say "implemented, and the
  test proves it, after repair N", not the verdict of the first review.
- The READMEs, the page, `docs/flow.md`, `docs/getting-started.md`, the flow diagram and the two videos show the
  review of the plan, the limits of lite, skipped tests and the marks of Temper.
- Intent: a code name in backticks in the section Decision records (for example `isOpen()`) no longer fails the
  check "each section exists". Only a text in backticks that ends with `.md` is the path of a record.
- Temper never guesses the result of a test run. It reads the test reports that the run wrote (JUnit XML of
  Maven Surefire and Failsafe and of Gradle in each module, pytest through `PYTEST_ADDOPTS`, the file of a report
  flag such as `--outputFile` of Jest and Vitest), not the console text. A run is red when it fails and its
  reports show a failed test. A failed run with no report is not a red when the baseline wrote reports; when the
  baseline wrote none, the exit code decides. "Same as the baseline" compares the failed tests. The text patterns
  of the console (the build errors, the summary lines, the help text and the frames of the build tool, and the
  Maven `.txt` reports) are gone.
- A failed run shows its failed tests (at most 10, with the first 3 lines of each message) or that it wrote no
  report, then the path of its full output in `.temper/logs/`. Temper names no cause that it did not read.
- The first run in a repository asks the question `commands` before any command runs: "Temper found these
  commands. Use them?", with the test, coverage, lint and security commands of the build files. Use them writes
  them to `.claude/temper.config.yaml`, so Temper does not ask again there; Change them writes them and stops, so
  you can change them. For Vitest, Jest and node:test the question gives the flag that writes a report; for a
  tool that writes none, Temper uses only its exit code. A run with no command found asks nothing new.
- The test limit of the CLI grows (11000 lines at the end of 0.1.1): the reader of the test reports, the questions of the first run, the
  verify agent, the review guidelines, the way back to the plan from Review, the design of a repair, the request
  agent, the project rules and the rule of no impossible task. The end-to-end samples hold a config with their test command, and the task commands of the
  Maven and Gradle samples write a JUnit report, as their test tools do.
- A finding of the review at a level of `review.block-on` must name its file and its line. The CLI refuses a
  `review.json` with a blocking finding with no place, as each other form fault: one more start of the review
  agent, then `agent-failed`. The findings that the CLI makes from the criteria and the scope do not change.
- The verify agent (`agents/verify.md`, Sonnet): after each Review with new blocking findings against defects,
  and before the first repair by rule, it tries to prove each one with one new test that fails because of the
  fault, run with `verify run <finding> <path>`. Proven: the test stays, the repair must make it pass, and it goes
  into the repair commit. Confirmed by reading: as before. Not confirmed: the first repair by rule leaves it, and
  you decide in the question findings, with the evidence. A test that is not a red is removed. The summary, the
  question, `report.md`, `merge-request.md` ("How it is proved") and the facts (`verify=`) show each result.
- A red is a proof only when the report proves the fault: `verify.json` gives `expect`, one line of the failure
  message of the test, and a finding is proven only when the report of its run records a failed assertion (not an
  error) whose message holds that text. A report with no kind of failure (the JSON of Jest) gives no proof, only
  confirmed or not confirmed. The finding line and `report.md` show the message of the report.
- The facts add `repair-new` (the new findings and failed checks right after a repair by rule: the highest level
  and the count, `0`, or `none`), `tasks`, `first-pass` (each acceptance test passed at the end of its group with
  no repair in Build), `agents` (the runs of each agent with its model, for example `build-sonnet:9`) and, for a
  bug run, `fixes-temper` (the fix changes a line that a commit of a Temper run made). The line of an abandoned
  run in `.temper/runs.jsonl` adds `tasks`, `agents` and `loops`.
- The facts add `accepted-not-confirmed`: the count of accepted findings that verify did not confirm (`none` when
  verify did not run).
- The question findings says when a finding is still open after a repair by rule: the fault can be in the approach
  of its task, not only in its code. In a full run, with a blocking finding of Review open, it then offers Change the plan: each open finding closes (the
  report says "closed: you chose Change the plan"), the plan agent gets them, and after your approval of the plan,
  Build, Review and Check run again with no old finding.
- A failed run whose reports show no failed test is not a red: another step failed (for example a lint goal after
  the tests).
- Check reads no console text: against a red baseline, the failed tests of the reports decide. When the reports
  name no failed test, the test row is not measured, with the reason. The baseline counts its failed tests from
  its reports, not its "failing lines".
- The verify agent gets the folders of the tests that the run knows (the acceptance tests and the test files of
  the reports), or "none known yet".
- The facts add `push` (`none`, `one` or `stack`) and `parks` (the count of changed files of
  `autonomy.park-on-touch`).
- The reader of the test reports reads the folders and the files in one sorted order on each system.
- After a push, `merge-request.md` stays the text that the server got: the end of the run no longer writes it
  again with a newer time, so it always matches the description that Temper verified.
- The texts and the videos no longer say "the hold": they say that Temper changes no file of your project until
  you approve the plan, and that from there it may change your files and commit. The hook is "the write guard".
- The default `tests/run.py` runs a Maven and a Gradle copy only of the end-to-end tests where the build tool
  matters (`JAVA_TESTS`): about 7.7 minutes, not 17.5. `--all` runs every copy, for a release.
- The workflow quality runs the default suite on main after each merge of a pull request, and no longer runs each
  week. A run on main is never cancelled by a newer merge.
- `tests/run.py` starts the end-to-end tests first and sets `MAVEN_OPTS` for a short JVM start (yours wins): the
  full suite went from about 20 to about 17.5 minutes on 18 cores.
- The docs, the page, the flow diagram and the two videos show the test reports, the questions of the first run,
  the verify agent, the facts, the section Risk and the review guidelines.
- The review guidelines of the project: the config key `review.guidelines`, a list of files or folders relative to
  the root (each `.md` file of a folder). The review of the code and the review of the plan get their paths and
  read each one whole, with the packs (`packs: []` leaves only your guidelines). A guideline adds review rules; it
  never changes the form of `review.json` or the levels. The first run asks one question (`guidelines`) when
  `REVIEW.md` or `.claude/review-profiles/` exists and the key is not set: Use them, or No (`[]`, no question
  again). A path that does not exist stops the run at the start. `report.md` and the facts (`guidelines=`) count
  them. The config of init no longer keeps its example commands under the commands that it found.
- A section Risk in `report.md` and `merge-request.md`, from the state, git and the config, with no model: the
  changed files of `autonomy.park-on-touch`, the count of changed files that are not a test that this run knows
  (the acceptance tests, the proof tests of verify, and a test file that a report names; no guess from the words of
  a command or a file name), the open and accepted findings by level, the checks that were not
  measured, and the acceptance tests that changed. One line when each is empty.

## 0.1.0 (2026-12-09)

The first release of Temper, a plugin for Claude Code. Agents write the intent, the plan, the tests and the
code. A script runs each test, records it, and decides each check and each next step.

- `/temper:temper "<feature>"`: the full route. Intent, plan, build, review, check and finish, with your
  approval of the intent, the plan and the result.
- `/temper:temper lite "<feature>"`: a small change with no plan, at most 10 files that are not tests.
- `/temper:fix "<bug>"`: the root cause first, then a test that fails because of the bug, then the fix.
- No project file changes before you approve the plan.
- Acceptance tests come from the intent only. Each test must fail first, then pass. Build cannot change them.
- A second agent reviews the change. Each finding has a number and a level, and you repair it or accept it
  with a reason.
- Check runs the test command of your project and compares it with the baseline from before the run.
- Finish writes `report.md`. "Finish and push" pushes the branch, or one branch for each group as stacked
  merge requests, and writes the text of the merge request.
- Stop saves the run. The same command with no text continues at the same question.
- The README and the page show the logo, the tagline, a diagram of the three routes and two videos: how
  Temper works (90 seconds, with narration) and one run, start to finish (24 seconds).
- "Finish and push" asks for each request as a draft, with git push options; a server that does not support
  them gets a normal push, and the summary says to open the request as a draft.
- `tests/run.py` prints its progress every 50 tests.
- Finish makes no commit of its own: git ignores all of `.temper/`, so no file of Temper goes into a pull request.
- The README plays the two videos on github.com; the page has one title.
- The release job updates a release that exists for the tag, in the place of a failure.
- Lessons of a first real run, all in this release:
  - Each file of the run must be in a commit. A new file of the acceptance agent goes in the list `support` of
    its test, and goes into the commit of that test. Build asks about a file that no group holds, and Check
    fails when a file of the run is in no commit.
  - Stacked parts: a repair goes into the part of the group that owns its file, and each part is built alone in
    a clean worktree before the push.
  - The draft request gets its text as its description: with `gh` for a GitHub origin, else with `glab`, when
    the program is installed. Temper reads the description back and says "verified" only when it is the text
    of the file. Else the text stays in a file to copy.
  - Decision records: Temper finds the decision folders of the project. The intent names each record that
    touches the change, the plan has a task for each new record, and the review says if the change obeys each
    one. The `architecture` pack is on by default.
  - Check fails when the run deleted a test of the project, or a test file has fewer tests, more skipped
    tests or fewer assertions, unless a task of the plan removes it.
  - A blocking question with the answer "Not known yet" is a fail that you accepted, not a pass.
  - A plan source that is "missing" or "unconfirmed" goes back to the plan agent.
  - `init` writes the check commands that it finds in the build files (Maven, Gradle, npm, Python, Go, a
    Makefile). A command that is not set is "not measured", and the summaries say how to set it. Coverage
    comes from the output, or from a JaCoCo, Cobertura, lcov or Istanbul report.
  - The review agent runs on Opus. It reads each changed file whole and the
    callers of the change.
  - A repair that undoes its own first attempt stops, and Repair is not offered again for its findings. The
    second attempt of a repair amends its commit. A repair commit says what it fixed, with no words of Temper.
  - report.md has a section Loops, and a test pins the limit of each loop.
  - Each row of the ledger names its run. A baseline that passed keeps no failing lines.
- Tested with Python, Maven and Gradle projects. It needs `python3` 3.9 or later and `git`, on macOS or Linux.
