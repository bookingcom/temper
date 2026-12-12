# Getting started with Temper

## What you need

- Claude Code.
- `python3` 3.9 or later, and `git`.
- macOS or Linux. Windows is not supported in 0.1.1.
- A git repository with a test command (`npm test`, `mvn -q test`, `./gradlew test`, `python3 -m pytest -q`,
  `make test`, or a command that you set).

## Install

In Claude Code, type `/plugin marketplace add bookingcom/temper`, then `/plugin install temper`. Then start
Claude Code again, so that it loads the hooks of the plugin.

## Your first run

1. Open Claude Code in the root of your repository. Commit or stash your changes.
2. Optional: type `/temper:temper init`. It installs the commit gate and writes the config template
   `.claude/temper.config.yaml`, with the check commands that it finds in your project (for example jacoco,
   checkstyle, ruff or `npm run lint`). Read them and change them. Temper also installs the gate at the approval
   that lifts the hold.
3. Type `/temper:temper "<what you want>"`, for example `/temper:temper "lock an account after five failed
   logins"`.
4. Temper runs the tests of your project in the background, and the intent agent writes `intent.md`. Answer
   its open questions, then read the summary and approve the intent.
5. The plan agent writes `plan.md`. For a large plan, a second agent reviews it before you see it (see
   `plan.review` below). A finding that blocks gives the plan agent one more start. Read the flow and the
   Review row in the summary. For a small plan, choose More > Review the plan when you want a review. Approve
   the plan on a new branch or on the current branch. From here, Temper writes project files and makes local
   commits. Nothing is pushed.
6. Temper builds the change group after group, then reviews it and runs your checks. When each finding (or
   failed command) can be repaired, Temper repairs them one time with no question; after that, a finding that
   blocks asks you.
7. At approval 3, read the summary and `report.md`. Choose "Finish" or "Finish and push". With "Finish and
   push", each request is a draft. When `gh` (GitHub) or `glab` is installed and logged in, Temper writes the
   description of the draft from `merge-request.md`, then reads it back to verify it. Else it prints the text
   for you to copy. The text ends with "Made with Temper" and a hidden line of counts and times, and each
   commit has the trailers `Made-with` and `Temper-Run`. They hold no name, no text of yours and no code.

A small change: `/temper:temper lite "<what you want>"` (no plan; at most 10 files that are not tests and 8
criteria, and no new decision record). A bug: `/temper:fix "<the bug>"`.

## The words

A word counts when it is the first word and nothing follows it. Each other text is a request.

| Type this | What it does |
|---|---|
| `/temper:temper` (no text) | Continues the saved run at its question |
| `/temper:temper status` | The stage, the question that waits, the last summary |
| `/temper:temper report` | `report.md` of the run, or what it holds so far |
| `/temper:temper init` | Installs the commit gate and writes the config template, with the commands it finds |
| `/temper:temper init --remove` | Removes the commit gate |
| `/temper:temper abandon` | Ends the run. Its commits, its branch and its files stay |
| `/temper:temper lite "<feature>"` | A run with no plan |
| `/temper:fix "<bug>"` | A bug run. With no text, it continues the saved run |

## The config

The file `.claude/temper.config.yaml` has six keys. Each key that is not there has its default.

```yaml
packs: [tdd, security, architecture]
review.block-on: [critical, high]
autonomy.park-on-touch: ["**/auth/**", "**/payment/**"]
plan.review: auto
check.commands:
  test: mvn -q test
  coverage: mvn -q verify
  lint: <the lint command of the project>
  security: <the security scan of the project>
check.env:
  JAVA_HOME: /opt/jdk-21
  PATH: /opt/jdk-21/bin:$PATH
```

- `packs`: the rules that the agents read. The packs are `tdd`, `security`, `quality`, `git`, `api-design`,
  `performance` and `architecture`. The default is `[tdd, security, architecture]`. With `architecture`, the
  agents read the decision records of the project (for example `docs/decisions/` or `docs/adr/`), and the intent
  names each record that touches the change.
- `review.block-on`: the levels of a finding of Review that stop the run until you repair or accept it. The
  default is `[critical, high]`. In the review of the plan, a finding at these levels gives the plan agent one
  more start.
- `autonomy.park-on-touch`: paths where Temper does no repair by rule and asks you first. The default is empty.
- `plan.review`: when the review agent reads the plan by itself, before your approval of the plan. The default
  is `auto`. See "The review of the plan" below.
- `check.commands`: the commands that Check runs. When `test` is not set, Temper finds it from the root of the
  project. Set it when the build file is not in the root. For the other three, the config wins. When one is not set,
  Temper runs the command that the build files show at the baseline, and Check runs it only when it passed
  there. A command that failed there, or that Temper did not find, is not measured: the summaries and the report
  say so, and give the line to add. Each repository has its own file, so a Java repository and a Python repository have their own commands.
  For coverage, Temper reads the last `NN%` of the output, or a report file (`jacoco.xml`, `coverage.xml`,
  `lcov.info`).
- `check.env`: the variables that Temper sets for each command of your project that it runs. A `$NAME` in a
  value is your own variable.

An unknown key or a value of the wrong form stops Temper with one clear line.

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
  of the plan agent and a second review: at most three more starts. A finding at a lower level only shows in
  the summary.
- **The summary.** The Plan summary has a Review row: each finding of the last review, "no finding", or why the
  review did not run (for example `not run: a small plan (1 task, 1 group; plan.review auto)`).
- **Start it yourself.** When the review did not run, approval 2 has More > Review the plan. The review runs,
  then the approval comes again with its findings. In that More menu, Grill me and Teach me are one option,
  "Grill me or Teach me".
- **A changed plan.** After More > Change the plan, or a change of the plan during Build, the review does not
  run again by itself. Use More > Review the plan for the changed plan.
- **When the review agent fails.** When it writes a bad `plan-review.json` two times, the question offers "Go
  on with no review".
- The lite route and the bug route have no plan, so they have no review of the plan.

## What Temper does not do

Temper is not a sandbox. A shell command can still write a file, and the main conversation is a model. The
write hold and the commit gate stop the result of a wrong step. Read "What Temper runs and changes" in
`plugin/README.md`.
