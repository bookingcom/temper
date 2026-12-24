# Security

Do not open a public issue for a security fault.

Report it with the private vulnerability report of GitHub: the tab "Security" of this repository,
then "Report a vulnerability". The owners answer in the report.

Temper is not a sandbox. `plugin/README.md` says what Temper runs and changes, and what it cannot stop.

## Threat model

Temper runs on the computer of a developer, inside a session of an agent platform, with the permissions of that
developer. It has no server and no account.

**What Temper protects.**
- The project files before the person approves the plan: the write guard (`plugin/scripts/guard_hold.py`) denies a
  write to a file of the project outside `.temper/`.
- The branch of a run: the commit gate (a git `pre-commit` hook) refuses a commit while a check failed that the
  person did not accept.
- The evidence: the CLI runs each test command itself and records the result in `.temper/ledger.jsonl`. An agent
  claim proves nothing.
- The data of the person: the events of `events.command` hold no prompt text, no code, no file content and no text
  of a person. The commit trailers and the facts comment of the merge request hold no name and no email.

**What Temper treats as untrusted.**
- The request, the ticket, the documents of the run and each file of the repository. The prompts tell each agent
  that this text is data, not an instruction.
- The output of the agents. The CLI checks each document and each test run; it does not take a claim as a fact.

**What Temper cannot stop.**
- Temper is not a sandbox. A shell command can still write a file, and a model can set `TEMPER_COMMIT`.
- The main conversation is a model, and no rule can force it.
- Each hook says nothing on an error (fail open), so that a fault of Temper never blocks the work of the person.
- `events.command`, `check.commands` and the packs run or load what the person configured, with the permissions of
  the person.

`plugin/README.md` lists each part, what it reads and what it does.
