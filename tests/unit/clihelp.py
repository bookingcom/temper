"""Start the real CLI in a throwaway git project."""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CLI = os.path.join(ROOT, "plugin", "scripts", "temper.py")
GUARD = os.path.join(ROOT, "plugin", "scripts", "guard_hold.py")


def stop_baseline(path):
    """Stop a baseline that still runs in a test project, so no process outlives the test."""
    try:
        with open(os.path.join(path, ".temper", "baseline.json"), encoding="utf-8") as f:
            pid = json.load(f).get("pid")
        if pid:
            os.killpg(pid, signal.SIGKILL)
    except (OSError, ValueError):
        pass


def whole(out):
    """The action with the text of the prompt file of an agent in agent.prompt, as the agent reads it."""
    if out.get("action") == "agent" and out["agent"].get("prompt_file"):
        with open(out["agent"]["prompt_file"], encoding="utf-8") as f:
            out["agent"]["prompt"] = f.read().rstrip("\n")
    return out


class Project:
    def __init__(self, git=True):
        self.path = os.path.realpath(tempfile.mkdtemp(prefix="temper-test-"))
        if git:
            subprocess.run(["git", "init", "-q", self.path], check=True)

    def remove(self):
        stop_baseline(self.path)
        shutil.rmtree(self.path, ignore_errors=True)

    def run(self, *args, stdin=None, cwd=None, env=None):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", **(env or {}))
        return subprocess.run([sys.executable, "-I", CLI] + list(args), input=stdin,
                              cwd=cwd or self.path, capture_output=True, text=True, env=env)

    def next(self, raw=False):
        """The next action. A summary comes alone before its question: unless raw, the two come back as
        one ask with that show, so a test reads them in one place."""
        pending, self.pending = getattr(self, "pending", None), None
        if pending and not raw:
            return pending
        result = self.run("next")
        assert result.returncode == 0, result.stderr + result.stdout
        out = whole(json.loads(result.stdout))
        if out["action"] == "ask" and out["ask"]["id"] == "commands" and not getattr(self, "keep_commands", False):
            assert self.run("answer", "commands", "1").returncode == 0  # the first run here: Use them
            return self.next(raw)
        if raw or out["action"] != "show":
            return out
        after = self.run("next")
        after = whole(json.loads(after.stdout)) if after.returncode == 0 else {}
        if after.get("action") == "ask" and not after["show"]:
            return dict(after, show=out["show"])
        self.pending = after  # the next call gives it
        return out

    def file(self, rel):
        return os.path.join(self.path, rel)

    def write(self, rel, text):
        path = self.file(rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
