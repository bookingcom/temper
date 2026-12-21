"""The installer of the commit gate: init and init --remove."""
import isolate  # noqa: F401  (first: no test reads the user file)
import json
import os
import stat
import subprocess
import sys
import unittest

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import config  # noqa: E402


def git(path, *args):
    return subprocess.run(["git", "-C", path] + list(args), capture_output=True, text=True)


def hooks_path(path):
    return git(path, "config", "--get", "core.hooksPath").stdout.strip()


def word(p, text):
    result = p.run("start", "--stdin", stdin=text)
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout)


class Install(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.folder = os.path.join(self.p.path, ".git", "temper-hooks")

    def tearDown(self):
        self.p.remove()

    def test_a_repository_with_only_sample_hooks(self):
        got = word(self.p, "init")
        self.assertEqual(got["action"], "done")
        self.assertEqual(hooks_path(self.p.path), self.folder)
        hook = os.path.join(self.folder, "pre-commit")
        self.assertTrue(os.stat(hook).st_mode & stat.S_IXUSR)
        self.assertIn("The commit gate is installed", got["show"])
        self.assertFalse(os.path.exists(self.p.file(".temper/state.json")))

    def test_existing_hook(self):
        own = self.p.file(".git/hooks/pre-commit")
        self.p.write(".git/hooks/pre-commit", "#!/bin/sh\necho mine\n")
        got = word(self.p, "init")
        self.assertEqual(hooks_path(self.p.path), "")
        with open(own, encoding="utf-8") as f:
            self.assertEqual(f.read(), "#!/bin/sh\necho mine\n")
        self.assertIn('"%s/pre-commit" || exit 1' % self.folder, got["show"])
        self.assertIn("Temper changed nothing", got["show"])

    def test_a_hooks_path_of_the_person_is_not_changed(self):
        git(self.p.path, "config", "core.hooksPath", ".husky")
        got = word(self.p, "init")
        self.assertEqual(hooks_path(self.p.path), ".husky")
        self.assertIn("Temper changed nothing", got["show"])

    def test_init_two_times_changes_nothing_more(self):
        word(self.p, "init")
        got = word(self.p, "init")
        self.assertEqual(hooks_path(self.p.path), self.folder)
        self.assertIn("The commit gate is installed", got["show"])

    def test_remove(self):
        word(self.p, "init")
        got = word(self.p, "init --remove")
        self.assertEqual(hooks_path(self.p.path), "")
        self.assertFalse(os.path.exists(self.folder))
        self.assertIn("The commit gate is removed", got["show"])

    def test_remove_keeps_a_hook_and_a_hooks_path_of_the_person(self):
        word(self.p, "init")
        git(self.p.path, "config", "core.hooksPath", ".husky")
        word(self.p, "init --remove")
        self.assertEqual(hooks_path(self.p.path), ".husky")
        self.p.write(".git/hooks/pre-commit", "#!/bin/sh\necho mine\n")
        word(self.p, "init --remove")
        self.assertTrue(os.path.exists(self.p.file(".git/hooks/pre-commit")))

    def test_remove_with_nothing_installed(self):
        got = word(self.p, "init --remove")
        self.assertIn("Temper had nothing installed", got["show"])

    def test_init_writes_the_config_template_once(self):
        word(self.p, "init")
        path = self.p.file(".claude/temper.config.yaml")
        with open(path, encoding="utf-8") as f:
            self.assertEqual(config.parse(f.read()), config.defaults())
        self.p.write(".claude/temper.config.yaml", "packs: [tdd]\n")
        word(self.p, "init")
        with open(path, encoding="utf-8") as f:
            self.assertEqual(f.read(), "packs: [tdd]\n")

    def test_other_text_after_init_is_a_request(self):
        got = word(self.p, "init the cache")
        self.assertEqual(got["action"], "agent")
        self.assertEqual(hooks_path(self.p.path), "")


if __name__ == "__main__":
    unittest.main()
