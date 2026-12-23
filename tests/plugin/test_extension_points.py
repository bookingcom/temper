"""The extension points of docs/extension-points.md (B4 of 0.1.2): one test for each point. A break of a point
is a release with a new y and a line in CHANGELOG.md: when a test here fails, change the page, the SPEC and the
CHANGELOG with the code."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from helpers import ROOT, read

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))
from temper_lib import config, events, packs, repo, store  # noqa: E402

PAGE = "docs/extension-points.md"


def section(name):
    text = read(PAGE)
    start = text.index("## %s." % name)
    end = text.find("\n## ", start + 1)
    return text[start:end if end > 0 else None]


def ticks(text):
    return re.findall(r"`([^`]+)`", text)


class Folder(object):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="temper-ep-"))
        self.home = os.path.realpath(tempfile.mkdtemp(prefix="temper-home-"))
        self.env = mock.patch.dict(os.environ, {"HOME": self.home})
        self.env.start()
        os.environ.pop("TEMPER_USER_FILE", None)  # the test runner points it to no file

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.root, ignore_errors=True)
        shutil.rmtree(self.home, ignore_errors=True)

    def write(self, rel, text, base=None):
        path = os.path.join(base or self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path


class ExtensionPoints(Folder, unittest.TestCase):
    def test_the_page_lists_seven_points_and_the_readme_names_each(self):
        heads = re.findall(r"^## (EP\d)\. (.+)$", read(PAGE), re.M)
        self.assertEqual([h[0] for h in heads], ["EP%d" % n for n in range(1, 8)])
        readme = read("plugin/README.md")
        for _, title in heads:
            self.assertIn(title.lower(), readme.lower(), title)

    def test_ep1_the_config_keys(self):
        named = [k for k in ticks(section("EP1").split("A key that")[0]) if k != ".claude/temper.config.yaml"]
        self.assertEqual(sorted(named), sorted(config.defaults()))
        self.assertIn("thirteen keys", section("EP1"))
        self.assertEqual(len(config.defaults()), 13)
        with self.assertRaises(store.Stop):
            config.parse("no.such.key: 1\n")

    def test_ep2_the_user_file(self):
        self.assertEqual(config.user_path(), os.path.join(self.home, ".config", "temper", "config.yaml"))
        self.assertEqual(config.USER_KEYS, ("events.command", "guard.skills", "packs", "pipeline.quality-gate"))
        for key in config.USER_KEYS:
            self.assertIn("`%s`" % key, section("EP2"))
        self.write(".config/temper/config.yaml", "guard.skills: [a]\nevents.command: user\npacks: [~/p.md]\n",
                   self.home)
        self.write(".claude/temper.config.yaml", "guard.skills: [b]\nevents.command: repo\n")
        got = config.load(self.root)
        self.assertEqual((got["guard.skills"], got["events.command"]), (["b", "a"], "repo"))
        self.assertEqual(got["packs"][-1], "~/p.md")
        self.write(".config/temper/config.yaml", "plan.review: never\n", self.home)
        with self.assertRaises(store.Stop):
            config.load(self.root)

    def test_ep3_the_packs(self):
        names = [n for n in ticks(section("EP3").split("A pack names")[0]) if re.match(r"^[a-z-]+$", n) and n != "packs"]
        self.assertEqual(names, list(config.PACKS))
        stages = ticks(re.search(r"The\s+stages\s+are(.*?)\.", section("EP3"), re.S).group(1))
        self.assertEqual(sorted(stages), sorted(set(sum((packs.stages(n) for n in config.PACKS), [])) | {"finish", "pipeline"}))
        for name in config.PACKS:
            self.assertTrue(set(packs.stages(name)) <= set(stages), name)
        with_line = self.write("rules/a.md", "---\nstages: [build, review]\n---\n# A\n")
        no_line = self.write("rules/b.md", "# B\n")
        self.assertEqual(packs.for_stage("review", [], [with_line, no_line]), [with_line, no_line])
        self.assertEqual(packs.for_stage("intent", [], [with_line, no_line]), [no_line])
        pipe = self.write("rules/p.md", "---\nstages: [pipeline]\n---\n# P\n")
        self.assertEqual(packs.for_stage("pipeline", [], [with_line, pipe]), [pipe])
        from temper_lib import pipeline
        with mock.patch.object(config, "load", return_value={"packs": [], "packs.files": []}), \
                mock.patch.object(config, "pack_files", return_value=[pipe]):
            agent = pipeline.with_packs(self.root, {"name": "fix", "prompt": "Your repair: P1."})
        self.assertIn(pipe, agent["prompt"])
        self.assertTrue(config.is_pack_path("./team.md") and config.is_pack_path("rules/x"))
        self.assertFalse(config.is_pack_path("tdd"))

    def test_ep4_the_rule_files(self):
        for name in repo.INSTRUCTIONS:
            self.assertIn("`%s`" % name, section("EP4"))
            self.write(name, "# Rules\n")
        self.write(".claude/rules/a.md", "# A\n")
        self.assertEqual(repo.instruction_files(self.root), list(repo.INSTRUCTIONS) + [".claude/rules/a.md"])
        self.assertIn("the project rules (AGENTS.md, CLAUDE.md, .claude/rules/) win over a pack file", packs.ORDER)

    def test_ep5_the_event_line(self):
        table = section("EP5")
        names = ticks(re.search(r"\| `event` \| (.+) \|", table).group(1))
        self.assertEqual(tuple(names), events.NAMES)
        stages = ticks(re.search(r"\| `stage` \| (.+) \|", table).group(1))
        self.assertEqual(tuple(stages), events.STAGES)
        self.assertEqual(events.FORMAT, 1)
        self.assertEqual(events.LIMIT, 5)
        state = {"run_id": "t-0a1b2c3d", "key": "ABC-1"}
        line = json.loads(events.line(state, "answer", "plan", events.utc(0), {"question": "approval-2",
                                                                               "option": "1"}))
        fields = re.findall(r"^\| `(\w+)` \|", table, re.M)
        self.assertTrue(set(line) <= set(fields), set(line) - set(fields))
        self.assertEqual(line["time"], "1970-01-01T00:00:00Z")
        self.assertRegex(store.new_run_id(), r"^t-[0-9a-f]{8}$")

    def test_ep6_the_run_files(self):
        table = section("EP6")
        state = store.begin_run(self.git_root(), "ABC-1 limit the cart", "abc-1-limit", {"branch": "main"})
        for field in ticks(re.search(r"\| `\.temper/state\.json` \| (.+) \|", table).group(1)):
            self.assertIn(field, state, field)
        ledger_fields = ticks(re.search(r"\| `\.temper/ledger\.jsonl` \| (.+) \|", table).group(1))
        from temper_lib import ledger
        ledger.run(self.root, "test", "T1", "true")
        record = ledger.records(self.root)[-1]
        self.assertEqual(sorted(f for f in ledger_fields if f in record), sorted(ledger_fields))
        store.record_end(self.root, state)
        runs = json.loads(open(os.path.join(self.root, ".temper", "runs.jsonl")).read().splitlines()[-1])
        for field in ticks(re.search(r"\| `\.temper/runs\.jsonl` \| (.+) \|", table).group(1)):
            self.assertIn(field, runs, field)
        source = read("plugin/scripts/temper_lib/repo.py")
        self.assertIn('Made-with: Temper %s\\nTemper-Run: %s', source)
        self.assertIn("`Made-with: Temper <version>`", table)
        self.assertIn("`Temper-Run: <run id>`", table)

    def git_root(self):
        subprocess.run(["git", "init", "-q", self.root], check=True)
        return self.root

    def test_ep7_the_hooks(self):
        hooks = json.loads(read("plugin/hooks/hooks.json"))["hooks"]["PreToolUse"]
        skill = [h for h in hooks if h["matcher"] == "Skill"]
        self.assertEqual([x["command"] for x in skill[0]["hooks"]],
                         ['python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/guard_skill.py"'])
        self.assertIn("`temper:*` always pass", section("EP7"))
        self.assertEqual(config.defaults()["guard.skills"], [])


if __name__ == "__main__":
    unittest.main()
