"""The commands of the CLI: start, next, agent-done, answer."""
import json
import os
import sys

from temper_lib import baseline, build, config, flow, install, pipeline, repo, review, store, terminal, verify, words

USAGE = ("Usage: temper.py start [--lite | --fix] --stdin | next | agent-done <name> | answer <id> <n> [<n> ...] | "
         "answer <id> --stdin\nFor agents: temper.py task red|green|guard <id> | task need <id> <path> | "
         "task stop <id> | task wrong <id> <path> [#<n> ...] | repair design same|changed | acceptance record | check intent | verify run <finding> <path>")


def _utf8():
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


POINTER = ("Your prompt from Temper is the file %s. Read it whole before anything else, then do what it says. "
           "Its text is your prompt, as if it were here.")


def _emit(root, action):
    """Print an action of the loop, and keep the question that waits for the hook. The prompt of an agent goes to a
    file, and the agent gets one line with its path: the prompt never enters the main conversation, where each turn
    reads it again (a real run, 2026-12-16: the context of the main conversation grew to 259K tokens, the prompts in
    it two times). The JSON is compact for the same reason."""
    where = action.pop("where", None)  # for the screen only: the model does not get it
    terminal.fit(action)  # a long question: its facts go to the show, before the question
    store.keep_ask(root, action)
    store.keep_show(root, action, where)
    if action.get("action") == "agent":
        action["agent"] = dict(action["agent"], prompt_file=store.keep_prompt(root, action["agent"]["name"],
                                                                                action["agent"]["prompt"]))
        action["agent"]["prompt"] = POINTER % action["agent"]["prompt_file"]
    print(json.dumps(action, ensure_ascii=False, separators=(",", ":")))


def cmd_start(args):
    route = "bug" if "--fix" in args else "lite" if "--lite" in args else "full"
    flag = {"bug": ["--fix"], "lite": ["--lite"]}.get(route, [])
    if sorted(args) != sorted(["--stdin"] + flag):
        raise store.Stop("Give the request on standard input: temper.py start [--lite | --fix] --stdin", 2)
    request = words.unquote(sys.stdin.read())
    if not request:
        raise store.Stop("The request is empty. Type what to build.", 2)
    root = repo.find_root()
    word = words.find(request, route)
    state = store.load_state(root)
    if word in ("abandon", "handoff") and state is not None:
        flow.interrupt(root, state, word)
        _emit(root, flow.next_action(root, state))
        return 0
    if word == "lite":  # `lite <feature>`: the request is the text after the word
        request, route, word = request.split(None, 1)[1].strip(), "lite", None
    if word == "pipeline":
        _emit(root, pipeline.start(root))
        return 0
    if word is not None:
        _emit(root, {"show": word_text(root, word), "action": "done"})
        return 0
    if state is not None:
        repo.preflight(root)
        flow.interrupt(root, state, "second-start", request, route)
        _emit(root, flow.next_action(root, state))
        return 0
    _emit(root, flow.next_action(root, flow.begin(root, request, route)))
    return 0


def init_text(root, state):
    if store.load_state(root) is None:
        repo.preflight(root)
    lines = install.install(root)
    path = os.path.join(root, config.REL)
    if os.path.exists(path):
        lines.append("The config %s is there. Temper did not change it." % config.REL)
    elif state is not None and state.get("hold"):
        lines.append("The config template is not written: the run %s changes no project file until you approve "
                     "its plan." % state["slug"])
    else:
        store.write_file(path, install.template(root))
        lines.append("Temper wrote the config template %s, with the check commands that it found in your "
                     "build files. Read them, and change a command that is not right for this project." % config.REL)
    return "\n".join(lines)


def word_text(root, word):
    state = store.load_state(root)
    if word == "init":
        return init_text(root, state)
    if word == "init --remove":
        return "\n".join(install.remove(root))
    if word in ("abandon", "handoff"):
        return "No run is active."
    if word == "status":
        return "No run is active." if state is None else words.status(state, flow.waits(root, state))
    if state is None:
        return words.newest_report(root)
    path = os.path.join(store.spec_dir(root, state["slug"]), "report.md")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return f.read().rstrip("\n")
    return words.report_so_far(state)


def cmd_next(args):
    if args:
        raise store.Stop(USAGE, 2)
    root = repo.find_root()
    state = store.load_state(root)
    if state is None and pipeline.pending(root):
        _emit(root, pipeline.start(root))
        return 0
    if state is None:
        _emit(root, {"show": 'No run is active. Start one with /temper:temper "<feature>".', "action": "done"})
        return 0
    _emit(root, flow.next_action(root, state))
    return 0


def _active(root):
    state = store.load_state(root)
    if state is None:
        raise store.Stop("No run is active.", 2)
    return state


def cmd_agent_done(args):
    if len(args) != 1:
        raise store.Stop(USAGE, 2)
    root = repo.find_root()
    if store.load_state(root) is None and pipeline.repairing(root):  # the fix agent of a repair of the pipeline
        print(pipeline.agent_done(root, args[0]))
        return 0
    print(flow.agent_done(root, _active(root), args[0]))
    return 0


def cmd_answer(args):
    if len(args) < 2:
        raise store.Stop(USAGE, 2)
    qid, values = args[0], args[1:]
    root = repo.find_root()
    if qid.startswith("pipeline-") and store.load_state(root) is None:
        if values == ["--stdin"]:  # the project key of the quality gate
            print(pipeline.answer(root, qid, None, sys.stdin.read().strip()))
            store.keep_ask(root, {"action": "answered"})
            return 0
        if len(values) != 1 or not values[0].isdigit():
            raise store.Stop("Give one option number.", 2)
        print(pipeline.answer(root, qid, int(values[0])))
        store.keep_ask(root, {"action": "answered"})
        return 0
    state = _active(root)
    if values == ["--stdin"]:
        flow.answer(root, state, qid, text=sys.stdin.read().rstrip("\n"))
    elif all(v.isdigit() for v in values):
        flow.answer(root, state, qid, numbers=[int(v) for v in values])
    else:
        raise store.Stop("Give an option number, or --stdin with the typed text.", 2)
    store.keep_ask(root, {"action": "answered"})
    print("Temper: the answer to %s is recorded." % qid)
    return 0


def cmd_task(args):
    """For the build agent: run the test command of its task and record it; or name a file that it needs, or
    the reason that it stops, with the reason on standard input."""
    root = repo.find_root()
    if len(args) == 3 and args[0] == "need":
        print(build.cmd_need(root, _active(root), args[1], args[2], sys.stdin.read()))
        return 0
    if len(args) == 2 and args[0] == "stop":
        print(build.cmd_stop(root, _active(root), args[1], sys.stdin.read()))
        return 0
    if len(args) >= 3 and args[0] == "wrong":  # words after the path: the numbers #<n> of the findings it is about
        print(build.cmd_wrong(root, _active(root), args[1], args[2], sys.stdin.read(), args[3:]))
        return 0
    if len(args) != 2 or args[0] not in ("red", "green", "guard"):
        raise store.Stop(USAGE, 2)
    if store.load_state(root) is None and pipeline.repairing(root):  # the proof of a repair of a bot thread
        return pipeline.task(root, args[0], args[1], sys.stdin.read().strip())
    return build.cmd_task(root, _active(root), args[0], args[1])


def cmd_repair(args):
    """For the build agent of a repair of findings: declare if the repair changes the design, with the reason on
    standard input for `changed`."""
    if len(args) != 2 or args[0] != "design":
        raise store.Stop(USAGE, 2)
    root = repo.find_root()
    print(review.cmd_design(root, _active(root), args[1], sys.stdin.read()))
    return 0


def cmd_verify(args):
    """For the verify agent: run its one test of a finding, with the command on standard input, and record it."""
    if len(args) != 3 or args[0] != "run" or not args[1].isdigit():
        raise store.Stop(USAGE, 2)
    root = repo.find_root()
    return verify.cmd_run(root, _active(root), int(args[1]), args[2], sys.stdin.read().strip())


def cmd_acceptance(args):
    """For the acceptance agent: run each acceptance test of the manifest and record it."""
    if args != ["record"]:
        raise store.Stop(USAGE, 2)
    root = repo.find_root()
    print(build.cmd_record(root, _active(root)))
    return 0


def cmd_check(args):
    """For the intent agent: the checks of intent.md, with no write."""
    if args != ["intent"]:
        raise store.Stop(USAGE, 2)
    root = repo.find_root()
    print(flow.intent_self_check(root, _active(root)))
    return 0


def cmd_baseline(args):
    """The separate process of the baseline. The main conversation never runs it."""
    baseline.run_here(repo.find_root())
    return 0


COMMANDS = {"_baseline": cmd_baseline, "start": cmd_start, "next": cmd_next, "agent-done": cmd_agent_done,
            "answer": cmd_answer, "task": cmd_task, "repair": cmd_repair, "acceptance": cmd_acceptance,
            "check": cmd_check, "verify": cmd_verify}


def main(argv):
    _utf8()
    if not argv or argv[0] not in COMMANDS:
        print(USAGE)
        return 2
    try:
        return COMMANDS[argv[0]](argv[1:])
    except store.Stop as stop:
        print(stop.line)
        return stop.code
