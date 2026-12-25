"""tests/make_sample.py: the four sample projects."""
import isolate  # noqa: F401  (first: no test reads the user file)
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MAKE = os.path.join(os.path.dirname(HERE), "make_sample.py")

KINDS = {
    "python": ([], "make", ["make", "-s", "test"]),
    "maven": (["--java", "maven"], "mvn", ["mvn", "-q", "test"]),
    "gradle": (["--java", "gradle"], "gradle", ["gradle", "-q", "--no-daemon", "test"]),
    "typescript": (["--ts"], "npm", ["npm", "test"]),
}


def make(folder, *args):
    return subprocess.run([sys.executable, MAKE, folder] + list(args), capture_output=True, text=True)


class Samples(unittest.TestCase):
    def setUp(self):
        self.base = os.path.realpath(tempfile.mkdtemp(prefix="temper-sample-"))

    def tearDown(self):
        shutil.rmtree(self.base, ignore_errors=True)

    def check(self, kind):
        args, tool, command = KINDS[kind]
        folder = os.path.join(self.base, kind)
        result = make(folder, *args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        log = subprocess.run(["git", "-C", folder, "log", "--oneline"], capture_output=True, text=True).stdout
        self.assertEqual(len(log.splitlines()), 1)
        status = subprocess.run(["git", "-C", folder, "status", "--porcelain"], capture_output=True, text=True)
        self.assertEqual(status.stdout, "")
        with open(os.path.join(folder, "REQUESTS.md"), encoding="utf-8") as f:
            requests = f.read()
        for head in ("## 1. A bug", "## 2. A clear feature", "## 3. A vague feature"):
            self.assertIn(head, requests)
        if not shutil.which(tool):
            self.skipTest("%s is not installed here: the %s sample was made, but its tests did not run"
                          % (tool, kind))
        run = subprocess.run(command, cwd=folder, capture_output=True, text=True, timeout=600)
        self.assertEqual(run.returncode, 0, run.stdout[-3000:] + run.stderr[-3000:])

    def test_python(self):
        self.check("python")

    def test_maven(self):
        self.check("maven")

    def test_gradle(self):
        self.check("gradle")

    def test_typescript(self):
        self.check("typescript")

    def test_the_bug_of_the_request_is_real(self):
        folder = os.path.join(self.base, "bug")
        make(folder)
        code = ("import sys; sys.path.insert(0, '.'); from cart.cart import Cart; c = Cart(); "
                "c.add('pen', 1000); c.apply_code('SAVE10'); c.apply_code('SAVE10'); print(c.total())")
        out = subprocess.run([sys.executable, "-c", code], cwd=folder, capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), "800")

    def test_a_folder_that_is_not_empty_is_refused(self):
        os.makedirs(os.path.join(self.base, "full"))
        open(os.path.join(self.base, "full", "x"), "w").close()
        result = make(os.path.join(self.base, "full"))
        self.assertEqual(result.returncode, 2)
        self.assertIn("not empty", result.stdout)

    def test_an_unknown_option_is_refused(self):
        self.assertEqual(make(os.path.join(self.base, "x"), "--java", "ant").returncode, 2)


if __name__ == "__main__":
    unittest.main()
