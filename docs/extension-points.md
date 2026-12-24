# Extension points

An outside tool (a team profile, a metrics bridge, a set of rules) can rely on the points below. Each point has a
test in `tests/plugin/test_extension_points.py`. A change that breaks a point comes only in a release with a new
`y` (0.y.z), with a line in `CHANGELOG.md`. A new field or a new key does not break a point.

## EP1. The config keys

The file `.claude/temper.config.yaml` of the repository has thirteen keys: `packs`, `review.block-on`,
`autonomy.park-on-touch`, `plan.review`, `check.commands`, `check.env`, `review.guidelines`, `branch.name`,
`events.command`, `request.labels`, `guard.skills`, `pipeline.bot-authors`, `pipeline.quality-gate`. A key that is not there has its default. An unknown key stops
the run with one line.

## EP2. The user file

`~/.config/temper/config.yaml` may hold only four keys: `events.command`, `guard.skills`, `packs`,
`pipeline.quality-gate`. Temper reads it first, then the file of the repository. For `events.command` and
`pipeline.quality-gate` the file of the repository wins; `guard.skills` and `packs` add up. A pack path of the user
file is absolute or starts with `~`. `pipeline.quality-gate: auto` with no project key turns on item 12 in each
repository: the review agent finds the project key. Each other key stops with the line to move it to the file of
the repository. `report.md` names the file of each of the four keys.

## EP3. The packs

`packs` holds the names of built-in packs (`tdd`, `security`, `quality`, `git`, `api-design`, `performance`,
`architecture`) and paths of pack files: an entry with a `/` or the end `.md`, relative to the root. A pack names
its stages in its front matter:

```
---
stages: [build, review]
---
```

The agents of these stages read it. A pack file with no line `stages:` is read by the agents of each stage. The
stages are `intent`, `plan`, `build`, `review`, `rca`, `fix`, `picture` (the picture agent of See it), `finish` (the request agent) and `pipeline` (the agents of the Pipeline stage). A path that does not exist stops the start.

## EP4. The rule files

Each agent reads `AGENTS.md`, `CLAUDE.md` and `CONTRIBUTING.md` of the root, `PRODUCT.md`, `DESIGN.md`, `docs/PRODUCT.md`, `docs/DESIGN.md`, `docs/SECURITY.md`,
and each `.md` file of `.claude/rules/`, whole, at the same rank. A root `SECURITY.md` is not read: on GitHub it is the vulnerability
report policy. When rules disagree, these files win over a pack file, and a pack file
wins over a built-in pack. No rule changes or skips a check of Temper. The intent declares a rule that changes a
branch form or a check command in its section Project rules, with its source `<file>:<line>`.

## EP5. The event line

When `events.command` is set, Temper starts it with no shell, in the root, with the environment of the session,
for each event, and waits up to 5 s. stdin holds one JSON line, `format: 1`:

| Field | Value |
|---|---|
| `format` | `1` |
| `event` | `run_start`, `stage_start`, `stage_end`, `unit_start`, `unit_end`, `question`, `answer`, `repair`, `check`, `milestone`, `wait_start`, `wait_end` or `run_end` |
| `stage` | `intent`, `plan`, `build`, `review`, `check`, `finish`, `rca`, `fix` or `pipeline` |
| `run` | the run id (`t-` and 8 hex digits); `null` in the stage `pipeline` for a request that no run of Temper made |
| `ticket` | the ticket key of the request, or `null`; in the stage `pipeline`, the ticket key in the name of the branch |
| `time` | UTC, ISO 8601 (`2026-12-18T10:00:00Z`) |
| `temper` | the version of Temper |
| `question` | `question` and `answer` only: the id of the question |
| `option` | `answer` only: the number of the option, or `typed`, `stop`, `back` |
| `end` | `run_end` only: `finished`, `abandoned`, `handed-off` (`/temper:temper handoff`: a person finishes by hand) or `paused` (a Stop at a question: the run continues later) |
| `resumed` | `run_start` only: `true` when a paused run continues |
| `rework` | `stage_start` and `stage_end` only: `true` when the work goes back to an earlier stage (a repair of review findings is rework of `build`, or of `fix` in a bug run) |
| `check` | `check` only: the text of the check row of the stage (a check of Temper, never text of a person) |
| `result` | `check` only: `pass`, `fail` or another result of the gates |
| `name` | `milestone` only: `spec-approved` (the first approval of the intent or the root cause) or `review-ready` (the request is open on the host) |
| `doc` | `milestone` `spec-approved` only: `intent` or `rca` |
| `reason` | `wait_start` and `wait_end` only: `baseline` (Temper waits for the tests of the project) |
| `unit` | `unit_start` and `unit_end`: `T<n>` (a task), `G<n>` (a group), `acceptance`, `request` or `picture` (an agent); `repair`, when known: the task or group that failed |
| `request` | `repair` and `milestone` `review-ready`, optional: the number of the request on the host |
| `why` | `repair` only, optional: `by rule`, `answer`, `checks` (an agent starts again after failed checks) or `findings` (a repair of review findings); in the stage `pipeline`: `check` (the fix agent repairs a failed check), `format` (the format command), `base` (a merge of the base) or `thread` (a thread of a review bot) |
| `attempt` | `repair` of the stage `pipeline` only: the number of the attempt for the request (at most 5) |
| `check` | `repair` of the stage `pipeline`: the name of the check command (`test`, `lint`, `security`, `format`), or `base` or `thread`; the event `check`: the name of its row |
| `group` | `repair` and `check`, optional: the group of the failed task or of the group check |
| `agent` | `repair` only, optional: the agent that starts again after failed checks |
| `pipeline_state` | `stage_end` of `pipeline` only: `ready`, `waiting`, `needs-human` or `bound-reached` |
| `status` | `stage_end` of `pipeline` only: `success` (ready), `failure` (a required check failed) or `unknown` (the checks did not end, or the head is not `source_sha`) |
| `request` | `stage_end` of `pipeline` only: the number of the request on the host |
| `head_sha` | `stage_end` of `pipeline` only: the head commit that the start read |
| `source_sha` | `stage_end` of `pipeline` only: the newest commit of the branch with the trailer `Temper-Run`, or `null` |
| `pipeline_id` | `stage_end` of `pipeline` only: the id of the pipeline of the head from `glab`; `null` from `gh` |

The line holds no code, no prompt, no file content and no text of a person. A failure or a timeout never stops a
run. A change that breaks the line changes `format`. A new event name or a new optional field is not a break: a
reader of format 1 ignores what it does not know.

## EP6. The run files

| File | What a tool can read |
|---|---|
| `.temper/specs/<slug>/` | `intent.md`, `plan.md` (feature run), `rca.md` (bug run), `review.json`, `report.md`, `merge-request.md` |
| `.temper/state.json` | while a run is active: `slug`, `route`, `stage`, `step`, `run_id`, `key`, `branch` |
| `.temper/ledger.jsonl` | one line for each command that Temper ran: `at`, `run`, `kind`, `id`, `command`, `exit`, `seconds`, `tests` |
| `.temper/runs.jsonl` | one line for each run that ended before Finish: `run`, `stage`, `end`, `question`, `at` |
| A commit of Temper | the git trailers `Made-with: Temper <version>` and `Temper-Run: <run id>` |

## EP7. The hooks

The hook on `Skill` denies, during an active run, each skill that `guard.skills` names, with exact names. The
skills `temper:*` always pass. With no active run, each skill passes. The hooks only deny or say nothing.
