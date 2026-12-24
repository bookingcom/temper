# Contributing

Only people of Booking.com contribute code to this repository. Other people can open an issue.

- Obey the principles of Temper in `PRODUCT.md`, and its threat model in `SECURITY.md`.
- Write the test first. Then write the code.
- `python3 tests/run.py` must pass before each commit. It runs the Maven, Gradle and TypeScript copies of the
  end-to-end tests only where the build tool matters (`JAVA_TESTS` in `tests/run.py`). `--quick` leaves out each
  copy: a pull request runs it. `--all` runs every copy: a release runs it. `--only python|maven|gradle|typescript`
  keeps the tests of one build tool; the four sets are the set of the mode. The TypeScript sample needs Node 22.18
  or later: Node runs its `.ts` files with no build step. The default suite runs on main
  after each merge of a pull request, and by hand on three systems (Actions > quality > Run workflow).
- `tests/run.py` sets `TEMPER_USER_FILE` to a path with no file, so your `~/.config/temper/config.yaml` changes
  no test. A test of the user file removes the variable and sets `HOME` to a temporary folder.
- The CLI uses the Python standard library only, and runs on Python 3.9 or later.
- A pull request that is not a release adds one line under "Unreleased" in `CHANGELOG.md`.

## Release

1. Actions > release-bump > Run workflow, with the new version (`0.y.z`). It sets the version in
   `plugin/.claude-plugin/plugin.json`, turns the lines under "Unreleased" in `CHANGELOG.md` into the section of
   the version, and pushes the branch `release/<version>`.
2. Open a pull request from `release/<version>`, and merge it when each check of `quality` passes.
3. Make the tag `v<version>` on the merged `main`, in one of two ways:
   - With git: `git checkout main && git pull`, then `git tag v<version> && git push origin v<version>`.
   - In the page of the repository: Releases > Draft a new release, a new tag `v<version>` on `main`, then
     Publish.
4. The tag starts the workflow `release`. Five jobs run at the same time: `check-tag` (the tag is the version of
   `plugin.json`, and `CHANGELOG.md` has its section), and `tests-python`, `tests-maven`, `tests-gradle`,
   `tests-typescript` (the full suite, `--all --only <tool>`). A failed job cancels the others. After the five pass, the job `release` makes the release "Temper <version>" with the section of `CHANGELOG.md` as its notes.
   When the release exists already (made in the page), the job gives it that title and those notes.

The tag has a `v`; the version in `plugin.json` and in `CHANGELOG.md` has none. A tag with no `v` starts no job.
