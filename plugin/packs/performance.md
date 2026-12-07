---
stages: [plan, build, review, fix]
---

# Pack: performance

## Rules that block
- No call to a database or to a service inside a loop over items. Get the items in one call (a batch, a join,
  `IN (...)`).
- A query or an endpoint that gives a list has a limit.
- A request does not open a new connection to a database or a service. Use the pool of the project.
- State that two requests can change at the same time (a counter, a cache) changes in one atomic step, or
  under a lock.
- A claim that a change is faster has a number from a measure before and after the change.

## Rules that warn
- No file read or write that waits, in a handler of a request or in a loop of events.
- A result that costs much and that does not change often goes in a cache, with a time to live.
- A query on a large table uses an index.
- A page loads an image, a script or a part that is not on the screen only when it is needed.

## For each stage
- **Plan:** when the request asks for a faster result, one criterion gives the number to reach, and where it
  comes from.
- **Build:** do not change the code for speed when the task does not ask for it.
- **Review:** a break of a rule that blocks is a finding at the level `high`. A break of a rule that warns is a
  finding at the level `medium`.
