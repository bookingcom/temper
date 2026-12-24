"""Rules of the CLI as a whole: no network call; git fetch and git push only after an approval."""
import isolate  # noqa: F401  (first: no test reads the user file)
import ast
import os
import unittest

from clihelp import ROOT

SCRIPTS = os.path.join(ROOT, "plugin", "scripts")
NETWORK = {"socket", "ssl", "urllib", "http", "ftplib", "smtplib", "telnetlib", "xmlrpc", "asyncio"}


def modules():
    for folder, _, files in os.walk(SCRIPTS):
        for name in sorted(files):
            if name.endswith(".py"):
                path = os.path.join(folder, name)
                with open(path, encoding="utf-8") as f:
                    yield os.path.relpath(path, SCRIPTS), ast.parse(f.read())


def functions_with(tree, word):
    """The names of the functions that call git (repo.git or git, or a list ["git", word, ...]) with word."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            for call in ast.walk(node):
                if not isinstance(call, ast.Call):
                    continue
                name = getattr(call.func, "id", None) or getattr(call.func, "attr", None)
                if name == "git" and any(isinstance(a, ast.Constant) and a.value == word for a in call.args):
                    found.add(node.name)
                lists = [n for a in call.args for n in ast.walk(a) if isinstance(n, ast.List) and len(n.elts) > 1]
                if any([getattr(e, "value", None) for e in a.elts[:2]] == ["git", word] for a in lists):
                    found.add(node.name)
    return found


def callers(tree, name):
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            for inner in ast.walk(node):
                if isinstance(inner, ast.Attribute) and inner.attr == name:
                    found.add(node.name)
    return found


class Rules(unittest.TestCase):
    def test_no_network(self):
        for rel, tree in modules():
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module or ""]
                for name in names:
                    self.assertNotIn(name.split(".")[0], NETWORK, "%s imports %s" % (rel, name))

    def test_git_fetch_and_push_only_after_an_approval(self):
        trees = dict(modules())
        fetch = {rel: functions_with(tree, "fetch") for rel, tree in trees.items()}
        push = {rel: functions_with(tree, "push") for rel, tree in trees.items()}
        self.assertEqual({k: v for k, v in fetch.items() if v},
                         {"temper_lib/repo.py": {"new_branch", "update_from", "fast_forward"}})
        self.assertEqual({k: v for k, v in push.items() if v}, {"temper_lib/repo.py": {"push"},
                                                                "temper_lib/pipefix.py": {"stash"}})  # git stash push: local
        self.assertEqual(callers(trees["temper_lib/finish.py"], "push"), {"_push_draft"})  # only from _push
        self.assertEqual(callers(trees["temper_lib/pipefix.py"], "push"), {"push"})  # the answer Push the repair
        self.assertEqual(callers(trees["temper_lib/pipeline.py"], "push"), {"answer", "_push_line"})
        self.assertEqual(callers(trees["temper_lib/pipefix.py"], "update_from"), {"_base"})
        named = lambda tree, name: {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and any(  # noqa
            isinstance(c, ast.Call) and getattr(c.func, "id", None) == name for c in ast.walk(n))}
        # the answers Commit and push them, Push them and go on, Update the checkout and go on of the Pipeline stage
        self.assertEqual(callers(trees["temper_lib/pipefix.py"], "fast_forward"), {"to_head"})
        self.assertEqual(callers(trees["temper_lib/pipeline.py"], "to_head"), {"_before_answer"})
        self.assertEqual(named(trees["temper_lib/pipeline.py"], "_push_line"), {"_before_answer"})
        self.assertEqual(named(trees["temper_lib/pipeline.py"], "_before_answer"), {"answer"})
        self.assertEqual(named(trees["temper_lib/finish.py"], "_push"), {"push_now"})  # the step push-now
        self.assertEqual(named(trees["temper_lib/finish.py"], "_prepare"), {"finish_step", "push_step"})
        steps = {n.name for n in ast.walk(trees["temper_lib/finish.py"]) if isinstance(n, ast.FunctionDef)
                 and any(isinstance(c, ast.Constant) and c.value == "push-now" for c in ast.walk(n))}
        self.assertEqual(steps, {"_prepare", "part_build_step"})  # both start only from _prepare
        self.assertEqual(callers(trees["temper_lib/flow.py"], "new_branch"), {"_approve_plan"})
        self.assertEqual(callers(trees["temper_lib/flow.py"], "_approve_plan"), set())
        chooser = [n for n in ast.walk(trees["temper_lib/flow.py"])
                   if isinstance(n, ast.FunctionDef) and n.name == "_choose"][0]
        self.assertIn("_approve_plan", {c.func.id for c in ast.walk(chooser)
                                        if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)})


if __name__ == "__main__":
    unittest.main()
