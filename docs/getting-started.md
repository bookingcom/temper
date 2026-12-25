# Getting started with Temper

## What you need

- Claude Code.
- `python3` 3.9 or later, and `git`.
- macOS or Linux. Windows is not supported in 0.1.1.
- A git repository with a test command (`npm test`, `mvn -q test`, `./gradlew test`, `python3 -m pytest -q`,
  `make test`, or a command that you set).
- For fewer tokens, start the run in a Claude Code session with few MCP servers and skills: each turn of the run
  reads the tools of the session again. Each agent reads its prompt from a file under `.temper/prompts/`.

## Install

In Claude Code, type `/plugin marketplace add bookingcom/temper`, then `/plugin install temper`. Then start
Claude Code again, so that it loads the hooks of the plugin.

## Your first run

1. Open Claude Code in the root of your repository. Commit or stash your changes.
2. Optional: type `/temper:temper init`. It installs the commit gate and writes the config template
   `.claude/temper.config.yaml`, with the check commands that it finds in your project (for example jacoco,
   checkstyle, ruff or `npm run lint`). Read them and change them. Temper also installs the gate at the approval
   that lets it change your files (the approval of the plan).
3. Type `/temper:temper "<what you want>"`, for example `/temper:temper "lock an account after five failed
   logins"`.
4. At the first run in a repository, Temper shows the commands that it found (test, lint, coverage) and asks
   before it runs one. "Use them" writes them to `.claude/temper.config.yaml`, and Temper does not ask again in
   that repository. When `REVIEW.md` or `.claude/review-profiles/` exists, one more question asks if the review
   gets these guidelines (see "Review guidelines" below). Then Temper runs the tests of your project in the background, and the intent agent writes
   `intent.md`. Answer
   its open questions, then read the summary and approve the intent. See it, at each approval of a document,
   starts the picture agent: it draws how the change works in the architecture of your repository (today, after
   the change, and the steps of the plan), and Temper opens the page `.temper/specs/<slug>/pictures/index.html`.
   From there you can go back to the approval, make a short narrated video (it costs many more tokens), or publish
   the page to a place that you name. When the change is not simple, the approval asks you to open the picture
   first. The intent tags each fact that Temper
   checks: each decision record is `[obeys]`, `[changes]` or `[supersedes]`, each source is `[confirmed]` or
   `[unconfirmed]`, and each criterion with a test gives an `Example:` line with its source. The title has at most six words. The
   folder of the run (`.temper/specs/abc-1-<title words>`) and the branch name come from it; the branch keeps the
   ticket key (`feature/ABC-1-...`).
5. The plan agent writes `plan.md`. For a large plan, a second agent reviews it before you see it (see
   `plan.review` below). A finding that blocks gives the plan agent one more start. Read the flow and the
   Review row in the summary. For a small plan, choose More > Review the plan when you want a review. A task
   that replaces an existing test on purpose names it on a line ``- Replaces: `<Class>.<method>`: <why>``. Approve
   the plan on a new branch or on the current branch. From here, Temper writes project files and makes local
   commits. Nothing is pushed.
6. Temper builds the change group after group, then reviews it and runs your checks. When your project has
   `AGENTS.md`, `CLAUDE.md` or `CONTRIBUTING.md` at the root (or `PRODUCT.md`, `DESIGN.md` (at the root or in `docs/`) and `docs/SECURITY.md`), each agent reads
   them whole: the build agent obeys
   their rules, and the review gives a finding for each broken rule. Before a step that runs your commands (the
   end of a group, the tests after a repair, Check), the screen shows what runs and about how long. Temper reads each test
   result from the reports that the run wrote, not from the console; a failed run names its failed tests and the
   path of its full output in `.temper/logs`. Each blocking finding of the review names its file and its line,
   and the verify agent tries to prove it with a new test that fails on an assertion with the expected message.
   A proven finding keeps its test, and the
   repair must make it pass; a finding that nothing confirmed asks you. When each finding (or failed command)
   can be repaired, Temper repairs them one time with no question; after that, a finding that blocks asks you.
   A test of the baseline that is gone asks you at once. A repair that changes the design (a new setting or
   flag, a new public behavior, a new class) is not committed: the question `repair-design` asks you to keep it,
   undo it or change the plan.
7. At approval 3, read the summary, `report.md` with its section Risk, and `merge-request.md`. When your
   project has a request template (for example `.github/pull_request_template.md`), the request agent writes
   `merge-request.md` in its form before approval 3. When you used See it, the text has the section How it works:
   the view after the change, as a mermaid flowchart (the picture agent draws it again at Finish when a document is
   newer than the picture). Choose "Finish" or "Finish and push". With "Finish and
   push", each request is a draft. When `gh` (GitHub) or `glab` is installed and logged in, Temper writes the
   description of the draft from `merge-request.md`, then reads it back to verify it. Else it prints the text
   for you to copy. When the server opens the draft a moment after the push, Temper asks for it again, up to 5
   times. The text ends with "Made with Temper" and a hidden line of counts and times, and each
   commit has the trailers `Made-with` and `Temper-Run`. They hold no name, no text of yours and no code.
8. After the push, Temper goes on into the Pipeline stage with no question: it waits for CI, and Esc stops the
   wait. `/temper:temper pipeline` in the checkout of the branch gets the same result later. Temper reads the
   request with `gh` or `glab` and shows the list of 12 items. It loops until the request is ready or you must
   decide: it waits for CI and the review bot, repairs a failed check, a thread of a bot or the issues of the
   quality gate and asks you to push each repair, and then asks you to mark the draft ready. It never merges. It works also on a request that no run of Temper made.
   The output starts with the state and each open thread (its author, place and text). An author that
   `pipeline.bot-authors` does not name gets one question: a review bot or a person. For a thread that Temper
   cannot repair by rule, choose Let Temper propose an answer: it says what is needed (files, the description, a
   reply) and why, and acts only after your yes. Before a repair, Temper asks you to stash or push the changes of
   the work tree, or to update a checkout that is not at the head. A check that fails only on this computer (the
   host passes it on the same commit) gets no fix agent: you can accept it for the request. One failed job with
   no `pipeline.quality-gate` asks if Temper reads its quality gate.

A small change: `/temper:temper lite "<what you want>"` (no plan; at most 10 files that are not tests and 8
criteria, and no new decision record). A bug: `/temper:fix "<the bug>"`.

## The words

A word counts when it is the first word and nothing follows it. Each other text is a request. At a question,
the typed word Stop stops, and at a question of typed text, the word Back returns to the question before with
no change. Each question has at least one option that goes on with no agent start: Check again (after you
change the files yourself), Check my changed files (after an agent failed two times), Back to the findings, Undo the repair, Use the text of Temper, or Back to the approval in a More menu.

| Type this | What it does |
|---|---|
| `/temper:temper` (no text) | Continues the saved run at its question |
| `/temper:temper status` | The stage, the question that waits, the last summary |
| `/temper:temper report` | `report.md` of the run, or what it holds so far |
| `/temper:temper init` | Installs the commit gate and writes the config template, with the commands it finds |
| `/temper:temper init --remove` | Removes the commit gate |
| `/temper:temper abandon` | Ends the run. Its commits, its branch and its files stay |
| `/temper:temper handoff` | Ends the run and keeps its record: `report.md` lists the open findings and the failed checks as handed to a person. The commit gate opens, so you finish by hand |
| `/temper:temper lite "<feature>"` | A run with no plan |
| `/temper:fix "<bug>"` | A bug run. With no text, it continues the saved run |
| `/temper:temper pipeline` | Reads the request of the branch: the list of "ready", the repairs (each push after your yes), then the mark ready. No run is active |

## The config

The file `.claude/temper.config.yaml` has thirteen keys. Each key that is not there has its default.

```yaml
packs: [tdd, security, architecture]
review.block-on: [critical, high]
autonomy.park-on-touch: ["**/auth/**", "**/payment/**"]
plan.review: auto
branch.name: feature/{user}/{key}_{slug}
review.guidelines: [REVIEW.md]
check.commands:
  test: mvn -q test
  coverage: mvn -q verify
  lint: <the lint command of the project>
  security: <the security scan of the project>
  format: <the format command, for example black . (only the Pipeline stage runs it)>
check.env:
  JAVA_HOME: /opt/jdk-21
  PATH: /opt/jdk-21/bin:$PATH
request.labels: [temper]
events.command: python3 tools/temper-events.py
guard.skills: [brainstorming, writing-plans]
pipeline.bot-authors: [review-bot]
```

- `packs`: the rules that the agents read. The packs are `tdd`, `security`, `quality`, `git`, `api-design`,
  `performance` and `architecture`. The default is `[tdd, security, architecture]`. With `architecture`, the
  agents read the decision records of the project (for example `docs/decisions/` or `docs/adr/`), and the intent
  names each record that touches the change. With `packs: []`, the agents read no pack: set it when you want only
  your own review guidelines. An entry with a `/` or the end `.md` is a file of your rules, relative to the root
  (`packs: [tdd, ./team-rules.md]`). Its front matter line `stages: [build, review]` names the agents that read it;
  with no such line, each agent reads it. When rules disagree, `AGENTS.md`, `CLAUDE.md` and `.claude/rules/` win over
  a pack file, and a pack file wins over a built-in pack. No rule changes or skips a check of Temper.
- `review.block-on`: the levels of a finding of Review that stop the run until you repair or accept it. The
  default is `[critical, high]`. In the review of the plan, a finding at these levels gives the plan agent one
  more start.
- `autonomy.park-on-touch`: paths where Temper does no repair by rule and asks you first. The default is empty.
- `plan.review`: when the review agent reads the plan by itself, before your approval of the plan. The default
  is `auto`. See "The review of the plan" below.
- `branch.name`: the form of the name of the new branch. The fields are `{user}` (the part before `@` of
  `git config user.email`), `{key}` (the ticket key of the request) and `{slug}` (from the title of the intent);
  `{slug}` must be there. The default is `feature/{key}-{slug}`, and `fix/{key}-{slug}` for a bug run. With no
  key, the field goes with the `-` or `_` next to it. A name that git refuses falls back to the default form.
- `review.guidelines`: files or folders of review rules of your project, relative to the root (each `.md` file
  of a folder). They add to the packs. No key: the first run may ask (see "Review guidelines" below). `[]`: no
  guidelines, and no question. A path that does not exist stops the run at the start.
- `check.commands`: the commands that Check runs. When `test` is not set, Temper finds it from the root of the
  project. Set it when the build file is not in the root. For the other three, the config wins. When one is not set,
  Temper runs the command that the build files show at the baseline, and Check runs it only when it passed
  there. A command that failed there, or that Temper did not find, is not measured: the summaries and the report
  say so, and give the line to add. Each repository has its own file, so a Java repository and a Python repository have their own commands.
  Temper reads the test results from the reports: the JUnit XML of Maven and Gradle, the report of pytest (it
  adds `--junitxml` to `PYTEST_ADDOPTS`), and for Jest, Vitest or node:test the report file of a flag in your
  test command (for example `--reporter=junit --outputFile=reports/vitest.xml`). When Temper finds the command
  itself and the script `test` is one call of Vitest, Jest or `node --test` with no path, Temper adds that flag.
  The type check of TypeScript (the script `typecheck`, else `tsc --noEmit` with a `tsconfig.json`) joins the lint
  command. With no report, the exit code
  decides only when the baseline wrote no report either.
  For coverage, Temper reads only a report file that the command wrote (`jacoco.xml`, `coverage.xml`,
  `lcov.info`, `coverage-summary.json`); with no report file, coverage is not measured.
- `check.env`: the variables that Temper sets for each command of your project that it runs. A `$NAME` in a
  value is your own variable.
- `request.labels`: the labels that `gh` or `glab` adds to the draft request. A label that the host does not have
  is a warning, never a stop. With no `gh` or `glab`, the report says that the labels were not set.
- `events.command`: a program that gets one JSON line on stdin at each event of a run (the start and end of the
  run and of each stage, of each task, group and agent, each check, each question, each answer, each repair, each
  milestone, each wait, each pause, and each start of `/temper:temper pipeline`). The line holds ids and times only. Temper starts
  it with no shell, in the root, and waits up to 5 s; a failure never stops the run. The fields are in
  [extension-points.md](extension-points.md).
- `guard.skills`: the skills that cannot start while a run is active (exact names). The default is empty. The
  skills `temper:*` always start.
- `pipeline.bot-authors`: the names of review bots that the host does not mark as a bot. `/temper:temper
  pipeline` treats their threads and comments as the threads of a bot. The default is empty.
- `pipeline.quality-gate`: a project key, or `auto`: the review agent then finds the project key of the
  repository, and a repository with no project makes item 12 not applicable. When CI of a head ends, the review
  agent reads the quality gate of the request with the tools of a code quality service in its session (an MCP
  server; a pack can name the tools) and writes `quality.json`; item 12
  of Pipeline reads that file. An issue with a file goes to the fix agent like a thread of a bot. The default is
  no gate: then one failed check of the request asks `pipeline-gate`, in plain words: is it a code quality check? (Yes: read its problems and repair them, Yes: I paste the link of its page,
  No: leave it failed). When Temper finds no project by itself, it asks for the link of the page.

Your own file `~/.config/temper/config.yaml` can hold `events.command`, `guard.skills`, `packs` and
`pipeline.quality-gate` for each repository on your computer. The file of the repository wins for `events.command`
and `pipeline.quality-gate`; the two lists add up, and a pack
path there is absolute or starts with `~`. Each other key there stops Temper with the line to move it. `report.md`
names the file of each of these keys.

An unknown key or a value of the wrong form stops Temper with one clear line.

Your project instructions win over this file. When `AGENTS.md`, `CLAUDE.md` or `CONTRIBUTING.md` sets the form of
a branch name or a check command, the intent declares it in its section Project rules, with the line of the
instruction that says it. Temper checks that the line exists, then uses the rule for the run; the box of
approval 1 shows each rule and says when it differs from this file.

### Review guidelines

A guideline is a file of review rules for your project, in plain words. The review of the code and the review of
the plan read each file of `review.guidelines` whole, and each file that a guideline names by path, with the
packs. A guideline adds rules. It never changes the form of `review.json`, the levels, or the rule that the
review writes only `review.json`: the review skips each part about other output (labels, scores, comments on a
request, questions to a person). A finding from a guideline names the guideline file in its claim.

At the first run, when the config has no `review.guidelines` and `REVIEW.md` or `.claude/review-profiles/`
exists, the question `guidelines` shows them: "Use them" writes their paths under `review.guidelines`, and "No"
writes `review.guidelines: []`. Temper does not ask again in that repository, and it never uses a guideline that
you did not choose. `report.md` names the guidelines of the run, and the facts count them (`guidelines=`).

An example of a `REVIEW.md`:

```markdown
# Review rules

- Each public function has a test that calls it with an empty input.
- Money is a whole number of cents, never a float.
- A new log line holds no email address and no card number.
- A new endpoint checks the role of the caller before it reads data.
- Read docs/errors.md: each new error uses a code from it.
```

### The review of the plan

The review agent (Opus) reads `plan.md` against the intent and the code. It looks for a criterion with no task,
an item of the scope or a decision record that the plan leaves out, a missing operational need, and a task
that is too big. It writes findings only. It never passes or blocks the plan: you decide at the approval.

| `plan.review` | When the review runs by itself |
|---|---|
| `auto` (default) | For a large plan only: 3 tasks or more, 2 groups or more, a task of more than 12 files, or a file of `autonomy.park-on-touch` |
| `always` | For the first plan of each run |
| `never` | Never. You can still start it from More |

- **The cost.** A review is one more Opus start. A finding at a level of `review.block-on` adds one more start
  of the plan agent, for the blocking findings only, and a second review: at most three more starts. A finding
  at a lower level is a note: it shows in the box of the review and in the summary.
- **The box.** When the review ends, a box shows each finding, the blocking ones first, and what comes next,
  before the plan agent starts again. You do not wait for minutes without the reason.
- **A finding that needs you.** When a blocking finding needs a decision that only you can make (a change of an
  accepted criterion, or a choice that the intent leaves open), the question `plan-decide` comes at once:
  Change the intent, Let the plan agent choose, Go to my approval, or Stop. Each choice of the plan agent goes
  in the section Choices of `plan.md`, and the row Decide shows it first in the Plan summary.
- **The summary.** The Plan summary has a Review row: each finding of the last review, "no finding", or why the
  review did not run (for example `not run: a small plan (1 task, 1 group; plan.review auto)`).
- **Start it yourself.** When the review did not run, approval 2 has More > Review the plan. The review runs,
  then the approval comes again with its findings. In that More menu, Grill me, Teach me and Stop are one
  option, "Grill me, Teach me or Stop", and "Back to the approval" changes nothing.
- **A changed plan.** After More > Change the plan, or a change of the plan during Build, the review does not
  run again by itself. Use More > Review the plan for the changed plan.
- **When the review agent fails.** When it writes a bad `plan-review.json` two times, the question offers "Go
  on with no review".
- The lite route and the bug route have no plan, so they have no review of the plan.

## What Temper does not do

Temper is not a sandbox. A shell command can still write a file, and the main conversation is a model. The
write guard (no change to your files before you approve the plan) and the commit gate stop the result of a wrong step. Read "What Temper runs and changes" in
`plugin/README.md`.
