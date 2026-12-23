"""tests/BEHAVIORS.md: one line for each behavior; a built line needs a test that exists."""
import isolate  # noqa: F401  (first: no test reads the user file)
import ast
import os
import re
import unittest

from helpers import ROOT, read

ROW = re.compile(r"^\| (B\d{3}) \| (.+?) \| (\S+?::\w+\.\w+) \| (planned|built) \|$")


def rows():
    out = []
    for line in read("tests/BEHAVIORS.md").splitlines():
        if line.startswith("| B"):
            match = ROW.match(line)
            if not match:
                raise AssertionError("A line of BEHAVIORS.md is not in the form: %s" % line)
            out.append(match.groups())
    return out


def test_methods(rel):
    """{class name: set of methods}, with the methods of base classes in the same file."""
    tree = ast.parse(read(os.path.join("tests", rel)))
    classes = {c.name: c for c in tree.body if isinstance(c, ast.ClassDef)}
    found = {}
    for name, node in classes.items():
        methods = {m.name for m in node.body if isinstance(m, ast.FunctionDef)}
        for base in node.bases:
            if isinstance(base, ast.Name) and base.id in classes:
                methods |= {m.name for m in classes[base.id].body if isinstance(m, ast.FunctionDef)}
        found[name] = methods
    return found


class Behaviors(unittest.TestCase):
    def test_each_line_is_in_the_form_and_the_ids_are_unique(self):
        ids = [r[0] for r in rows()]
        self.assertGreater(len(ids), 0)
        self.assertEqual(len(ids), len(set(ids)))

    def test_each_line_is_built(self):
        """, and at the release each line is built."""
        self.assertEqual([r[0] for r in rows() if r[-1] != "built"], [])

    def test_each_built_line_has_a_test(self):
        for ident, _, test, status in rows():
            if status != "built":
                continue
            rel, name = test.split("::")
            cls, method = name.split(".")
            path = os.path.join(ROOT, "tests", rel)
            self.assertTrue(os.path.exists(path), "%s: no file %s" % (ident, rel))
            self.assertIn(method, test_methods(rel).get(cls, set()), "%s: no test %s" % (ident, test))


if __name__ == "__main__":
    unittest.main()
