"""The guard of the tests of the project: no test file deleted (git), and no test of the baseline that did not run
or is skipped in the last run of the test command (the names in the test reports). Temper reads no text of a test
file: a weaker assertion is for Review, and with no report names the tests are not compared.

A test of the project can pin a decision (a decision record, a bug that came back). A run that deletes it hides the
decision. A deletion is allowed only when a task of the plan names the file in its line `- Removes:`.
"""
import os
import re

from temper_lib import repo

NAME = re.compile(r"(^|/)(tests?|spec|__tests__|it|integrationTest)/|(^|/)test_[^/]*\.py$|_test\.(py|go)$|"
                  r"(Test|Tests|IT|Spec)\.(java|kt|scala|groovy)$|\.(test|spec)\.[jt]sx?$")
def is_test(path):
    return bool(NAME.search(path.replace(os.sep, "/")))


def _removed_by_plan(name, removes):
    """A test of a file that the plan removes: a part of its dotted name is the name of that file."""
    stems = set(os.path.splitext(os.path.basename(p))[0] for p in removes)
    return bool(stems & set(name.replace("/", ".").split(".")))


def _replaced(name, replaced):
    """A test that the plan replaces on purpose: its report name is the declared <Class>.<method>, or ends with it."""
    return any(name == r or name.endswith("." + r) for r in replaced)


def lost(root, base, head, removes=(), before=None, after=None, replaced=()):
    """(problems, measured): each test file that the commits base..head deleted (git), and each test that ran in
    the baseline (before: its report names) and did not run or was skipped in the last run of the test command
    (after). A test or a file that the plan removes (its lines `- Removes:`) is allowed. With no report names before
    or after, the tests are not compared (measured is False): Temper does not guess from the text of a test file.
    replaced: the names of the lines `- Replaces:` of the plan, allowed as they are."""
    out = repo.git(root, "diff", "--name-status", "--find-renames", base, head)
    allowed, found = set(removes), []
    for line in out.stdout.splitlines() if out.returncode == 0 else []:
        parts = line.split("\t")
        status, path = parts[0], parts[1] if len(parts) > 1 else ""
        if path and is_test(path) and path not in allowed and status.startswith("D"):
            found.append("%s: the run deleted this test file, and no task of the plan removes it" % path)
    ran = set((before or {}).get("ran") or [])
    if not ran or not after or "ran" not in after or not after.get("tests"):  # a run that wrote no new report (a
        return found, False  # Gradle task that is up to date) names no test: Temper does not compare
    gone = sorted(n for n in ran - set(after["ran"]) - set(after.get("skipped") or [])
                  if not _removed_by_plan(n, removes) and not _replaced(n, replaced))
    skipped = sorted(n for n in ran & set(after.get("skipped") or [])
                     if not _removed_by_plan(n, removes) and not _replaced(n, replaced))
    for names, words in ((gone, "ran before the run and did not run in the last test run"),
                         (skipped, "ran before the run and is skipped now")):
        if names:
            found.append("%d test(s) %s: %s%s" % (len(names), words, ", ".join(names[:5]),
                                                   " and %d more" % (len(names) - 5) if len(names) > 5 else ""))
    return found, True
