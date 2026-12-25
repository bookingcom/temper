"""A script that plays the main conversation.

It reads `next`, answers each question from a list, and puts a fixture in the place of each agent. A fixture
is a function (project_path, prompt) that writes the files of the agent and calls the agent commands.
The result is a transcript: a list of tuples that a scenario compares.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CLI = os.path.join(ROOT, "plugin", "scripts", "temper.py")
MAKE = os.path.join(ROOT, "tests", "make_sample.py")
SAMPLES = {"python": [], "maven": ["--java", "maven"], "gradle": ["--java", "gradle"], "typescript": ["--ts"]}
REPORTING = ("maven", "gradle", "typescript")  # the samples whose test command writes reports
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))
import forward  # noqa: E402


def cli(path, *args, stdin=None):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, "-I", CLI] + list(args), input=stdin, cwd=path,
                          capture_output=True, text=True, env=env)


def make_sample(kind):
    base = os.path.realpath(tempfile.mkdtemp(prefix="temper-e2e-"))
    path = os.path.join(base, kind)
    os.environ["E2E"] = path  # the folder of the test helpers (.report.sh, .acceptance.sh) for the commands
    subprocess.run([sys.executable, MAKE, path] + SAMPLES[kind], check=True, capture_output=True)
    sys.path.insert(0, os.path.join(ROOT, "plugin", "scripts"))
    from temper_lib import baseline  # the sample has passed its first run: the config holds its test command
    os.makedirs(os.path.join(path, ".claude"))
    with open(os.path.join(path, ".claude", "temper.config.yaml"), "w", encoding="utf-8") as f:
        f.write("check.commands:\n  test: %s\n" % sample_command(path))
    with open(os.path.join(path, ".git", "info", "exclude"), "a", encoding="utf-8") as f:
        f.write(".report.sh\n.acceptance.sh\n")  # helpers of the tests, outside the commits of the sample
    with open(os.path.join(path, ".report.sh"), "w", encoding="utf-8") as f:
        f.write(REPORT_SH)
    with open(os.path.join(path, ".acceptance.sh"), "w", encoding="utf-8") as f:
        f.write(ACCEPTANCE_SH)
    return base, path


def stop_baselines(base):
    """Stop each baseline that still runs below base, so no process outlives the test."""
    for folder, dirs, files in os.walk(base):
        if os.path.basename(folder) == ".temper" and "baseline.json" in files:
            try:
                with open(os.path.join(folder, "baseline.json"), encoding="utf-8") as f:
                    pid = json.load(f).get("pid")
                if pid:
                    os.killpg(pid, signal.SIGKILL)
            except (OSError, ValueError):
                pass


def remove(base):
    stop_baselines(base)
    shutil.rmtree(base, ignore_errors=True)


def git_log(path):
    out = subprocess.run(["git", "-C", path, "log", "--format=%s"], capture_output=True, text=True)
    return out.stdout.splitlines()


def changed_paths(path):
    out = subprocess.run(["git", "-C", path, "status", "--porcelain", "--untracked-files=all"],
                         capture_output=True, text=True)
    return sorted(line[3:] for line in out.stdout.splitlines() if line[3:] != ".claude/temper.config.yaml")


def file_in_prompt(prompt):
    match = re.search(r"Write the file (\S+?)\.?$", prompt, re.M)
    return match.group(1) if match else None


PLAN = """# Plan: the quantity limit

- Request: Limit the quantity
- Date: 2026-11-29
- Status: draft

## Request
Limit the quantity of one item in a cart to 10.

## Groups

### G1: the limit in the cart
- Files: `cart/limit.txt`, `tests/limit_test.txt`
- Check: `true`

#### T1: an 11th unit fails
- Files: `cart/limit.txt`, `tests/limit_test.txt`
- Test: `test -s cart/limit.txt`
- Does: add refuses an 11th unit of one item.

## Scenarios

### AC-01: completed by G1
- S1: an 11th unit fails
  - Then: add raises an error that names the limit of 10
  - Test: `true`

### AC-02: completed by G1
- S2: the cart stays as it was
  - Then: the quantity is 10 after the error
  - Test: `true`

## Sources
- cart/ [confirmed]: the cart and its tests
"""


# The JUnit report of a task test command, as a test tool writes it: the baseline of Maven and Gradle writes
# reports, so a task test of those samples that wrote none would not be a red.
REPORT_SH = """code=$1
f="${PYTEST_ADDOPTS##*--junitxml=}"
if [ -f "$f" ] && ! grep -q "classname='e2e'" "$f"; then exit "$code"; fi  # the command wrote its own report
if [ "$code" = 0 ]; then bad=""; else bad="<failure message='exit $code'/>"; fi
echo "<testsuite><testcase classname='e2e' name='task'>$bad</testcase></testsuite>" > "$f"
exit "$code"
"""


ACCEPTANCE_SH = """out=target/surefire-reports/TEST-acceptance.xml
[ -f build.gradle ] && out=build/test-results/test/TEST-acceptance.xml
case "$1" in --outputFile=*) out="${1#--outputFile=}";; esac
rm -f "$out"; code=0; cases=""
for f in tests/acceptance*.sh tests/acceptance/*.sh; do
  [ -f "$f" ] || continue
  case "$f" in *helper*) continue;; esac
  n=$(basename "$f" .sh)
  if PYTEST_ADDOPTS=--junitxml=/dev/null sh "$f" >/dev/null 2>&1; then
    cases="$cases<testcase classname='acceptance' name='$n'/>"
  else
    code=1; cases="$cases<testcase classname='acceptance' name='$n'><failure message='red'/></testcase>"
  fi
done
[ -z "$cases" ] && exit 0
mkdir -p "$(dirname "$out")"
case "$out" in build/*) touch build/test-results/test/TEST-*.xml 2>/dev/null;; esac  # Gradle skips an up-to-date test task: its reports still hold the tests of the sample
echo "<testsuite>$cases</testsuite>" > "$out"
exit $code
"""


def sample_command(path):
    """The test command of the sample. In the samples that write reports it also runs the shell acceptance tests of
    the fixtures and writes their report, as the CI of a real project runs its acceptance tests."""
    from temper_lib import baseline
    command = baseline.find_command(path)
    # through $E2E, the folder of the sample (make_sample sets it): the runner is in no commit, and a part of a stacked
    # push builds alone in a copy of its commits (a real project commits its runner). A short name keeps the
    # command short in the boxes and the questions.
    kind = os.path.basename(path)
    if kind == "typescript":  # a report path that Temper reads: the file of an --outputFile option of the command
        return command + " && sh $E2E/.acceptance.sh --outputFile=.temper/reports/acceptance.xml"
    return command + " && sh $E2E/.acceptance.sh" if kind in REPORTING else command


def reported(path, text):
    """For the Maven and Gradle samples: each task test command and check command of a plan or rca.md also writes
    its report (the tests of these samples write reports, so a run that must pass must write one)."""
    if os.path.basename(path) not in REPORTING:
        return text
    return re.sub(r"(- Test: |- Check: |## Test command\n)`([^`]+)`", r"\1`( \2 ); sh .report.sh $?`", text)


def reported_body(path, text):
    """For the Maven and Gradle samples: the text of a shell acceptance test that also writes its report."""
    if os.path.basename(path) not in REPORTING:
        return text
    # through $E2E, as the runner of sample_command: a part of a stacked push builds alone
    return "( %s\n); sh $E2E/.report.sh $?\n" % text.rstrip("\n")


def plan_fixture(path, prompt, text=PLAN):
    target = file_in_prompt(prompt)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        f.write(reported(path, text))


def write(path, rel, text):
    """Write a file of the project. A config with no test command keeps the test command of the sample, so the
    first-run question does not come."""
    if rel == ".claude/temper.config.yaml" and "  test:" not in text:
        test = "  test: %s\n" % sample_command(path)
        text = text.replace("check.commands:\n", "check.commands:\n" + test) if "check.commands:" in text else \
            text + "check.commands:\n" + test
    target = os.path.join(path, rel)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        f.write(text)


def acceptance_fixture(path, prompt):
    """One acceptance test for the two criteria of the intent, red before the code."""
    rel = "tests/acceptance_limit.sh"
    write(path, rel, reported_body(path, "test -s cart/limit.txt\n"))
    write(path, ".temper/acceptance/manifest.json", json.dumps(
        {"tests": [{"path": rel, "criteria": ["AC-01", "AC-02"], "command": "sh " + rel}]}))
    assert cli(path, "acceptance", "record").returncode == 0


def build_fixture(path, prompt):
    """A builder: task red, then each file of the task, then task green."""
    found = re.search(r"^Your task: (T\d+) ", prompt, re.M)
    if found is None:  # a repair of a group: this builder repairs nothing
        return
    task = found.group(1)
    files = re.search(r"^The files of your task: (.*)\.$", prompt, re.M).group(1).split(", ")
    cli(path, "task", "red", task)
    for rel in files:
        write(path, rel, "10\n")
    cli(path, "task", "green", task)


def prompt_list(prompt, head):
    """The items of the line `<head>: a, b, c.` of a prompt."""
    match = re.search(r"^%s: (.*)\.$" % re.escape(head), prompt, re.M)
    return [] if match is None or match.group(1) == "none" else match.group(1).split(", ")


def clean_review(prompt, findings=(), answers=None):
    """A review.json that reads each changed file and finds each criterion implemented and proved."""
    data = {"files_read": prompt_list(prompt, "The changed files"), "findings": list(findings)}
    kept = prompt_list(prompt, "Answer each of these kept findings")
    if kept or "Answer each of these kept findings" in prompt:
        data["answers"] = answers if answers is not None else [
            {"number": int(n.lstrip("#")), "still_open": False} for n in kept]
    else:
        data["criteria"] = [{"id": c.split(" ")[0], "implemented": True, "test_proves_it": True,
                             "reason": "its acceptance test checks it"} for c in prompt_list(prompt, "The criteria")]
        scope = re.search(r"^In scope, from the intent: (.*)\. Write one entry", prompt, re.M)
        if scope:
            data["scope"] = [{"item": scope.group(1), "done": True, "reason": "the change does it"}]
    return data


def review_fixture(path, prompt):
    write(path, file_in_prompt(prompt), json.dumps(clean_review(prompt)))


def plan_review_path(prompt):
    match = re.search(r"^Write only the file (\S+), in this form", prompt, re.M)
    return match.group(1) if match else None


def plan_review_fixture(path, prompt, findings=()):
    """A plan-review.json with no finding (or the given findings)."""
    target = plan_review_path(prompt)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        f.write(json.dumps({"findings": list(findings)}))


def is_plan_review(obj):
    return obj["action"] == "agent" and obj["agent"]["name"] == "review" and "route: plan" in obj["agent"]["prompt"]


def verify_fixture(path, prompt, result="confirmed"):
    """A verify agent that confirms each finding by reading: the run goes on as with no verify."""
    numbers = [int(n) for n in re.findall(r"^- #(\d+) ", prompt, re.M)]
    target = re.search(r"^Write (\S+verify\.json) in this form", prompt, re.M).group(1)
    with open(target, "w", encoding="utf-8") as f:
        f.write(json.dumps({"findings": [{"finding": n, "result": result, "test": None, "why_no_test": "by reading",
                                          "evidence": "the claim matches the code"} for n in numbers]}))


AFTER_MMD = "flowchart LR\n  cart[Cart] -->|add| limit[the limit of 10]:::new\n"


def picture_fixture(path, prompt, views=None):
    """A picture agent: the views that the prompt names (each with a first line `flowchart`) and the page. A video
    prompt gets the line of no-video.txt, as in a session with no video tool."""
    folder = re.search(r"^Write only in (\S+?)\.$|in the project only in (\S+?)\.$", prompt, re.M)
    folder = folder.group(1) or folder.group(2)
    os.makedirs(folder, exist_ok=True)
    if "explainer.mp4" in prompt:
        with open(os.path.join(folder, "no-video.txt"), "w", encoding="utf-8") as f:
            f.write("no video tool in this session\n")
        return
    names = views if views is not None else [n for n in ("today.mmd", "after.mmd", "steps.mmd") if "/" + n in prompt]
    for name in names:
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(AFTER_MMD if name == "after.mmd" else "flowchart LR\n  cart[Cart] --> store[Store]\n")
    with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as f:
        f.write("<html><p>Draft</p></html>\n")


DEFAULT_FIXTURES = {"plan": plan_fixture, "acceptance": acceptance_fixture, "build": build_fixture,
                    "review": review_fixture}


class Unexpected(AssertionError):
    pass


def check_ask(ask):
    """A question has two to four options (each tab of intent-question too); typed text has none."""
    tabs = ask["questions"] if "questions" in ask else ([] if ask.get("free_text") else [ask])
    for tab in tabs:
        if not 2 <= len(tab["options"]) <= 4:
            raise Unexpected("The question %s has %d options" % (ask["id"], len(tab["options"])))
    dead = forward.problems(ask)  # no dead end: a way on with no agent start
    if dead:
        raise Unexpected("; ".join(dead))


def whole(out):
    """The action with the text of the prompt file of an agent in agent.prompt, as the agent reads it."""
    if out.get("action") == "agent" and out["agent"].get("prompt_file"):
        with open(out["agent"]["prompt_file"], encoding="utf-8") as f:
            out["agent"]["prompt"] = f.read().rstrip("\n")
    return out


def _declared(path):
    """True when the last repair has a declaration of its design (the fixture ran `repair design`)."""
    with open(os.path.join(path, ".temper", "state.json"), encoding="utf-8") as f:
        repairs = json.load(f).get("review_repairs") or []
    return bool(repairs and repairs[-1].get("design"))


def play(path, fixtures, answers, request=None, limit=60, until=None, questions=None):
    """Start with the request (or continue with `next`), then play to `done`, or to the start of the agent
    `until`. With a list questions: the text of each question is added to it."""
    answers = list(answers)
    transcript = []
    if request is not None:
        result = cli(path, "start", "--stdin", stdin=request)
    else:
        result = cli(path, "next")
    if result.returncode != 0:
        return transcript + [("stop", result.stdout.strip())]
    obj = whole(json.loads(result.stdout))
    for _ in range(limit):
        if obj["show"]:
            transcript.append(("show", obj["show"]))
        action = obj["action"]
        if action == "done":
            transcript.append(("done",))
            return transcript
        if action == "show":
            transcript.append(("printed",))
        if is_plan_review(obj) and "plan-review" not in fixtures:  # a clean review of the plan, not in the transcript
            if transcript[-1:] == [("show", obj["show"])]:
                transcript.pop()
            plan_review_fixture(path, obj["agent"]["prompt"])
            done = cli(path, "agent-done", "review")
            if done.returncode != 0:
                raise Unexpected("agent-done review of the plan failed: %s" % done.stdout)
        elif action == "agent" and obj["agent"]["name"] == "verify" and "verify" not in fixtures:
            if transcript[-1:] == [("show", obj["show"])]:  # the verify agent of a scenario that does not test it
                transcript.pop()
            verify_fixture(path, obj["agent"]["prompt"])
            done = cli(path, "agent-done", "verify")
            if done.returncode != 0:
                raise Unexpected("agent-done verify failed: %s" % done.stdout)
        elif action == "agent" and obj["agent"]["name"] == "picture" and "picture" not in fixtures:
            if transcript[-1:] == [("show", obj["show"])]:  # the picture at Finish, of a scenario that does not test it
                transcript.pop()
            picture_fixture(path, obj["agent"]["prompt"])
            done = cli(path, "agent-done", "picture")
            if done.returncode != 0:
                raise Unexpected("agent-done picture failed: %s" % done.stdout)
        elif action == "agent":
            name = obj["agent"]["name"]
            if is_plan_review(obj):
                name = "plan-review"
            transcript.append(("agent", name))
            if name == until:
                return transcript
            fixture = fixtures.get(name) or DEFAULT_FIXTURES[name]
            fixture(path, obj["agent"]["prompt"])
            if name == "build" and "\nYour repair: repair " in obj["agent"]["prompt"] and \
                    getattr(fixture, "design", "same") and not _declared(path):  # the declaration of a repair
                cli(path, "repair", "design", getattr(fixture, "design", "same"),
                    stdin=getattr(fixture, "design_reason", ""))
            done = cli(path, "agent-done", "review" if name == "plan-review" else name)
            transcript.append(("agent-done", name, done.returncode))
        elif action == "ask":
            if transcript[-1:] == [("printed",)]:  # the summary came alone just before its question
                transcript.pop()
            ask = obj["ask"]
            check_ask(ask)
            question = ask["question"]
            if questions is not None:
                questions.append(question)
            if "\n━━━━━━" in question and "━━ Temper · " in question and "━━ Temper · " not in obj["show"]:
                begin = question.index("━━ Temper · ")
                transcript.append(("show", question[begin:question.index("\n━━━━━━", begin) + 7]))
            if "questions" in ask:
                options = [[o["label"] for o in q["options"]] for q in ask["questions"]]
            else:
                options = None if ask["free_text"] else [o["label"] for o in ask["options"]]
            transcript.append(("ask", ask["id"], options))
            if not answers and ask["id"] == "approval-3":  # a scenario that ends before Finish: the person stops
                labels = [o["label"] for o in ask["options"]]
                answers = [("approval-3", labels.index("Stop" if "Stop" in labels else "More") + 1)]
            if ask["id"] == "commands" and (answers[:1] or [("",)])[0][0] != "commands":
                transcript.pop()  # the first run in the sample: Use them, as a person who reads them does
                answers.insert(0, ("commands", 1))
            if not answers:
                raise Unexpected("No answer is left for the question %s. Transcript: %r" % (ask["id"], transcript))
            qid, value = answers.pop(0)
            if qid != ask["id"]:
                raise Unexpected("The question is %s, the next answer is for %s" % (ask["id"], qid))
            if isinstance(value, int):
                result = cli(path, "answer", qid, str(value))
            elif isinstance(value, list):
                result = cli(path, "answer", qid, *[str(v) for v in value])
            else:
                result = cli(path, "answer", qid, "--stdin", stdin=value)
            if result.returncode != 0:
                transcript.append(("refused", result.stdout.strip()))
        elif action == "skill":
            transcript.append(("skill", obj["skill"]["name"]))
        elif action == "show":
            pass
        elif action == "open":
            transcript.append(("open", os.path.relpath(obj["open"]["path"], path)))
        elif action == "share":
            transcript.append(("share", os.path.relpath(obj["share"]["page"], path), obj["share"]["where"]))
        else:
            raise Unexpected("Unknown action: %s" % action)
        result = cli(path, "next")
        if result.returncode != 0:
            raise Unexpected("next failed: %s" % result.stdout)
        obj = whole(json.loads(result.stdout))
    raise Unexpected("The run did not end in %d actions" % limit)
