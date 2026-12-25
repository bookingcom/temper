# Intent: <at most six words that name the change>

- Request: <the first line of the request>
- Created: <the CLI writes it>
- Author: <the CLI writes it>
- Status: draft

## Summary
- What: <the change, in one sentence>
- Who: <who it is for>
- Why: <why it matters>
- How: <how it works, at a high level, with no design>
- Done when: <the criteria, in one sentence>

## Request
<the request, as typed>

## Problem
<Who is affected. What happens today, and what must happen. One concrete example, with real values:
"Today a customer who ... sees ...; after the change, the customer ...". Why it matters. Mark what is a
fact (you read it in the code, a ticket or a document: say where) and what is an assumption.>

## Users
- <who acts on the change>: <what they do with it> -> <what happens next>

## What exists today
<What the code does now, with the paths of the files that you read.>

## Entry points
- <the name as a caller writes it after the change, for example `Cart.save(path)` or `Cart(Store, Clock)`> in <file> (new | existing)

## Acceptance criteria
- AC-01 [required] [unit test]: <one result that a test or a person can see> (source: <where it came from>)
  - Why: <the outcome, the risk or the workflow that it serves>
  - Proved by: <running it | running it with fakes | reading the file>
  - Example: <the input> -> <the expected value> (source: <the file, the rule or the ticket>)   (each criterion with a test tag)
- AC-02 [optional] [by hand]: <...> (proposed)
  - Why: <...>
  - No test because: <the reason that no test can prove it>
  - Proved by: by hand

## Scope
- In scope: <what the change touches>
- Not in scope: <what it does not do>
- Must keep working: <the behavior of today that must not break>

## Constraints
- <a rule that the change must obey> (source: <where> | proposed)
- <network access, config and secrets, performance, log and metric fields, rollout and fallback: each that applies>

## Project rules
<Only when a project instruction (AGENTS.md, CLAUDE.md, CONTRIBUTING.md) sets a rule that the config of Temper
does not have. Else leave out this section.>
- Branch: `<form with {user} {key} {slug}>` (source: <file>:<line>)
- Command <test|coverage|lint|security>: `<command>` (source: <file>:<line>)

## Decision records
- `<the path of a decision record that touches the change>` [obeys|changes|supersedes]: <how the change obeys it, or which decision of it the change changes or replaces>
- New decision record: <title>   (only when the change makes a new decision)
<or None apply: <reason>.>

## Assumptions
- <what you took as true for a rule that nobody decided> (because <why>)

## Open questions
- Blocking: <a decision that only the person can make, and without which the work cannot be accepted: one question, ending with ?>
  Context: <optional: your notes for the question; they are not copied to Decisions>
  - <the ready answer that you think is best>
  - <another ready answer>
- Deferred: <a decision that can come later>
  - Why the work can go on: <why>
  - Needed by: [build|review|merge|after merge]
<or None.>

## Decisions
None.

## Business Outcome
<Only when there is one: the result after the release, its metric, how it is measured and its owner, or
"baseline not yet measured". Else leave out this section.>

## Source Traceability
<Only when the request names a ticket or a document: one item for each part of the intent that came from it.>
- <Problem>: <the source>, <its section>

## Other repositories
<Only when you read code of another repository: each repository, and why. Else leave out this section.>

## Complexity
- Level: not simple
- Why: <the files that the change touches, the number of criteria, and a rule or a risk that needs a plan>
