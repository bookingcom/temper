"""C1 of 0.1.2: the section Time of report.md, from a fixed state.json and ledger."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import sys
import time
import unittest

from clihelp import ROOT

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import words  # noqa: E402

T0 = 1_800_000_000  # a fixed epoch


def at(offset):
    """The form of the at field of the ledger (local time), for T0 + offset seconds."""
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(T0 + offset)) + "+0000"


def ev(event, offset, ident=None):
    return dict({"event": event, "epoch": T0 + offset, "at": "-"}, **({"id": ident} if ident else {}))


STATE = {"slug": "s", "times": [
    ev("start", 0), ev("intent-start", 0), ev("intent-done", 600),
    ev("asked", 600, "approval-1"), ev("answer", 900, "approval-1"),        # 5 min of wait, after Intent
    ev("plan-start", 900), ev("plan-done", 1500),
    ev("asked", 1500, "approval-2"), ev("answer", 1560, "approval-2"),
    ev("build-start", 1560), ev("G1-start", 1560), ev("G1-done", 3360), ev("build-done", 3360),
    ev("review-start", 3360), ev("review-done", 3660),
    ev("check-start", 3660), ev("check-done", 3840)]}

LEDGER = [
    {"run": "s", "kind": "baseline", "at": at(120), "seconds": 120},        # while the intent agent works
    {"run": "s", "kind": "task-green", "at": at(2000), "seconds": 300},     # Build
    {"run": "s", "kind": "group-end", "at": at(3300), "seconds": 600},      # Build
    {"run": "s", "kind": "check-run", "at": at(3840), "seconds": 150},      # Check
    {"run": "other", "kind": "task-green", "at": at(2000), "seconds": 999},  # another run: not counted
]


class TimeTable(unittest.TestCase):
    def test_the_rows(self):
        rows = words.time_rows(STATE, LEDGER, end=T0 + 3840)
        self.assertEqual(rows, [("baseline", 0, 120, 0), ("intent", 600, 0, 300), ("plan", 600, 0, 60),
                                ("build", 900, 900, 0), ("review", 300, 0, 0), ("check", 30, 150, 0)])

    def test_the_table(self):
        self.assertEqual(words.time_table(STATE, LEDGER, end=T0 + 3840), [
            "| Stage | Agents | Commands | Wait for you |", "|---|---|---|---|",
            "| Baseline (while Intent runs) | 0 min | 2 min | 0 min |",
            "| Intent | 10 min | 0 min | 5 min |",
            "| Plan | 10 min | 0 min | 1 min |",
            "| Build | 15 min | 15 min | 0 min |",
            "| Review | 5 min | 0 min | 0 min |",
            "| Check | 30 s | 2 min | 0 min |",
            "| Total | 40 min | 20 min | 6 min |"])

    def test_no_stage_gives_no_table(self):
        self.assertEqual(words.time_table({"slug": "s", "times": [ev("start", 0)]}, [], end=T0), [])


if __name__ == "__main__":
    unittest.main()
