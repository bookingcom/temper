---
stages: [build, review, fix]
---

# Pack: quality

## Rules that block
- A function does one thing. Its name says that thing.
- No logic is there two times. Use the function that has it, or make one function for the two uses.
- No code is left that nothing calls, and no code is left in a comment.

## Rules that warn
- A function has at most 30 lines, with no blank line and no comment counted.
- A module has at most 300 lines.
- Code goes at most three levels deep. Return early to make it less deep.
- A number or a text with a meaning has a name (a constant), when it is used two or more times.
- A name says what the thing is. No short name of one or two letters, except a counter of a loop.
- Use the names, the form and the patterns that the code near the change uses already.

## For each stage
- **Build:** write the smallest code that the task needs. Do not change code that the task does not name.
- **Review:** a break of a rule that blocks is a finding at the level `high`. A break of a rule that warns is a
  finding at the level `low`. Do not make a finding about the style of a line that the change did not touch.
