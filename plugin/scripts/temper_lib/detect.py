"""The check commands that a project has, found from its build files; and the coverage of a report file.

Each repository has its own .claude/temper.config.yaml. `init` writes the commands that this module finds, and
the summary of Check and report.md name them when a command is not set. Temper runs only the commands of the
config: a command that this module finds is a proposal, never a command that runs by itself.
"""
import json
import os
import re
import xml.etree.ElementTree as ElementTree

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


def _text_of(root, names):
    return "\n".join(_read(p) for p in _files(root, names))


def _npm_scripts(root):
    try:
        data = json.loads(_read(os.path.join(root, "package.json")) or "{}")
    except ValueError:
        return {}
    scripts = data.get("scripts") if isinstance(data, dict) else None
    return scripts if isinstance(scripts, dict) else {}


def _make_targets(root):
    return set(re.findall(r"^([A-Za-z][\w-]*)\s*:", _read(os.path.join(root, "Makefile")), re.M))


def _maven(root, has):
    if not has("pom.xml"):
        return {}
    poms = _text_of(root, {"pom.xml"})
    out = {}
    if "jacoco-maven-plugin" in poms:
        out["coverage"] = ("mvn -q verify", "the poms have jacoco-maven-plugin; Temper reads "
                           "target/site/jacoco/jacoco.xml after the command")
    for plugin, command in (("maven-checkstyle-plugin", "mvn -q checkstyle:check"),
                            ("spotless-maven-plugin", "mvn -q spotless:check"),
                            ("maven-pmd-plugin", "mvn -q pmd:check")):
        if plugin in poms:
            out["lint"] = (command, "the poms have %s" % plugin)
            break
    for plugin, command in (("dependency-check-maven", "mvn -q org.owasp:dependency-check-maven:check"),
                            ("spotbugs-maven-plugin", "mvn -q spotbugs:check")):
        if plugin in poms:
            out["security"] = (command, "the poms have %s" % plugin)
            break
    return out


def _gradle(root, has):
    if not (has("build.gradle") or has("build.gradle.kts")):
        return {}
    text = _text_of(root, {"build.gradle", "build.gradle.kts"})
    tool = "./gradlew" if has("gradlew") else "gradle"
    out = {}
    if "jacoco" in text:
        out["coverage"] = ("%s jacocoTestReport" % tool, "the Gradle files apply jacoco; Temper reads "
                           "build/reports/jacoco/**/*.xml after the command")
    for word, task in (("spotless", "spotlessCheck"), ("checkstyle", "checkstyleMain"), ("detekt", "detekt"),
                       ("ktlint", "ktlintCheck")):
        if word in text:
            out["lint"] = ("%s %s" % (tool, task), "the Gradle files apply %s" % word)
            break
    if "dependencycheck" in text.lower():
        out["security"] = ("%s dependencyCheckAnalyze" % tool, "the Gradle files apply dependency-check")
    return out


def _npm(root, has):
    if not has("package.json"):
        return {}
    scripts, out = _npm_scripts(root), {}
    for name in ("coverage", "test:coverage", "test:cov"):
        if name in scripts:
            out["coverage"] = ("npm run %s" % name, "package.json has the script %s" % name)
            break
    if "lint" in scripts:
        out["lint"] = ("npm run lint", "package.json has the script lint")
    out["security"] = ("npm audit --audit-level=high", "npm projects have npm audit")
    return out


def _python(root, has):
    if not (has("pyproject.toml") or has("setup.cfg") or has("setup.py") or has("requirements.txt")):
        return {}
    text = "\n".join(_read(os.path.join(root, n)) for n in
                     ("pyproject.toml", "setup.cfg", "requirements.txt", "requirements-dev.txt", "tox.ini"))
    out = {}
    if "pytest-cov" in text or "[tool.coverage" in text:
        out["coverage"] = ("python3 -m pytest -q --cov --cov-report=term", "the project uses pytest-cov")
    if has("ruff.toml") or has(".ruff.toml") or "[tool.ruff" in text or "ruff" in text:
        out["lint"] = ("ruff check .", "the project uses ruff")
    elif has(".flake8") or "flake8" in text:
        out["lint"] = ("python3 -m flake8", "the project uses flake8")
    if "bandit" in text:
        out["security"] = ("bandit -q -r .", "the project uses bandit")
    return out


def _go(root, has):
    if not has("go.mod"):
        return {}
    out = {"coverage": ("go test -cover ./...", "go test prints the coverage of each package"),
           "lint": ("golangci-lint run" if has(".golangci.yml") or has(".golangci.yaml") else "go vet ./...",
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


def suggest(root):
    """{name: (command, why)} for coverage, lint and security: what the build files of the project show. A
    target of the Makefile wins, because the project chose it."""
    has = lambda name: os.path.exists(os.path.join(root, name))  # noqa: E731
    out = {}
    for finder in (_go, _python, _npm, _gradle, _maven):
        found = finder(root, has)
        out.update(found)
    out.update(_make(root))
    return out


def report_hint(root, command):
    """The line of the question about the commands for a test tool whose report Temper does not read by itself."""
    text = command + " " + str(_npm_scripts(root).get("test"))
    flag = [f for t, f in (("vitest", "--reporter=junit --outputFile=<path>"), ("jest", "--json --outputFile=<path>"),
                           ("node --test", "--test-reporter=junit --test-reporter-destination=<path>")) if t in text]
    return None if re.search(r"\bmvn|gradle|pytest|--outputFile|--test-reporter-destination", text) else (
        "Your test tool writes no report that Temper can read. Add %s to it, so that Temper can read the results."
        % flag[0] if flag else "If your test tool writes no report that Temper can read (JUnit XML, or the JSON of "
        "Jest), Temper uses only its exit code.")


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


def report_coverage(root, since):
    """The line coverage in percent of each report file written after `since` (a time), added up; else None."""
    names = dict(REPORTS)
    covered = total = 0
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in (".git", ".temper", "node_modules", ".venv", "venv")]
        for n in files:
            path = os.path.join(folder, n)
            if n not in names:
                continue
            try:
                if os.path.getmtime(path) < since:
                    continue
                found = READERS[names[n]](path)
            except (OSError, ValueError, KeyError, TypeError, ElementTree.ParseError):
                continue
            if found:
                covered, total = covered + found[0], total + found[1]
    return round(100.0 * covered / total, 1) if total else None
