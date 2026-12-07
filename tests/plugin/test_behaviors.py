"""tests/BEHAVIORS.md: one line for each behavior; a built line needs a test that exists (SPEC section 15)."""
import ast
import os
import re
import unittest

from helpers import ROOT, read

ROW = re.compile(r"^\| (B\d{3}) \| (.+?) \| (.+?) \| (\S+?::\w+\.\w+) \| (planned|built) \|$")
SOURCES = (re.compile(r"\bS\d+"), re.compile(r"\bGH:"), re.compile(r"\bGL:P\d\d"), re.compile(r"\bC16\.\d"))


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
        """PLAN step 11, and SPEC 15: at the release each line is built."""
        self.assertEqual([r[0] for r in rows() if r[-1] != "built"], [])

    def test_each_built_line_has_a_test(self):
        for ident, _, _, test, status in rows():
            if status != "built":
                continue
            rel, name = test.split("::")
            cls, method = name.split(".")
            path = os.path.join(ROOT, "tests", rel)
            self.assertTrue(os.path.exists(path), "%s: no file %s" % (ident, rel))
            self.assertIn(method, test_methods(rel).get(cls, set()), "%s: no test %s" % (ident, test))

    def test_each_of_the_four_sources_is_there(self):
        sources = " ".join(r[2] for r in rows())
        for pattern in SOURCES:
            self.assertRegex(sources, pattern)

    def test_the_four_cases_of_section_16(self):
        sources = " ".join(r[2] for r in rows())
        for case in ("C16.1", "C16.2", "C16.3", "C16.4"):
            self.assertIn(case, sources)


if __name__ == "__main__":
    unittest.main()
