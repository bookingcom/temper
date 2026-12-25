"""The check commands that a project has, found from its build files; and the coverage of a report file.

Each repository has its own .claude/temper.config.yaml. `init` writes the commands that this module finds, and
the summary of Check and report.md name them when a command is not set. Temper runs only the commands of the
config: a command that this module finds is a proposal, never a command that runs by itself.
"""
import json
import os
import re
import xml.etree.ElementTree as ElementTree

from temper_lib import store

SKIP = {".git", ".temper", "node_modules", "target", "build", "dist", ".venv", "venv", "__pycache__", ".gradle"}
DEPTH = 3  # the module poms and build files of a multi-module project, not the whole tree


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return ""


def _files(root, names, depth=DEPTH):
    """The paths of each file with one of these names, at most depth folders below the root."""
    out = []
    for folder, dirs, files in os.walk(root):
        level = os.path.relpath(folder, root).count(os.sep) + (0 if folder == root else 1)
        dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith(".")] if level < depth else []
        out += [os.path.join(folder, n) for n in files if n in names]
    return sorted(out)


def _tag(element):
    return element.tag.rsplit("}", 1)[-1]  # a pom has a namespace: {http://maven.apache.org/POM/4.0.0}plugin


def maven_plugins(root):
    """The artifactId of each plugin of each pom of the project, read with an XML parser (build/plugins and
    pluginManagement). A pom that does not parse gives none: Temper does not search its text."""
    out = set()
    for path in _files(root, {"pom.xml"}):
        try:
            tree = ElementTree.parse(path).getroot()
        except (OSError, ElementTree.ParseError):
            continue
        for plugin in (e for e in tree.iter() if _tag(e) == "plugin"):
            out.update((c.text or "").strip() for c in plugin if _tag(c) == "artifactId")
    return out


def _npm_scripts(root):
    try:
        data = json.loads(_read(os.path.join(root, "package.json")) or "{}")
    except ValueError:
        return {}
    scripts = data.get("scripts") if isinstance(data, dict) else None
    return scripts if isinstance(scripts, dict) else {}


def _make_targets(root):
    """The targets of the Makefile: a name at the start of a line, then a colon (the form of the file)."""
    return set(re.findall(r"^([A-Za-z][\w-]*)\s*:", _read(os.path.join(root, "Makefile")), re.M))


def _maven(root, has):
    if not has("pom.xml"):
        return {}
    plugins = maven_plugins(root)
    out = {}
    if "jacoco-maven-plugin" in plugins:
        out["coverage"] = ("mvn -q verify", "the poms have the plugin jacoco-maven-plugin; Temper reads "
                           "target/site/jacoco/jacoco.xml after the command")
    for plugin, command in (("maven-checkstyle-plugin", "mvn -q checkstyle:check"),
                            ("spotless-maven-plugin", "mvn -q spotless:check"),
                            ("maven-pmd-plugin", "mvn -q pmd:check")):
        if plugin in plugins:
            out["lint"] = (command, "the poms have the plugin %s" % plugin)
            break
    for plugin, command in (("dependency-check-maven", "mvn -q org.owasp:dependency-check-maven:check"),
                            ("spotbugs-maven-plugin", "mvn -q spotbugs:check")):
        if plugin in plugins:
            out["security"] = (command, "the poms have the plugin %s" % plugin)
            break
    return out


# The tasks of Gradle that Temper knows, by their exact names. Gradle tells its tasks (`gradle tasks --all -q`); the
# separate process of the baseline asks it one time, because a Gradle file is code, not data.
GRADLE_TASKS = (("coverage", "jacocoTestReport", "Temper reads build/reports/jacoco/**/*.xml after the command"),
                ("lint", "spotlessCheck", ""), ("lint", "checkstyleMain", ""), ("lint", "detekt", ""),
                ("lint", "ktlintCheck", ""), ("security", "dependencyCheckAnalyze", ""))


def gradle_tool(root):
    has = lambda name: os.path.exists(os.path.join(root, name))  # noqa: E731
    if not (has("build.gradle") or has("build.gradle.kts")):
        return None
    return "./gradlew" if has("gradlew") else "gradle"


def gradle_task_names(output):
    """The task names of the output of `gradle tasks --all -q`: the first word of a line `<name> - <text>` or a
    line that is only a name (with a project path such as api:detekt). A heading or a rule is not a task."""
    out = set()
    for line in output.splitlines():
        match = re.match(r"^([A-Za-z][\w-]*(?::[A-Za-z][\w-]*)*)(?:\s+-\s.*)?$", line.strip())
        if match and not set(line.strip()) <= set("-"):
            out.add(match.group(1).rsplit(":", 1)[-1])
    return out


def _gradle(root, has, record=None):
    tool = gradle_tool(root)
    if tool is None:
        return {}
    if record is None:
        from temper_lib import baseline  # the separate process of the baseline asked Gradle for its tasks
        record = baseline.load(root) or {}
    tasks = set(record.get("gradle_tasks") or [])
    out = {}
    for name, task, note in GRADLE_TASKS:
        if task in tasks and name not in out:
            out[name] = ("%s %s" % (tool, task), "Gradle has the task %s%s" % (task, "; " + note if note else ""))
    return out


LOCKS = (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("bun.lock", "bun"), ("bun.lockb", "bun"))
EXEC = {"npm": "npx", "pnpm": "pnpm exec", "yarn": "yarn", "bun": "bunx"}  # runs a tool of node_modules
AUDIT = {"npm": "npm audit --audit-level=high", "pnpm": "pnpm audit --audit-level high"}  # yarn: differs by version
TEST_REPORTS = {"vitest": "--reporter=default --reporter=junit --outputFile.junit=.temper/reports/vitest.xml",
                "jest": "--json --outputFile=.temper/reports/jest.json",
                "node": "--test-reporter=spec --test-reporter=junit --test-reporter-destination=stdout "
                        "--test-reporter-destination=.temper/reports/node.xml"}  # node --test


def package_manager(root):
    """The tool of a Node project, from its lockfile: pnpm, yarn or bun, else npm."""
    return next((tool for name, tool in LOCKS if os.path.exists(os.path.join(root, name))), "npm")


def script_command(tool, name):
    """The command that runs the script `name` of package.json with the tool of the project."""
    if tool == "npm":
        return "npm test" if name == "test" else "npm run %s" % name
    return "%s run %s" % (tool, name)


def node_test_command(root):
    """The test command of a Node project, or None with no script test. When the script is one call of Vitest,
    Jest or `node --test`, the command adds the report option of the tool, so Temper reads the result of each test. A script with
    more than one command gets no option: the option would go to its last command. `node --test` with a path or a
    pattern gets none: after a path, node gives the options to the tests, and writes no report."""
    script = _npm_scripts(root).get("test")
    if not isinstance(script, str):
        return None
    tool = package_manager(root)
    command, words = script_command(tool, "test"), _words(script)
    tool_name = words[0] if words and (words[0] != "node" or "--test" in words) else None
    if tool_name == "node" and [w for w in words[1:] if not w.startswith("-")]:
        tool_name = None
    if tool_name in TEST_REPORTS and not re.search(r"[;&|<>`$]", script):
        command += (" -- " if tool == "npm" else " ") + TEST_REPORTS[tool_name]
    return command


def _npm(root, has):
    if not has("package.json"):
        return {}
    scripts, out, tool = _npm_scripts(root), {}, package_manager(root)
    for name in ("coverage", "test:coverage", "test:cov"):
        if name in scripts:
            out["coverage"] = (script_command(tool, name), "package.json has the script %s" % name)
            break
    lint, why = [], []  # the type check of TypeScript joins the lint command: no check of its own
    if "lint" in scripts:
        lint, why = [script_command(tool, "lint")], ["package.json has the script lint"]
    if "typecheck" in scripts:
        lint, why = lint + [script_command(tool, "typecheck")], why + ["the script typecheck"]
    elif has("tsconfig.json"):
        lint, why = lint + ["%s tsc --noEmit" % EXEC[tool]], why + ["tsconfig.json: the type check of TypeScript"]
    if lint:
        out["lint"] = (" && ".join(lint), "; ".join(why))
    if tool in AUDIT:
        out["security"] = (AUDIT[tool], "%s projects have %s audit" % (tool, tool))
    return out


def requirement_names(text):
    """The package names of a requirements file: the name at the start of each line (the form of the file)."""
    return set(m.group(1).lower().replace("_", "-") for m in (
        re.match(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)", line) for line in text.splitlines()
        if not line.lstrip().startswith(("#", "-"))) if m)


def _toml(root, name):
    """The data of a TOML file with the parser of Python 3.11 and later, else None."""
    try:
        import tomllib
    except ImportError:
        return None
    try:
        return tomllib.loads(_read(os.path.join(root, name)))
    except (ValueError, TypeError):
        return {}


def _toml_tables(root, name):
    """The table names of a TOML file: with a parser, each key path that holds a table; with no parser, the lines
    that are only a table header (the form of TOML)."""
    data = _toml(root, name)
    if data is None:
        heads = [m.group(1).replace('"', "") for m in (re.match(r"^\[([\w.\-\"]+)\]\s*$", line.strip())
                                                       for line in _read(os.path.join(root, name)).splitlines()) if m]
        # [a.b.c] also makes the tables a and a.b, as the parser gives them
        return set(".".join(h.split(".")[:n]) for h in heads for n in range(1, len(h.split(".")) + 1))
    out = set()

    def walk(prefix, table):
        for key, value in table.items():
            if isinstance(value, dict):
                out.add(prefix + key)
                walk(prefix + key + ".", value)
    walk("", data)
    return out


def _pyproject_names(root):
    """The package names of the dependencies of pyproject.toml, with a parser (Python 3.11 and later)."""
    data = _toml(root, "pyproject.toml") or {}
    project = data.get("project") if isinstance(data.get("project"), dict) else {}
    lists = [project.get("dependencies") or []] + list((project.get("optional-dependencies") or {}).values()) + \
        list((data.get("dependency-groups") or {}).values())
    return requirement_names("\n".join(str(i) for items in lists if isinstance(items, list) for i in items))


def _cfg_sections(root, name):
    import configparser
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(_read(os.path.join(root, name)))
    except configparser.Error:
        return set()
    return set(parser.sections())


def _python(root, has):
    if not (has("pyproject.toml") or has("setup.cfg") or has("setup.py") or has("requirements.txt")):
        return {}
    names = _pyproject_names(root)
    for n in ("requirements.txt", "requirements-dev.txt", "requirements-test.txt"):
        names |= requirement_names(_read(os.path.join(root, n)))
    tables = _toml_tables(root, "pyproject.toml") if has("pyproject.toml") else set()
    sections = _cfg_sections(root, "setup.cfg") | _cfg_sections(root, "tox.ini")
    out = {}
    if "pytest-cov" in names or "tool.coverage" in tables or {"coverage:run", "coverage:report"} & sections:
        out["coverage"] = ("python3 -m pytest -q --cov --cov-report=xml", "the project uses pytest-cov or has a "
                           "coverage config; Temper reads coverage.xml after the command")
    if has("ruff.toml") or has(".ruff.toml") or "tool.ruff" in tables or "ruff" in names:
        out["lint"] = ("ruff check .", "the project uses ruff")
    elif has(".flake8") or "flake8" in sections or "flake8" in names:
        out["lint"] = ("python3 -m flake8", "the project uses flake8")
    if "bandit" in names or has(".bandit") or "tool.bandit" in tables:
        out["security"] = ("bandit -q -r .", "the project uses bandit")
    return out


def _go(root, has):
    if not has("go.mod"):
        return {}
    out = {"lint": ("golangci-lint run" if has(".golangci.yml") or has(".golangci.yaml") else "go vet ./...",
                    "the project has a golangci-lint config" if has(".golangci.yml") or has(".golangci.yaml")
                    else "go vet is part of Go")}
    out["security"] = ("govulncheck ./...", "govulncheck is the Go vulnerability check")
    return out


def _make(root):
    targets, out = _make_targets(root), {}
    for name in ("coverage", "lint", "security"):
        if name in targets:
            out[name] = ("make %s" % name, "the Makefile has the target %s" % name)
    return out


def suggest(root, record=None):
    """{name: (command, why)} for coverage, lint and security: what the build files of the project show, read as
    data (XML, JSON, TOML, the task names of Gradle), never searched as text. A target of the Makefile wins, because
    the project chose it. record: the baseline record, with the task names of Gradle."""
    has = lambda name: os.path.exists(os.path.join(root, name))  # noqa: E731
    out = {}
    for finder in (_go, _python, _npm, _maven):
        out.update(finder(root, has))
    out.update(_gradle(root, has, record))
    out.update(_make(root))
    return out


REPORT_TOOLS = {"mvn", "mvnw", "gradle", "gradlew", "pytest"}  # the tools whose reports Temper reads by itself
REPORT_FLAGS = ("--outputFile", "--test-reporter-destination")
HINTS = (("vitest", "--reporter=junit --outputFile=<path>"), ("jest", "--json --outputFile=<path>"),
         ("node", "--test-reporter=junit --test-reporter-destination=<path>"))


def _words(command):
    import shlex
    try:
        return [w if w.startswith("-") else os.path.basename(w) for w in shlex.split(command or "")]
    except ValueError:
        return []


def report_hint(root, command):
    """The line of the question about the commands for a test tool whose report Temper does not read by itself. The
    words of the command and of the npm script test are compared with exact tool names, never searched."""
    words = _words(command) + _words(_npm_scripts(root).get("test") if isinstance(_npm_scripts(root).get("test"),
                                                                                 str) else "")
    if REPORT_TOOLS & set(words) or any(w.startswith(REPORT_FLAGS) for w in words):
        return None
    flag = [f for t, f in HINTS if t in words and (t != "node" or "--test" in words)]
    return ("Your test tool writes no report that Temper can read. Add %s to it, so that Temper can read the "
            "results." % flag[0] if flag else "If your test tool writes no report that Temper can read (JUnit XML, "
            "or the JSON of Jest), Temper uses only its exit code.")


def how_to_set(root, names):
    """The lines that tell the person how to set each command that is not set, with a proposal when there is one."""
    from temper_lib import baseline  # the baseline reads the coverage of a report file here
    found = suggest(root)
    failed = dict((n, code) for n, _, code in baseline.found_failed(baseline.load(root)))
    lines = ["Temper did not run %s: .claude/temper.config.yaml has no such command under check.commands, so "
             "the result is not measured." % ", ".join(names),
             "To set it, add the lines below to .claude/temper.config.yaml (each repository has its own file), "
             "then start the next run:",
             "  check.commands:"]
    for name in names:
        if name in failed and name in found:
            lines.append("    %s: %s   # %s; it %s before any change, so Temper did not run it: repair the cause, "
                         "or set another command" % (name, found[name][0], found[name][1], "failed (exit %s)" % failed[
                             name] if failed[name] is not None else "did not end in %d s" % baseline.FOUND_LIMIT))
        elif name in found:
            lines.append("    %s: %s   # %s" % (name, found[name][0], found[name][1]))
        else:
            lines.append("    %s: <the %s command of your project>" % (name, name))
    return lines


def config_lines(root, test_command):
    """The lines of check.commands for a new config: each command found, and a comment for each other."""
    found = suggest(root)
    lines = ["check.commands:"]
    if test_command:
        lines.append("  test: %s" % test_command)
    for name in ("coverage", "lint", "security"):
        if name in found:
            lines.append("  %s: %s   # found: %s" % (name, found[name][0], found[name][1]))
        else:
            lines.append("#  %s: <the %s command of your project>   # not found in the build files" % (name, name))
    return lines


# The coverage of a report file

REPORTS = (("jacoco.xml", "jacoco"), ("coverage.xml", "cobertura"), ("cobertura.xml", "cobertura"),
           ("lcov.info", "lcov"), ("coverage-summary.json", "istanbul"))


def _jacoco(path):
    tree = ElementTree.parse(path).getroot()
    for counter in tree.findall("counter"):
        if counter.get("type") == "LINE":
            covered, missed = int(counter.get("covered")), int(counter.get("missed"))
            return (covered, covered + missed)
    return None


def _cobertura(path):
    tree = ElementTree.parse(path).getroot()
    if tree.get("lines-valid") is not None:
        return (int(float(tree.get("lines-covered"))), int(float(tree.get("lines-valid"))))
    if tree.get("line-rate") is not None:
        return (float(tree.get("line-rate")) * 1000, 1000)
    return None


def _lcov(path):
    found = hit = 0
    for line in _read(path).splitlines():
        if line.startswith("LF:"):
            found += int(line[3:])
        elif line.startswith("LH:"):
            hit += int(line[3:])
    return (hit, found) if found else None


def _istanbul(path):
    lines = json.loads(_read(path)).get("total", {}).get("lines", {})
    return (lines["covered"], lines["total"]) if lines.get("total") else None


READERS = {"jacoco": _jacoco, "cobertura": _cobertura, "lcov": _lcov, "istanbul": _istanbul}


def coverage_files(root):
    """The path of each coverage report file in the project, in one order."""
    names, found = dict(REPORTS), []
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in (".git", ".temper", "node_modules", ".venv", "venv"))
        found += [os.path.join(folder, n) for n in sorted(files) if n in names]
    return found


def coverage_stamps(root):
    """The stamps of the coverage report files before a command (store.stamps), for report_coverage."""
    return store.stamps(coverage_files(root))


def report_coverage(root, before):
    """The line coverage in percent of each report file that a command wrote or changed, added up; else None.
    before: the stamps of coverage_stamps before the command. A file with the same stamp is from an earlier run."""
    names, now = dict(REPORTS), coverage_stamps(root)
    covered = total = 0
    for path in coverage_files(root):
        if path not in now or before.get(path) == now[path]:
            continue
        try:
            found = READERS[names[os.path.basename(path)]](path)
        except (OSError, ValueError, KeyError, TypeError, ElementTree.ParseError):
            continue
        if found:
            covered, total = covered + found[0], total + found[1]
    return round(100.0 * covered / total, 1) if total else None
