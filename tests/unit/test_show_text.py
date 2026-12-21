"""The hook that shows the show text of the CLI in place of the line [temper show]."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HOOK = os.path.join(ROOT, "plugin", "scripts", "show_text.py")
BOX = "━━ Temper · Build · G1 · done ━━\n Stage 3 of 6\n━━━━━━"


class ShowText(unittest.TestCase):
    def setUp(self):
        self.path = os.path.realpath(tempfile.mkdtemp(prefix="temper-show-"))
        os.makedirs(os.path.join(self.path, ".git"))
        os.makedirs(os.path.join(self.path, ".temper"))
        self.sub = os.path.join(self.path, "src")
        os.makedirs(self.sub)

    def tearDown(self):
        shutil.rmtree(self.path, ignore_errors=True)

    def keep(self, text):
        with open(os.path.join(self.path, ".temper", "show.txt"), "w", encoding="utf-8") as f:
            f.write(text)

    def run_hook(self, delta, cwd=None, raw=None):
        data = raw if raw is not None else json.dumps({"hook_event_name": "MessageDisplay", "cwd": cwd or self.sub,
                                                       "index": 0, "final": False, "delta": delta})
        out = subprocess.run([sys.executable, "-I", HOOK], input=data, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)["hookSpecificOutput"]["displayContent"] if out.stdout.strip() else None

    def test_the_marker_shows_the_text(self):
        self.keep(BOX)
        got = self.run_hook("Before.\n[temper show]\nAfter.\n")
        self.assertEqual(got, "Before.\n```text\n" + BOX + "\n```\nAfter.\n")

    def test_the_marker_with_spaces_or_backticks(self):
        self.keep(BOX)
        self.assertEqual(self.run_hook("  `[temper show]`  \n"), "```text\n" + BOX + "\n```\n")

    def test_no_marker_says_nothing(self):
        self.keep(BOX)
        self.assertIsNone(self.run_hook("The build agent runs in the background.\n"))

    def test_fails_open(self):
        self.assertIsNone(self.run_hook("[temper show]\n"))  # no show.txt
        self.keep(BOX)
        self.assertIsNone(self.run_hook("[temper show]\n", cwd=tempfile.gettempdir() + "/no-such-folder"))
        self.assertIsNone(self.run_hook(None, raw="not json"))
        os.remove(os.path.join(self.path, ".temper", "show.txt"))
        os.rmdir(os.path.join(self.path, ".temper"))
        os.symlink(tempfile.gettempdir(), os.path.join(self.path, ".temper"))
        self.assertIsNone(self.run_hook("[temper show]\n"))

    def start_run(self):
        with open(os.path.join(self.path, ".temper", "lock"), "w", encoding="utf-8") as f:
            f.write("1\n")

    def test_other_text_in_a_run_shows_with_the_prefix_claude(self):
        self.keep(BOX)
        self.start_run()
        got = self.run_hook("The intent agent runs in the background. I wait for it to finish.\n")
        self.assertEqual(got, "_Claude: The intent agent runs in the background. I wait for it to finish._\n")
        got = self.run_hook("[temper show]\n`show` is empty, so I write no line.\nI ask the question now.\n")
        self.assertEqual(got, "```text\n" + BOX + "\n```\n" +
                         "_Claude: `show` is empty, so I write no line._\n_I ask the question now._\n")

    def test_the_text_of_temper_has_no_mark(self):
        self.keep(BOX)
        self.start_run()
        self.assertEqual(self.run_hook("[temper show]\n"), "```text\n" + BOX + "\n```\n")
        self.assertIsNone(self.run_hook("Temper: the answer to findings is recorded.\n\n"))
        with open(os.path.join(self.path, ".temper", "ask.json"), "w", encoding="utf-8") as f:
            json.dump({"id": "findings", "header": "Temper", "free_text": True,
                       "question": "Why do you accept #1? Type the reason.\n  #1 [high]  a.py:3   the claim"}, f)
        self.assertIsNone(self.run_hook("Why do you accept #1? Type the reason.\n\n    #1 [high]  a.py:3   the claim\n"))
        self.assertEqual(self.run_hook("Temper runs the next step.\n"), "_Claude: Temper runs the next step._\n")
        self.assertEqual(self.run_hook("Why do you accept #1? Please type it.\n"),
                         "_Claude: Why do you accept #1? Please type it._\n")

    def test_no_run_no_mark(self):
        self.keep(BOX)
        self.assertIsNone(self.run_hook("The run is done.\n"))
        self.assertEqual(self.run_hook("[temper show]\nDone.\n"), "```text\n" + BOX + "\n```\nDone.\n")


if __name__ == "__main__":
    unittest.main()
