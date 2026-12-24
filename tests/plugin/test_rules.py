"""The rules of plugin/ and the words that no file holds ()."""
import isolate  # noqa: F401  (first: no test reads the user file)
import ast
import json
import os
import re
import unittest

from helpers import PLUGIN, ROOT, plugin_files, read, repo_files

EXTENSIONS = (".md", ".json", ".yaml", ".py")
PLUGIN_JSON_KEYS = {"name", "displayName", "version", "description", "author", "homepage",
                    "repository", "license", "keywords", "commands", "agents", "skills"}
FORBIDDEN_NAMES = {"CLAUDE.md", "AGENTS.md", "CLAUDE.local.md", "package.json", "package-lock.json",
                   "requirements.txt", "pyproject.toml", "setup.py", "setup.cfg", "Pipfile"}

# Text that the directory refuses (download and run, credentials, package manager settings).
# The patterns are split so that this file does not hold the words it looks for.
REFUSED_TEXT = [
    re.compile(r"(curl|wget)\b[^\n|]*\|\s*(ba|z)?sh\b"),
    re.compile("API" + "_KEY"),
    re.compile(r"\.net" + "rc"),
    re.compile(r"(npm|pip|yarn)\s+config\s+set"),
    re.compile("pass" + "word", re.I),
]
# Booking internal words (internal hosts, GitLab paths, Jira keys, bpage).
INTERNAL_WORDS = [
    re.compile("git" + "lab", re.I),
    re.compile("b" + "page", re.I),
    re.compile("ji" + "ra", re.I),
    re.compile(r"[a-z0-9-]+\.book" + r"ing\.(com|net|io)"),
    re.compile(r"\b(GEN" + r"ENJ|GEN" + r"CNV)-?\d*\b"),
    re.compile("so" + "nar", re.I),  # the owner (2026-12-23): no product name of a quality service
    # the owner (2026-12-24): Temper stays open source; the internal profile names its own skills and tools
    re.compile("make-it-a-" + "video", re.I),
    re.compile("hyper" + "frames", re.I),
    re.compile(r"\bfab" + r"ric\b", re.I),
    re.compile("sdlc-" + "metrics", re.I),
    re.compile(r"\bba" + r"am\b", re.I),
    re.compile("Tool" + "box", re.I),
]
THIS_FILE = os.path.relpath(os.path.abspath(__file__), ROOT)


class PluginFiles(unittest.TestCase):
    def test_plugin_folder_has_files(self):
        self.assertTrue(plugin_files())

    def test_each_file_has_an_allowed_extension(self):
        for rel in plugin_files():
            name = os.path.basename(rel)
            self.assertFalse(name.startswith("."), rel)
            self.assertIn(os.path.splitext(name)[1], EXTENSIONS, rel)
            self.assertNotIn(name, FORBIDDEN_NAMES, rel)

    def test_no_file_starts_with_a_shebang(self):
        for rel in plugin_files():
            with open(os.path.join(ROOT, rel), "rb") as f:
                self.assertNotEqual(f.read(2), b"#!", rel)

    def test_plugin_json_holds_only_allowed_keys(self):
        data = json.loads(read("plugin/.claude-plugin/plugin.json"))
        self.assertLessEqual(set(data), PLUGIN_JSON_KEYS)
        self.assertEqual(data["name"], "temper")
        self.assertEqual(data["license"], "Apache-2.0")

    def test_each_listed_file_exists(self):
        data = json.loads(read("plugin/.claude-plugin/plugin.json"))
        for key in ("commands", "agents", "skills"):
            for rel in data.get(key, []):
                self.assertTrue(os.path.exists(os.path.join(PLUGIN, rel)), rel)

    def test_readme_says_what_temper_runs_and_changes(self):
        text = read("plugin/README.md")
        self.assertIn("## What Temper runs and changes", text)
        for word in ("python3", "git", "hook"):
            self.assertIn(word, text)

    def test_hooks_start_the_cli_in_isolated_mode(self):
        path = os.path.join(PLUGIN, "hooks", "hooks.json")
        if not os.path.exists(path):
            self.skipTest("no hooks yet")
        data = json.loads(read("plugin/hooks/hooks.json"))
        for groups in data["hooks"].values():
            for group in groups:
                for hook in group["hooks"]:
                    self.assertTrue(hook["command"].startswith('python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/'),
                                    hook["command"])


class Texts(unittest.TestCase):
    def test_no_refused_text_in_plugin(self):
        for rel in plugin_files():
            text = read(rel)
            for pattern in REFUSED_TEXT:
                self.assertIsNone(pattern.search(text), "%s: %s" % (rel, pattern.pattern))

    def test_no_internal_word_in_the_repository(self):
        for rel in repo_files():
            if rel == THIS_FILE or rel == "LICENSE" or rel.endswith((".png", ".jpg", ".mp4")):  # an image or a video has no text
                continue
            text = read(rel)
            for pattern in INTERNAL_WORDS:
                self.assertIsNone(pattern.search(text), "%s: %s" % (rel, pattern.pattern))


class Python(unittest.TestCase):
    def python_files(self):
        return [r for r in repo_files() if r.endswith(".py")]

    def test_python_files_parse_as_python_3_9(self):
        for rel in self.python_files():
            ast.parse(read(rel), filename=rel, feature_version=(3, 9))

    def test_no_syntax_newer_than_3_9(self):
        for rel in self.python_files():
            tree = ast.parse(read(rel), filename=rel)
            for node in ast.walk(tree):
                self.assertFalse(type(node).__name__ in ("Match", "TryStar", "TypeAlias"), rel)
                # X | Y in an annotation needs 3.10.
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for ann in [a.annotation for a in node.args.args] + [node.returns]:
                        if ann is not None:
                            self.assertFalse(any(isinstance(n, ast.BinOp) for n in ast.walk(ann)), rel)

    def test_cli_imports_the_standard_library_only(self):
        import sys
        stdlib = getattr(sys, "stdlib_module_names", None)
        if stdlib is None:
            self.skipTest("Python older than 3.10 has no list of standard modules")
        for rel in self.python_files():
            if not rel.startswith("plugin/"):
                continue
            for node in ast.walk(ast.parse(read(rel))):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    names = [node.module or ""]
                for name in names:
                    top = name.split(".")[0]
                    self.assertTrue(top in stdlib or top == "temper_lib", "%s imports %s" % (rel, name))


if __name__ == "__main__":
    unittest.main()
