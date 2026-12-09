"""The guard of the tests of the project: no test file deleted, and no test file with fewer tests, more skipped
tests or fewer assertions. git and a count decide it, with no model. A weaker assertion that keeps its count
(an exact value that becomes "not null") is for Review: no count can see it.

A test of the project can pin a decision (a decision record, a bug that came back). A run that deletes it hides the
decision. A deletion is allowed only when a task of the plan names the file in its line `- Removes:`.
"""
import os
import re

from temper_lib import repo

NAME = re.compile(r"(^|/)(tests?|spec|__tests__|it|integrationTest)/|(^|/)test_[^/]*\.py$|_test\.(py|go)$|"
                  r"(Test|Tests|IT|Spec)\.(java|kt|scala|groovy)$|\.(test|spec)\.[jt]sx?$")
CASE = re.compile(r"@(Test|ParameterizedTest|RepeatedTest|TestFactory|TestTemplate)\b|^\s*(async\s+)?def\s+test\w*\s*\(|"
                  r"^\s*func\s+Test\w*\s*\(|^\s*(it|test)(\.each\([^)]*\))?\s*\(\s*['\"`]", re.M)


SKIP = re.compile(r"@(Disabled|Ignore)\b|@pytest\.mark\.(skip|xfail)\b|@unittest\.skip|\b(it|describe|test)\.skip\(|"
                  r"\bx(it|describe)\(|\bt\.Skip\w*\(|\bpytest\.skip\(|\bself\.skipTest\(")
ASSERT = re.compile(r"\bassert\w*\s*[(\s]|\bexpect\s*\(|\bverify\s*\(|\bt\.(Error|Fatal|Fail)\w*\(|"
                    r"\b(assertThat|assertEquals|assertTrue|assertFalse|assertThrows)\b")


def is_test(path):
    return bool(NAME.search(path.replace(os.sep, "/")))


def count(text):
    """The number of test cases in the text of a test file."""
    return len(CASE.findall(text or ""))


def skips(text):
    return len(SKIP.findall(text or ""))


def asserts(text):
    return len(ASSERT.findall(text or ""))


def _show(root, commit, path):
    out = repo.git(root, "show", "%s:%s" % (commit, path))
    return out.stdout if out.returncode == 0 else ""


def lost(root, base, head, removes=()):
    """Each test file that the commits base..head deleted, or that has fewer test cases now, with the reason. A
    file in removes (the lines `- Removes:` of the plan) is allowed."""
    out = repo.git(root, "diff", "--name-status", "--find-renames", base, head)
    if out.returncode != 0:
        return []
    allowed, found = set(removes), []
    for line in out.stdout.splitlines():
        parts = line.split("\t")
        status, path = parts[0], parts[1] if len(parts) > 1 else ""
        if not path or not is_test(path) or path in allowed:
            continue
        if status.startswith("D"):
            found.append("%s: the run deleted this test file (%d tests), and no task of the plan removes it"
                         % (path, count(_show(root, base, path))))
        elif status.startswith(("M", "R")):
            new = parts[2] if status.startswith("R") and len(parts) > 2 else path
            old_text, new_text = _show(root, base, path), _show(root, head, new)
            before, after = count(old_text), count(new_text)
            if after < before:
                found.append("%s: it had %d tests before the run and has %d now" % (new, before, after))
            if skips(new_text) > skips(old_text):
                found.append("%s: the run made %d more of its tests skip" % (new, skips(new_text) - skips(old_text)))
            if asserts(new_text) < asserts(old_text):
                found.append("%s: it had %d assertions before the run and has %d now" % (
                    new, asserts(old_text), asserts(new_text)))
    return found
