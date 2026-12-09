---
stages: [build, review, fix]
---

# Pack: tdd

## Rules that block
- Each new function or method has a test.
- Write the test first. Run it and see it fail (red). Then write the code that makes it pass (green).
- A test that passes before the code exists is a broken test. Find out why. Do not go on.
- The name of a test says the case that it proves.
- Never delete an existing test or remove a case of it, unless the plan names the file in `Removes:`.
- A test double replaces only what is outside the project (the network, the clock, a database). A fake of a
  class of the project in a shared test base hides the behavior under test.
- An assertion on each item of a list first checks its size, or that it is not empty: an empty list passes
  such an assertion, so the test proves nothing.

## Rules that warn
- One test proves one behavior.
- A test has the form given, when, then.
- A test does not share state with a different test.
- A unit test is fast (below 100 ms).
- Replace a dependency that is outside the code (a network service, a database, the clock) with a fake.
  Do not replace the part that the test must prove.

## Red, green, refactor
- **Red.** Write the test of the task. Cover the normal case and at least one error case. The CLI records
  the red run: `temper task red <id>`.
- **Green.** Write the smallest code that passes, in the form that the code near it uses. Do not add a helper
  or an abstraction that the task did not ask for. The CLI records the green run: `temper task green <id>`.
- **Refactor.** Only on green, only when the gain is clear and is part of the task. Then run the tests again.

## Where the tests go

| Stack | Folder | Name |
|---|---|---|
| Java (Maven, Gradle) | `src/test/java/<package>/` | `<Class>Test.java` |
| Kotlin | `src/test/kotlin/<package>/` | `<Class>Test.kt` |
| TypeScript, JavaScript | the same folder, or `__tests__/` | `<module>.test.ts` |
| Python | the `tests` folder | `test_<module>.py` |
| Go | the same package | `<file>_test.go` |

Use the folder and the names that the project uses already, when they are different from this table.

## For each stage
- **Review:** a break of a rule that blocks is a finding at the level `high`. A break of a rule that warns is a
  finding at the level `low`.
