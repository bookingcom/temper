---
title: Temper
---

<p align="center"><img src="assets/temper-banner.jpg" alt="Temper. Exactly what you meant. For AI coding agents." width="800"></p>

# Temper

**Exactly what you meant.** You approve. AI writes. Temper enforces.

**Temper holds AI-written code to what you approved: tests that fail first, an independent review, checks that a
script judges from evidence.**

Temper is a plugin for Claude Code. You type what you want. Agents write the intent, the plan, the tests and
the code. A script runs each test and each check, and decides each next step. You decide three times: the
intent, the plan and the result.

## Watch

**How Temper works** (162 s): each stage, each approval with See it, and the Pipeline stage, explained with narration.

<video controls preload="none" width="100%" poster="assets/temper-explainer.jpg">
  <source src="assets/temper-explainer.mp4" type="video/mp4">
  <a href="assets/temper-explainer.mp4">How Temper works (MP4)</a>
</video>

**One run, start to finish** (24 s): a feature request goes from the intent to the finish, then the Pipeline stage marks it ready.

<video controls preload="none" width="100%" poster="assets/temper-one-run.jpg">
  <source src="assets/temper-one-run.mp4" type="video/mp4">
  <a href="assets/temper-one-run.mp4">One run of Temper (MP4)</a>
</video>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/flow-dark.svg">
  <img alt="The routes of Temper: Intent, Plan, Build, Review, Check and Finish, with three approvals; the review agent reads a large plan before approval 2, or a plan that you ask it to read; the verify agent proves each blocking finding with a test that fails; with a request template, the request agent writes the text of the request before approval 3; the lite route has no plan; the bug route starts with the root cause; after Finish, the Pipeline stage takes the request to ready for review; at an approval of a document, See it draws a picture of the change; the full test suite runs three times in a feature run: at the baseline, in Build and at Check" src="assets/flow-light.svg" width="960">
</picture>

## Install

In Claude Code: `/plugin marketplace add bookingcom/temper`, then `/plugin install temper`.

Then: `/temper:temper "<what you want>"`, `/temper:temper lite "<a small change>"` or `/temper:fix "<a bug>"`.
After the request is open, `/temper:temper pipeline` takes it to "ready for review".
The first run in a repository shows the commands that Temper found, and asks before it runs one. When it finds
review guidelines of your project (`REVIEW.md`), it asks before the review reads them.

## Why Temper

- **The script decides.** A model never passes a check. Each test run that counts is run by the script, and
  is in the ledger of the run. The script reads each result from the test reports that the run wrote, never
  from the console text, and it names no cause that it did not read. It reads closed tags in the documents and
  git, never the meaning of free words.
- **No dead end.** Each question has an option that goes on with no agent start, for example Check again after
  you change the files yourself.
- **You see each step.** A summary with a fixed form after each stage. Each finding, each repair and each
  decision of yours is shown, and is in the report. The report and the request text end with a Risk section.
  Before a step that runs your commands, the screen shows what runs and about how long. See it, at each approval
  of a document, draws how the change works in the architecture of your repository and opens the picture; then
  the request text has it in its section How it works.
- **Two reviews, and a proof.** A second agent reviews the change before you approve the result. It also
  reviews a large plan before you approve it; for a small plan, you start that review when you want it
  (`plan.review`). Both reviews read your own review guidelines with the packs (`review.guidelines`). Each blocking finding names its file and its line. Before the first repair, the verify agent
  tries to prove each one with a test that fails: a proven finding leaves a regression test in the repair commit.
- **Your project instructions.** Each agent reads `AGENTS.md`, `CLAUDE.md` and `CONTRIBUTING.md` of your project whole, and its product, design and security documents (`PRODUCT.md`, `DESIGN.md` (at the root or in `docs/`) and `docs/SECURITY.md`).
  The build agent obeys their rules, and the review gives a finding for each broken rule. A repair that changes
  the design waits for you.
- **Tests first.** The acceptance tests of each group come from the intent, before the code of that group, and no
  task can change them. Each task has a test that
  fails, then passes. A run where each test was skipped never counts as a pass.
- **Nothing changes before your approval.** A hook holds each write to a project file until you approve the
  plan. A git hook refuses a commit while a check failed.
- **Each commit holds the change.** Each file of the run is in a commit, and each stacked part builds alone
  before the push. A run that deletes or weakens a test of your project fails a check, unless a task of the plan
  replaces it on purpose on a line `- Replaces:`. Each commit has the
  trailers `Made-with: Temper` and `Temper-Run`, and the request text ends with "Made with Temper".
- **The pipeline, after Finish.** After the push, Temper reads the request with `gh` or `glab` and checks 12
  items: the checks of the host, conflicts, threads, the description, your check commands on the head, and the
  quality gate of a code quality service. It loops: it waits for CI, repairs one thing at a time with a proof, and asks before
  each push. A thread of a person always
  goes to you, and for a thread that it cannot repair by rule it reads first and proposes what is needed (a change,
  the description, a reply), done only after your yes. When each item passes, it asks you to mark the draft ready. It never
  merges. Esc stops the wait, and `/temper:temper pipeline` goes on later with the same result.
- **Git first.** Local commits on a branch. Nothing is pushed without your click. With a request template of
  your project, the request agent writes the request text in its form. After the push, `gh` or `glab`, when
  installed, gives the draft request its description, and Temper reads it back.

## Read more

- [Getting started](getting-started.md): install, the first run, the words, the config.
- [The flow of a run](flow.md): the stages, the routes and each question.
- `plugin/README.md` in the repository: what Temper runs and changes on your computer.

License: Apache 2.0. Copyright Booking.com.
