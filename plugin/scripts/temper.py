"""The Temper CLI. Start it as: python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/temper.py" <command>"""
import os
import sys

if sys.version_info[:2] < (3, 9):
    print("Temper needs Python 3.9 or later. This Python is %d.%d." % sys.version_info[:2])
    sys.exit(1)

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from temper_lib.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
