"""ledger.jsonl: one line for each test run that counts. Only the CLI writes it, by running the command."""
import json
import os
import signal
import subprocess
import time

from temper_lib import config, store


def path(root):
    return os.path.join(store.temper_dir(root), "ledger.jsonl")


def run(root, kind, ident, command, limit=None, judge=None, cwd=None):
    """Run a project command in the root, with the environment of the person and the variables of check.env,
    and record it. After limit seconds the command and its children stop, and the exit is None. judge(exit,
    output) gives more fields for the record."""
    begin = time.time()
    env = dict(os.environ)
    env.update((k, os.path.expandvars(v)) for k, v in config.load(root)["check.env"].items())
    child = subprocess.Popen(command, shell=True, cwd=cwd or root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, start_new_session=limit is not None, env=env)
    try:
        output, code = child.communicate(timeout=limit)[0], child.returncode
    except subprocess.TimeoutExpired:
        os.killpg(child.pid, signal.SIGKILL)
        output, code = child.communicate()[0], None
    record = {"at": store.now(), "run": _run_slug(root), "kind": kind, "id": ident, "command": command,
              "exit": code, "seconds": round(time.time() - begin, 1)}
    text = output.decode("utf-8", "replace")
    if judge is not None:
        record.update(judge(code, text))
    os.makedirs(store.temper_dir(root), exist_ok=True)
    with open(path(root), "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record, text


def _run_slug(root):
    """The slug of the active run, so that the rows of two runs in one ledger stay apart; else None."""
    try:
        state = store.load_state(root)
    except store.Stop:
        return None
    return state.get("slug") if state else None


def records(root):
    if not os.path.exists(path(root)):
        return []
    try:
        with open(path(root), encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError):
        raise store.Stop("The file .temper/ledger.jsonl is broken. Temper cannot read the test runs.")
