"""Each stamp of state.json is an event of the events command, or a note of NOT_EVENTS: no stamp is lost in silence."""
import glob
import os
import re
import sys
import unittest

from clihelp import ROOT

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import events, failure, store  # noqa: E402

LIB = os.path.join(ROOT, "plugin", "scripts", "temper_lib")
SAMPLES = {'"%s-start" % t["id"]': "T1-start", '"%s-done" % t["id"]': "T1-done", '"%s-start" % g["id"]': "G1-start",
           '"%s-done" % g["id"]': "G1-done", '"%s-done" % stage': "intent-done", '"%s-start" % stage': "intent-start"}


def stamps():
    found = set()
    for path in glob.glob(os.path.join(LIB, "*.py")):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        for m in re.finditer(r'store\.stamp\(state, ([^,)]+(?: % [^,)]+)?)', text):
            arg = m.group(1).strip()
            if arg.startswith('"stopped" if'):
                found.update(("stopped", "answer"))
            elif arg.startswith('"acceptance-start" if'):
                found.update(("acceptance-start", "build-start"))
            elif re.fullmatch(r'"[^"]*"', arg):
                found.add(arg[1:-1])
            else:
                found.add(SAMPLES[arg])  # a new form of a stamp: add a sample here and an event in of_time
    return found


class Cover(unittest.TestCase):
    def test_each_stamp_of_the_code_is_an_event_or_a_note(self):
        lost = [n for n in sorted(stamps()) if n not in events.NOT_EVENTS
                and events.of_time({"stage": "build"}, {"event": n, "stage": "build"}) is None]
        self.assertEqual(lost, [])

    def test_units_give_unit_events(self):
        for name, unit in (("T3-start", "T3"), ("G2-done", "G2"), ("acceptance-start", "acceptance"),
                           ("request-done", "request")):
            event, stage, extra = events.of_time({}, {"event": name, "stage": "build"})
            self.assertEqual((event, stage, extra), ("unit_start" if name.endswith("start") else "unit_end", "build",
                                                     {"unit": unit}))

    def test_a_repair_has_its_fields_and_the_plain_stage(self):
        state = {"stage": "build", "failure": {"repairs": 0, "reason": "a test failed", "unit": "T2"}, "show_next": []}
        failure.repair(state, "by rule", "Build · G1", "G1")
        t = state["times"][-1]
        self.assertEqual(events.of_time(state, t), ("repair", "build", {"why": "by rule", "unit": "T2", "group": "G1"}))

    def test_the_pipeline_is_a_stage(self):
        self.assertIn("pipeline", events.STAGES)
        self.assertEqual(events.of_time({}, {"event": "pipeline-start"})[:2], ("stage_start", "pipeline"))

    def test_a_line_with_no_run_has_run_null(self):
        import json
        self.assertIsNone(json.loads(events.line({"run_id": None}, "stage_start", "pipeline", "t"))["run"])


if __name__ == "__main__":
    unittest.main()
