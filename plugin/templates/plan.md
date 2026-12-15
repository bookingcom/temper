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
- <Optional. Each choice of the plan that the intent does not make, and its reason: a design between two options, a change to a decision record that the intent obeys, a cost that the intent does not name. Else leave out this section.>

## Other repositories
<Only when you read code of another repository: each repository, and why. Else leave out this section.>

## Sources
- <a folder, a document or a ticket that you used>: <what you used it for>
