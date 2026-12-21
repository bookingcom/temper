# Plan: <the title of the intent>

- Request: <the first line of the request>
- Date: <YYYY-MM-DD>
- Status: draft

## Request
<the request, as typed>

## Groups

### G1: <what this part does, in words a reviewer knows>
- Files: `<path>`, `<path>`
- Check: `<one command that runs the tests of this group>`

#### T1: <one small result>
- Files: `<path>`, `<path>`
- Test: `<one command that runs the test of this task>`
- Does: <what to write: the names, the inputs and outputs, the error cases, a value for each case>

### G2: <...>
- Files: `<path>`
- Check: `<...>`

#### T2: <...>
- Files: `<path>`
- Removes: `<path>`   (only for a task that deletes a file; then it is not a guard)
- Replaces: `<Class>.<method>`: <why>   (one line for each existing test that the task replaces on purpose)
- Checks: `<case>`, `<case>`   (when the plan says that a test checks something: the test cases that check it)
- Test: `<...>`
- Does: <...>

## Scenarios

### AC-01: completed by G2
- S1: <a name>
  - Then: <the one result that the test checks>
  - Test: `<the command that runs that test>`

### AC-02: completed by G1
- S2: <a name>
  - Then: <...>
  - Test: by hand

## Design
<Optional. Only a decision that a reviewer must see: a new type, a changed interface, a stored format.>

## Choices
- [design|record|cost|note]: <Optional. Each choice of the plan that the intent does not make, and its reason: design (one of two designs), record (a change to a decision record), cost (a cost that the intent does not name), note (the order of the build, a hint: it stays in plan.md). Else leave out this section.>

## Decision records
- `<the path of a decision record that the plan touches>` [obeys|changes|supersedes]: <how>
- New decision record: <title>
<Optional. Each record that a group edits or that the plan changes or supersedes. Else leave out this section.>

## Other repositories
<Only when you read code of another repository: each repository, and why. Else leave out this section.>

## Sources
- <a folder, a document or a ticket that you used> [confirmed|unconfirmed]: <what you used it for>
