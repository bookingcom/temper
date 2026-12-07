"""The packs of plugin/packs/: which agent reads which pack (SPEC section 11)."""
import os
import re

FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "packs")


def stages(name):
    """The stages of the front matter line `stages: [a, b]` of a pack, or [] when it has no file."""
    try:
        with open(os.path.join(FOLDER, name + ".md"), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return []
    match = re.search(r"^stages:\s*\[(.*)\]\s*$", text, re.M)
    return [s.strip() for s in match.group(1).split(",") if s.strip()] if match else []


def for_stage(stage, names):
    """The paths of the packs of the config that the agent of the stage reads."""
    return [os.path.join(FOLDER, n + ".md") for n in names if stage in stages(n)]
