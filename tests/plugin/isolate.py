"""Each test module imports this first: no test reads the user file of the developer (~/.config/temper/config.yaml).

A user file with events.command would start the real events command at each test run, and send test events to real
dashboards. tests/run.py sets the same variable; this module covers a run of one folder or of one file. A test of
the user file removes the variable and sets HOME to a temporary folder. Each test folder has this same file, so that
a file runs alone too (python3 tests/plugin/test_rules.py).
"""
import os

os.environ["TEMPER_USER_FILE"] = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                              "no-user-file", "config.yaml")
