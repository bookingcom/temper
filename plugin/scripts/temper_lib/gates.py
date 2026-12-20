"""gates.json: the rows of each check that ran, with pass, fail or not measured."""
import json
import os

from temper_lib import store

RESULTS = ("pass", "fail", "not measured")


def path(root):
    return os.path.join(store.temper_dir(root), "gates.json")


def rows(root):
    if not os.path.exists(path(root)):
        return []
    try:
        with open(path(root), encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or not isinstance(data.get("rows"), list):
            raise ValueError("no rows")
        return data["rows"]
    except (OSError, ValueError):
        raise store.Stop("The file .temper/gates.json is broken. Temper cannot read the checks.")


def _save(root, all_rows):
    store.write_file(path(root), json.dumps({"rows": all_rows}, indent=2, ensure_ascii=False) + "\n")


def record(root, stage, checks, state=None):
    """checks: a list of (result, text). The rows of the stage replace its earlier rows. With state, each row is a
    check event of the events command, only when the rows of the stage changed: a summary that records the same rows
    again sends nothing."""
    for result, _ in checks:
        if result not in RESULTS:
            raise ValueError("unknown result: %s" % result)
    before = rows(root)
    kept = [r for r in before if r["stage"] != stage]
    new = [{"stage": stage, "check": text, "result": result, "accepted": False} for result, text in checks]
    _save(root, kept + new)
    old = [(r["check"], r["result"]) for r in before if r["stage"] == stage]
    if state is not None and old != [(text, result) for result, text in checks]:
        from temper_lib import store
        name, _, group = stage.partition(" ")
        for result, text in checks:
            store.stamp(state, "check", stage=name, check=text, result=result, **({"group": group} if group else {}))


def accept(root, stage, check):
    """The person accepted a failed row. A row that passed has nothing to accept, so it stays as it is."""
    all_rows = rows(root)
    for r in all_rows:
        if r["stage"] == stage and r["check"] == check and r["result"] == "fail":
            r["accepted"] = True
    _save(root, all_rows)


def blocking(root):
    return [r for r in rows(root) if r["result"] == "fail" and not r["accepted"]]
