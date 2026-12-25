# Temper

Temper holds AI-written code to what you approved: tests that fail first, an independent review, checks that a
script judges from evidence.

Install: `/plugin marketplace add bookingcom/temper`, then `/plugin install temper`. It needs `python3` 3.9 or
later and `git`, on macOS or Linux. Start: `/temper:temper "<feature>"`, `/temper:temper lite "<feature>"` or
`/temper:fix "<bug>"`. The flow of a run is in `README.md` and `docs/` of the repository.

## What Temper runs and changes

| Part | It reads | It does |
|---|---|---|
| The CLI, `scripts/temper.py` | The files of `.temper/`, the config `.claude/temper.config.yaml`, git | Decides each step, check and question. Writes only in `.temper/`, the commit gate and the config (with `init`, or when you answer Use them to the question `commands` or `guidelines`). Makes the branch and the commits after your approval. No network call, except the push and `gh` or `glab` (below) |
| The write guard, `scripts/guard_hold.py` (hook on `Write`, `Edit`, `MultiEdit`, `NotebookEdit`, `AskUserQuestion`) | The tool input, `.temper/state.json`, `.temper/ask.json` | One answer, "deny": a write to a project file outside `.temper/` before your approval, or a question whose words are not those of the CLI |
| The workflow guard, `scripts/guard_skill.py` (hook on `Skill`) | The tool input, `.temper/state.json`, `guard.skills` of the config | One answer, "deny", with a message to the model: during an active run, a skill that `guard.skills` names (exact names; empty by default). The skills `temper:*` always pass |
| The show text, `scripts/show_text.py` (hook on `MessageDisplay`) | The new lines on the screen, `.temper/show.txt`, `.temper/lock`, `.temper/ask.json` | On your screen only: the text of Temper in place of a line `[temper show]` (the CLI also writes `show.txt` before a long command, while a question waits, and with the facts of a question over 1,500 characters), and during a run, other text of the model in italics after `Claude:`. Changes no file, denies nothing |
| The commit gate, a git `pre-commit` hook in `.git/temper-hooks/` | `.temper/state.json`, `.temper/gates.json` | One answer, "refuse": a commit on the branch of a run while a check failed that you did not accept. The commits of the CLI go through (`TEMPER_COMMIT`) |
| The agents, `agents/*.md` | The code of the project | Write the documents, the tests and the code (below) |

Each hook says nothing on an error, with no active run, and in each other case.

**What Temper adds to your commits and requests.** Each commit of the CLI ends with two git trailers:
`Made-with: Temper <version>` and `Temper-Run: <run id>`. The run id is random and holds nothing of your request.
`merge-request.md` ends with a rule, the line "Made with Temper <version>", and an HTML comment with the facts of
the run: the route, the times, the counts of tasks, criteria, commits, findings, repairs, verify results and review guidelines, the
runs of each agent with its model, the result of Check, and the runs that ended before Finish (`.temper/runs.jsonl`). It holds no name, no email, no text of yours and no code. Temper sends it nowhere: it is
only in git and in the request. Delete the lines if you do not want them.

**Programs that the CLI starts:**

- `python3` (the CLI and the hooks, standard library only).
- `git`: to find the root and the branch, to make the branch and the commits. Only `git fetch origin` (after your approval with a new branch, for a merge of the base by the Pipeline stage, or after "Update the checkout and go on") and `git push -u origin <branch>` (after "Finish and push", or "Push the repair", "Commit and push them to the request" or "Push them and go on" of the Pipeline stage) use the network. The
  push asks the server to open the request as a draft (`-o merge_request.create -o merge_request.draft ...`); if
  that push fails, the same push runs with no options. With stacked parts, the CLI first builds each part alone
  in a temporary `git worktree`, and puts each repair into the part of its group.
- `gh` (a GitHub origin) or `glab` (any other origin with `glab` logged in), only when installed and logged in:
  after the push, to open the draft or to write its description from `merge-request.md` (it asks for the request
  up to 5 times, as the server can open it a moment after the push), then to add the labels of `request.labels`
  (a missing label is a warning); for `/temper:temper pipeline`, to read the request, close the thread of a bot after your push, post a reply that you approved, and mark the draft ready after your answer. Else Temper prints the text to copy.
- The test command of your project: `check.commands.test`, else the first that fits the root (`npm test`, or
  the `pnpm`, `yarn` or `bun` form of the lockfile; `mvn -q test`; `./gradlew test` or `gradle test`; `python3 -m pytest -q`; `make test`). In a Node project, Temper adds the report option of Vitest, Jest or `node --test` with no path, and the type check of TypeScript joins the lint command. The first run in a
  repository asks before it runs one (`commands`). It runs at the baseline, for each test of a task, once in Build (at the end of the last group; in a lite run, at `acceptance record`), and at Check. With it, the other commands
  of `check.commands` that you set. A coverage, lint or security command that Temper finds in the build files
  runs at the baseline too: when it passes there, Check runs it; when it fails, the report names it and how to
  set another. Your config always wins. Each runs with your environment and the variables of `check.env`.
- The events command, only when `events.command` is set: one JSON line of ids and times on stdin at each event of
  a run (each stage, unit, check, question, answer, repair, milestone, wait, pause) and pipeline start, with no shell and a 5 s limit; a failure never stops a run (`docs/extension-points.md`).
- The test results come from the reports that the run wrote, never from the console: the JUnit XML of Maven and
  Gradle, of pytest (Temper adds `--junitxml` to `PYTEST_ADDOPTS`), and the report file of a flag in the command
  for Jest, Vitest or node:test. The full output of a failed run goes to `.temper/logs`.

**The agents.** Each agent file names its model (the CLI reads it there): `agents/intent.md` (`opus`), `agents/plan.md`
(`opus`), `agents/acceptance.md` (`sonnet`), `agents/build.md` (`sonnet`), `agents/review.md` (`opus`), `agents/rca.md`
(`opus`), `agents/fix.md` (`sonnet`), `agents/verify.md` (`sonnet`), `agents/request.md` (`sonnet`), `agents/picture.md` (`sonnet`).

- Before your approval: intent writes only `intent.md`, plan only `plan.md`, rca only `rca.md`.
- After it: acceptance writes new test files from the intent, when each group starts; build and fix write the test and the code of
  one task; review writes only `review.json`, and also reads the files of `review.guidelines` of the config;
  request writes only `merge-request.md` in the form of the request template of your project, after Check; picture writes only in `.temper/specs/<slug>/pictures/` (views of the change and `index.html`, which the main conversation opens with `open` or `xdg-open`), after See it, and at Finish again when you used See it and a document is newer; Make a video uses a video tool of your session; Publish it sends the page only to the place that you type.
- verify writes, for each new blocking finding, one test file that must fail on an assertion with its `expect`
  message, and `verify.json`. A proven test goes into the repair commit; a test that is not a red is removed.
- Before your approval of the plan, review also reads `plan.md` and writes only `plan-review.json`: for a large
  plan (`plan.review`) or from More. A finding that only you can settle comes to you (`plan-decide`).
- Each agent reads `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `PRODUCT.md`, `DESIGN.md` (at the root or in `docs/`) and `docs/SECURITY.md` and each `.md` file of `.claude/rules/` whole; build obeys their rules, and
  review checks them. They can read other repositories with a code search tool; they write only in this one.

**The commits** (none is pushed without your click): one for each group (`feat(<slug>): <title>`, "Part 1 of 3" in the body), one for each repair or change (`fix(<slug>): repair of: ...`), one for each repair of the Pipeline stage (`fix(<slug>): repair of the failed <check> check`, with the reason in the body).
A ticket key of the request is the scope in the place of the slug, and the branch keeps it. No file of `.temper/` is committed: git ignores the whole folder. Your own git hooks run on each one.

**The skills and the packs.** `skills/grill-me` and `skills/teach-me` are talks with you behind "More"; they
change no file. `packs/*.md` are rules that the agents read: `tdd`, `security`, `architecture` (these three on by
default; `architecture` makes the agents read the decision records of the project), `quality`, `git`, `api-design` and `performance`.
A pack can be a `.md` file of yours (`packs: [tdd, ./team-rules.md]`), read by the agents of its front matter line
`stages:`, else by each agent. Project rules win over a pack file, a pack file over a built-in pack.

**Limits.** Temper is not a sandbox. A shell command can still write a file. A model can set `TEMPER_COMMIT`.
The main conversation is a model, and no rule can force it.

## Extension points

An outside tool can rely on these points. Each has a test; a break needs a new `y` (`docs/extension-points.md`).

- EP1. The config keys: the thirteen keys of `.claude/temper.config.yaml`.
- EP2. The user file: `~/.config/temper/config.yaml`, with only `events.command`, `guard.skills`, `packs`.
- EP3. The packs: built-in names, or `.md` files with the front matter line `stages: [...]`.
- EP4. The rule files: `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `PRODUCT.md`, `DESIGN.md`, `docs/PRODUCT.md`,
  `docs/DESIGN.md`, `docs/SECURITY.md`, `.claude/rules/*.md`.
- EP5. The event line: one JSON line, `format: 1`, for each event of `events.command`.
- EP6. The run files: `.temper/specs/<slug>/`, `state.json`, `ledger.jsonl`, `runs.jsonl`, the commit trailers.
- EP7. The hooks: the guard of `guard.skills` on `Skill`; `temper:*` always pass.
