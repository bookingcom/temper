# Contributing

Only people of Booking.com contribute code to this repository. Other people can open an issue.

- Write the test first. Then write the code.
- `python3 tests/run.py` must pass before each commit. `python3 tests/run.py --quick` leaves out the end-to-end
  tests of the Maven and Gradle samples: a pull request runs it, and the full suite runs each week.
- The CLI uses the Python standard library only, and runs on Python 3.9 or later.
- A pull request that is not a release adds one line under "Unreleased" in `CHANGELOG.md`.
