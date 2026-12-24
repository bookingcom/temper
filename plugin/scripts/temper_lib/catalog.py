"""The one list of the agents, the question ids and the check rows of the CLI.

Only the names of the agents: terminal.model reads the model of each one from its agent file, so a new host
changes only its agent files and its write hold."""
from temper_lib import build, check, fix, intent, lite, plan, review

AGENTS = ("intent", "plan", "acceptance", "build", "review", "rca", "fix", "verify", "request", "picture")
QUESTION_IDS = ("intent-question", "approval-1", "baseline", "approval-2", "agent-failed", "second-start",
                "abandon", "handoff", "see", "file-other-group", "file-no-group",
                "build-failed", "findings", "repair-design", "approval-3", "branch", "lite-limit", "commands", "guidelines")

CHECK_ROWS = intent.ROWS + plan.ROWS + fix.ROWS + build.ROWS + lite.ROWS + review.ROWS + check.ROWS
