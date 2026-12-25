"""The rule of no dead end: each question has at least one option that moves the run forward with no model start.

"Try again" and "Stop" alone are a dead end (a real run, 2026-12-15: the person stopped at agent-failed with no way
on). Each option label of Temper is in one of two closed sets here; a new option that is in neither set fails, so
its author decides where it goes."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
from temper_lib import build, failure, finish, flow, lite, pipefix, planreview, review  # noqa: E402

# The run goes on, and no agent starts: an approval, an accept, a check with no agent, a way back to a menu.
FORWARD = {
    "Approve the intent", flow.LITE, flow.AGAIN, flow.NEW_BRANCH, flow.CURRENT_BRANCH, flow.BRANCH_NEW,
    flow.BRANCH_CURRENT, flow.CHECK_FILES, flow.NO_PLAN_REVIEW, flow.BACK, "Use them", "No", "Yes", "Go on",
    "Publish it", "Abandon it and start the new one", failure.CHECK[0], "Accept the task as done",
    build.REMOVE, review.ACCEPT, review.GO_ON, review.BACK, planreview.TO_APPROVAL, finish.FINISH, finish.PUSH,
    finish.ONE, finish.STACKED, finish.NO_PUSH, finish.BACK, flow.NOT_KNOWN, review.KEEP, review.UNDO,
    review.DECIDE, finish.OWN, "Wait for CI, then run Pipeline", "End here",
    "A review bot", "A person", "Let Temper propose an answer", "Do it", "Reply only", "Post the reply",
    flow.RUN_AGAIN, build.BACK, "Stash them and go on", "Commit and push them to the request",
    "Update the checkout and go on", "Push them and go on", pipefix.AGAIN, "Accept for this request",
    "Yes: I paste the link of its page", "No: leave it failed",
}
# The rest: an agent starts, the run stops, or the same question comes again.
OTHER = {
    "Try again", "Change them", failure.REPAIR[0], build.CHANGE, "Change", lite.MAKE_PLAN[0], "Stop", "More",
    "Grill me", "Teach me", flow.LEARN, planreview.ASK, planreview.INTENT, planreview.CHOOSE, review.REPAIR, review.WRITE,
    review.REPLAN, flow.SEE[0], flow.VIDEO, finish.AGAIN, finish.CHANGE, finish.TEACH, build.WRITE_AGAIN,
    "Yes: read its problems and repair them",
}
# Labels with a part that changes: an Allow names the file, a pick names the finding, Continue names the run.
FORWARD_HEADS = ("Allow: ", "#", "Continue the run ")
# A choice of the review of the plan names its text: an agent starts for it.
OTHER_HEADS = planreview.HEADS


def kind(label):
    if label in FORWARD or label.startswith(FORWARD_HEADS):
        return "forward"
    if label in OTHER or label.startswith(OTHER_HEADS):
        return "other"
    return None


def problems(ask):
    """The reasons that a question breaks the rule, or an empty list. A question of typed text takes Back (see
    terminal.BACK_LINE); each tab of intent-question has ready answers, and each answer moves the run on."""
    if ask is None or ask.get("free_text") or "questions" in ask:
        return []
    labels = [o["label"] for o in ask["options"]]
    out = ["the option \"%s\" of %s is in no set of tests/unit/forward.py" % (l, ask["id"])
           for l in labels if kind(l) is None]
    if not any(kind(l) == "forward" for l in labels):
        out.append("the question %s has no option that goes on with no agent start: %s"
                   % (ask["id"], ", ".join(labels)))
    return out
