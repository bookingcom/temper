# Changelog

## Unreleased

- The release job updates a release that exists for the tag, in the place of a failure.

## 0.1.0 (2026-12-08)

The first release of Temper, a plugin for Claude Code. Agents write the intent, the plan, the tests and the
code. A script runs each test, records it, and decides each check and each next step.

- `/temper:temper "<feature>"`: the full route. Intent, plan, build, review, check and finish, with your
  approval of the intent, the plan and the result.
- `/temper:temper lite "<feature>"`: a small change with no plan, at most 10 files that are not tests.
- `/temper:fix "<bug>"`: the root cause first, then a test that fails because of the bug, then the fix.
- No project file changes before you approve the plan.
- Acceptance tests come from the intent only. Each test must fail first, then pass. Build cannot change them.
- A second agent reviews the change. Each finding has a number and a level, and you repair it or accept it
  with a reason.
- Check runs the test command of your project and compares it with the baseline from before the run.
- Finish writes `report.md`. "Finish and push" pushes the branch, or one branch for each group as stacked
  merge requests, and writes the text of the merge request.
- Stop saves the run. The same command with no text continues at the same question.
- The README and the page show the logo, the tagline, a diagram of the three routes and two videos: how
  Temper works (90 seconds, with narration) and one run, start to finish (24 seconds).
- "Finish and push" asks for each request as a draft, with git push options; a server that does not support
  them gets a normal push, and the summary says to open the request as a draft.
- `tests/run.py` prints its progress every 50 tests.
- Finish makes no commit of its own: git ignores all of `.temper/`, so no file of Temper goes into a pull request.
- The README plays the two videos on github.com; the page has one title.
- Tested with Python, Maven and Gradle projects. It needs `python3` 3.9 or later and `git`, on macOS or Linux.
