"""The packs: which agent reads which pack. A built-in pack is a file of plugin/packs/; a pack file is a .md file
of the project (an entry of the config key packs with a / or the end .md, config.pack_files).

A pack names its stages in its front matter, the line `stages: [a, b]` between the two `---` lines at its top. A
pack file with no such line is read by the agents of each stage. When rules disagree, the project rules
(AGENTS.md, CLAUDE.md, .claude/rules/) win over a pack file, and a pack file wins over a built-in pack. No rule
changes or skips a check of Temper.
"""
import os
import re

FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "packs")
ORDER = ("When two rules disagree: the project rules (AGENTS.md, CLAUDE.md, .claude/rules/) win over a pack file, and "
         "a pack file wins over a built-in pack. No rule changes or skips a check of Temper.")


def front_stages(path):
    """The stages of the front matter of a file: a list, or None when it has no line `stages:` (or no file)."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError):
        return None
    head = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    match = re.search(r"^stages:\s*\[(.*)\]\s*$", head.group(1), re.M) if head else None
    return [s.strip() for s in match.group(1).split(",") if s.strip()] if match else None


def stages(name):
    """The stages of a built-in pack, or [] when it has no file."""
    return front_stages(os.path.join(FOLDER, name + ".md")) or []


def for_stage(stage, names, files=()):
    """The paths of the packs that the agent of the stage reads: the built-in packs of the config, then the pack
    files (absolute paths) whose stages hold the stage, or that name no stage."""
    built = [os.path.join(FOLDER, n + ".md") for n in names if "/" not in n and not n.endswith(".md")
             and stage in stages(n)]
    own = [p for p in files if front_stages(p) is None or stage in front_stages(p)]
    return built + own
