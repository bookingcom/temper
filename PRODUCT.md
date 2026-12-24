# The principles of Temper

Each contributor and each session that changes Temper obeys these principles. A change that breaks one of them
needs the decision of the owner first. The threat model is in [SECURITY.md](SECURITY.md).

## The product

Temper makes AI-written code earn its merge: an approved intent, an approved plan, tests that fail first, an
independent review, and checks that a script judges from recorded evidence.

Out of the product: parallel runs, sessions over several repositories, a standalone application, a daemon, a
server, a scheduler, an approval inbox, cross-agent execution, and an autonomous merge.

## The design rules

1. **Simple to operate and to maintain.** No daemon, background service, database or new user interface.
2. **The script judges.** An agent claim never proves a test, a check, a repair or a ready state. The CLI judges
   from git, from the reports of the test tools and from closed fields.
3. **No free string search.** The CLI reads tags, structured files, reports and git. It never reads a meaning from
   prose.
4. **Human approval is the product.** People approve the intent, the plan and the result. Temper never merges.
5. **Bounded repair.** Each automatic repair loop has a fixed limit of attempts, and stops with its evidence.
6. **No silent substitution.** Temper never changes the model, the scope, the checks or an approval rule without
   telling the person.
7. **No dead end.** Each question of Temper has an option that goes forward. Try again and Stop alone are a fault.
8. **A question says what to do.** Each question advises the next step; it does not only list the options.
9. **The project instruction wins.** A rule of `AGENTS.md`, `CLAUDE.md` or `CONTRIBUTING.md` of the project wins
   over `.claude/temper.config.yaml`, and Temper names the source line of each rule that it uses.
10. **Local by default.** The CLI makes no network call, except the push, `gh` or `glab` after the approval of the
    person, and `events.command` when the person sets it.
11. **Measurement before policy.** The events and the section `Time` of `report.md` are the measurement. A policy
    that removes a human gate ships only after the measurement shows the need.
12. **Backward compatibility.** The extension points stay stable within the versioning rule
    (`docs/extension-points.md`). New config keys and event fields are additive.
13. **One platform for each run, and one new platform for each release.** Model names are never translated
    between platforms.
14. **Real-session validation.** A release is not complete before a real session used it.
15. **Fewer behaviors.** A release removes more behaviors from `tests/BEHAVIORS.md` than it adds, unless the owner
    records an exception.

## How a change of Temper is made

- Write the test first, then the code (`CONTRIBUTING.md`).
- Each behavior has a row in `tests/BEHAVIORS.md` with its test.
- A change of the workflow updates, in the same pull request, the READMEs, `docs/flow.md`, the pages, the
  diagrams and the videos.
- The text of Temper uses Simplified Technical English: short sentences, one word for one meaning.
