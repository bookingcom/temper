"""gates.json: the rows of each check that ran, with pass, fail or not measured (SPEC sections 7 and 12)."""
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


def record(root, stage, checks):
    """checks: a list of (result, text). The rows of the stage replace its earlier rows."""
    for result, _ in checks:
        if result not in RESULTS:
            raise ValueError("unknown result: %s" % result)
    kept = [r for r in rows(root) if r["stage"] != stage]
    new = [{"stage": stage, "check": text, "result": result, "accepted": False} for result, text in checks]
    _save(root, kept + new)


def accept(root, stage, check):
    """The person accepted a failed row. A row that passed has nothing to accept, so it stays as it is."""
    all_rows = rows(root)
    for r in all_rows:
        if r["stage"] == stage and r["check"] == check and r["result"] == "fail":
            r["accepted"] = True
    _save(root, all_rows)


def blocking(root):
    return [r for r in rows(root) if r["result"] == "fail" and not r["accepted"]]
