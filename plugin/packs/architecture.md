---
stages: [intent, plan, build, review, fix, picture]
---

# Pack: architecture

## Rules that block
- The change obeys each decision record of the project: the folders `docs/decisions/`, `docs/adr/`,
  `doc/adr/`, `adr/`, `docs/architecture/decisions/` and `architecture/decisions/`. A change that must break one
  says so in the intent, with the reason, and adds a new record. Name a record by its file, not by its number.
- A new source of data or a new outside service is a new decision: it gets a new record.
- No change deletes or weakens a test that keeps a decision of a record.
- A module does not reach into the inside of a different module. It uses the interface of that module.

## Rules that warn
- A module is deep: a small interface, with much behavior behind it. An interface that is nearly as large as
  its code is shallow.
- Put code that changes together in one module. A fix of one fault touches few files.
- A call to an outside part (a database, an HTTP service, the files, a library) goes through one part of the
  project (an adapter), when the project has that pattern.
- The deletion test: when a module can go and its callers do not get more complex, the module only passes
  calls through. Do not add such a module.
- Use the words of the domain of the project (a glossary, the names in the code) for a new module.

## For each stage
- **Intent:** name each record that touches the change in the section Decision records.
- **Plan:** name each module that the change adds, and say why it is not a part of a module that exists. In
  the section Design, say which interface each group adds or changes.
- **Review:** a break of a rule that blocks is a finding at the level `high`. A break of a rule that warns is a
  finding at the level `low`.
