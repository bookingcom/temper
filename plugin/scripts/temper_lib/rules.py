"""The project rules of a run: the rules of the project instructions (AGENTS.md, CLAUDE.md, CONTRIBUTING.md) that
the intent declares in its section Project rules, each with its source line. A declared rule wins over
.claude/temper.config.yaml for the run (the owner, 2026-12-16). Temper reads no meaning from the instructions: the
intent agent declares each rule; the CLI checks its form and that its source line exists (R1)."""
import os
import re

from temper_lib import config, intent, repo

DEFAULT, BUG_DEFAULT = "feature/{key}-{slug}", "fix/{key}-{slug}"


def source_problems(root, rules):
    """Each declared rule whose source is not a project instruction of the root, or whose line does not exist."""
    out = []
    found = repo.instruction_files(root)
    items = ([("the branch", rules["branch"])] if rules.get("branch") else []) + [
        ("the command %s" % n, r) for n, r in sorted((rules.get("commands") or {}).items())]
    for what, r in items:
        name, _, line = r["source"].rpartition(":")
        if name not in found:
            out.append("Project rules: the source %s of %s is not a project instruction of this repository (%s)"
                       % (r["source"], what, ", ".join(found) or "none"))
            continue
        with open(os.path.join(root, name), encoding="utf-8", errors="replace") as f:
            count = len(f.read().splitlines())
        if not 1 <= int(line) <= count:
            out.append("Project rules: %s has %d lines, so the source %s of %s does not exist"
                       % (name, count, r["source"], what))
    return out


def problems(root, text):
    """[(row, reason)] of the sources of the section Project rules (its form is in intent.problems)."""
    return [(intent.ROW_RULES, reason) for reason in source_problems(root, intent.project_rules(text)[0])]


def declared(text):
    """The project rules of intent.md, for the state, or None when it declares none."""
    rules = intent.project_rules(text)[0]
    return rules if rules["branch"] or rules["commands"] else None


def user(root):
    """The local part of `git config user.email`, with each sign that a branch name cannot have as "-"."""
    out = repo.git(root, "config", "user.email")
    local = out.stdout.strip().split("@")[0] if out.returncode == 0 else ""
    return re.sub(r"[^A-Za-z0-9._-]+", "-", local).strip("-.")


def render(form, who, key, slug):
    """The branch name of a form. With no key (or no user), the field goes with the "-" or "_" next to it. The slug
    leaves out the key when it starts with it."""
    if key:
        low = key.lower()
        slug = slug[len(low) + 1:] if slug.startswith(low + "-") else "" if slug == low else slug
    name = form
    for field, value in (("user", who), ("key", key), ("slug", slug)):
        token = "{%s}" % field
        if value:
            name = name.replace(token, value)
        else:
            name = re.sub(r"\{%s\}[-_]|[-_]\{%s\}|\{%s\}" % (field, field, field), "", name)
    return re.sub(r"/{2,}", "/", name).strip("/")


def form_of(root, state):
    """(the branch form of the run, where it comes from): a declared rule, branch.name of the config, or the
    default of Temper."""
    rule = (state.get("project_rules") or {}).get("branch")
    if rule:
        return rule["form"], rule["source"]
    form = config.load(root, rules=False)["branch.name"]
    if form:
        return form, config.REL
    return (BUG_DEFAULT if state.get("route") == "bug" else DEFAULT), None


def branch_for(root, state):
    """The name of the new branch of the run. A name that git refuses falls back to the default form."""
    key = repo.ticket_key(repo.run_key(state) or "")
    form, _ = form_of(root, state)
    slug = state.get("branch_slug") or state["slug"]  # not the folder name: its key and its number stay out
    name = render(form, user(root), key, slug)
    if not name or repo.git(root, "check-ref-format", "--branch", name).returncode != 0:
        name = render(BUG_DEFAULT if state.get("route") == "bug" else DEFAULT, None, key, slug)
    return name


def box_lines(root, state):
    """The row Project rules of the box of approval 1: each declared rule, and when it differs from the config."""
    rules = state.get("project_rules") or {}
    conf = config.load(root, rules=False)
    lines = []
    if rules.get("branch"):
        before = conf["branch.name"]
        r = rules["branch"]
        lines.append("Branch %s (%s): %s" % (r["form"], r["source"], "the same as the config" if before == r["form"]
                                              else "wins over the config (%s)" % before if before
                                              else "wins over the default of Temper (%s)" % DEFAULT))
    for name, r in sorted((rules.get("commands") or {}).items()):
        before = conf["check.commands"].get(name)
        lines.append("Command %s %s (%s): %s" % (name, r["command"], r["source"], "the same as the config"
                                                 if before == r["command"] else "wins over the config (%s)" % before
                                                 if before else "the config has no %s command" % name))
    return lines
