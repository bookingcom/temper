"""Each test module imports this first: no test reads the user file of the developer (~/.config/temper/config.yaml).

A user file with events.command would start the real events command at each test run, and send test events to real
dashboards. tests/run.py sets the same variable; this module covers a run of one folder with python3 -m unittest.
A test of the user file removes the variable and sets HOME to a temporary folder.
"""
import os

os.environ["TEMPER_USER_FILE"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "no-user-file", "config.yaml")
