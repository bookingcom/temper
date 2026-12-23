"""The file rule of Build: the work tree at the start of a task, what the task changed, how a file goes back,
and the group of each changed file."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import subprocess
import sys
import unittest

from clihelp import ROOT, Project

sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import filerule  # noqa: E402

FOUND = {"groups": [{"id": "G1", "files": ["a.txt", "b.txt"]}, {"id": "G2", "files": ["c.txt"]}]}


def git(path, *args):
    subprocess.run(["git", "-C", path] + list(args), check=True, capture_output=True)


class FileRule(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        for rel in ("a.txt", "b.txt", "c.txt", "person.txt"):
            self.p.write(rel, rel + "\n")
        self.p.write(".gitignore", "out/\n")
        git(self.p.path, "add", "-A")
        git(self.p.path, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "one")

    def tearDown(self):
        self.p.remove()

    def read(self, rel):
        with open(self.p.file(rel), encoding="utf-8") as f:
            return f.read()

    def test_a_change_of_the_person_before_the_task_is_not_a_change_of_the_task(self):
        self.p.write("person.txt", "the person\n")
        filerule.snapshot(self.p.path)
        self.assertEqual(filerule.changed(self.p.path), [])
        self.p.write("a.txt", "task\n")
        self.assertEqual(filerule.changed(self.p.path), ["a.txt"])

    def test_new_changed_deleted_and_undone_paths_are_changes(self):
        self.p.write("person.txt", "the person\n")
        filerule.snapshot(self.p.path)
        self.p.write("new/d.txt", "new\n")
        os.remove(self.p.file("b.txt"))
        git(self.p.path, "checkout", "--", "person.txt")
        self.assertEqual(filerule.changed(self.p.path), ["b.txt", "new/d.txt", "person.txt"])

    def test_a_path_that_git_ignores_is_never_a_change(self):
        filerule.snapshot(self.p.path)
        self.p.write("out/log.txt", "x\n")
        self.p.write(".temper/state.json", "{}\n")
        self.assertEqual(filerule.changed(self.p.path), [])

    def test_restore_puts_each_path_back_as_it_was_at_the_start(self):
        self.p.write("person.txt", "the person\n")
        self.p.write("mine.txt", "untracked at the start\n")
        filerule.snapshot(self.p.path)
        self.p.write("person.txt", "the task\n")
        self.p.write("mine.txt", "the task\n")
        self.p.write("a.txt", "the task\n")
        self.p.write("new.txt", "the task\n")
        os.remove(self.p.file("c.txt"))
        for rel in ("person.txt", "mine.txt", "a.txt", "new.txt", "c.txt"):
            filerule.restore(self.p.path, rel)
        self.assertEqual(self.read("person.txt"), "the person\n")
        self.assertEqual(self.read("mine.txt"), "untracked at the start\n")
        self.assertEqual(self.read("a.txt"), "a.txt\n")
        self.assertEqual(self.read("c.txt"), "c.txt\n")
        self.assertFalse(os.path.exists(self.p.file("new.txt")))
        self.assertEqual(filerule.changed(self.p.path), [])

    def test_sort_a_file_of_the_group_of_another_group_and_of_no_group(self):
        other, none = filerule.sort(FOUND, "G1", [], ["a.txt", "c.txt", "list.tsv"])
        self.assertEqual(other, [("c.txt", "G2")])
        self.assertEqual(none, ["list.tsv"])

    def test_an_allowed_file_is_a_file_of_its_group(self):
        allowed = [{"path": "c.txt", "group": "G1"}, {"path": "list.tsv", "group": "G2"}]
        other, none = filerule.sort(FOUND, "G1", allowed, ["c.txt", "list.tsv"])
        self.assertEqual(other, [("list.tsv", "G2")])
        self.assertEqual(none, [])


if __name__ == "__main__":
    unittest.main()
