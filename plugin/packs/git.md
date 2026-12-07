---
stages: [plan, build, review, fix]
---

# Pack: git

The CLI makes each commit and each branch of a run. These rules are about what goes into a commit.

## Rules that block
- An agent does not run `git commit`, `git push`, `git reset`, `git rebase`, `git stash` or `git checkout`.
- No secret, key or token goes into a file of the change.
- No file that a tool makes (a build output, a log, a folder of dependencies) goes into the change.

## Rules that warn
- A group of the plan is one change that a reviewer can read alone.
- A file that a tool makes and that the project does not want in git is in `.gitignore`.
- A large file (more than 1 MB) is not part of the change, except when the task needs it.
- A change of a file only for its form (spaces, the order of imports) is not part of a task that does not
  name it.

## For each stage
- **Plan:** put each file that a tool makes, and that the change needs, in the group that makes it.
- **Review:** a break of a rule that blocks is a finding at the level `high`. A break of a rule that warns is a
  finding at the level `low`.
