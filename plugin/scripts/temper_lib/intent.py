"""intent.md: its sections, its checks and its open questions."""
import re

from temper_lib import config, repo

SECTIONS = ("Summary", "Request", "Problem", "Users", "What exists today", "Entry points", "Acceptance criteria", "Scope", "Constraints",
            "Assumptions", "Open questions", "Decisions", "Other repositories", "Complexity")
ROW_SECTIONS = "each section exists"
ROW_CRITERIA = "each criterion has an id and a validation"
ROW_WHY = "each criterion has a Why"
ROW_USERS = "each user has a chain"
ROW_QUESTIONS = "no blocking question is left"
ROW_RULES = "each project rule has its form and its source"
ROWS = (ROW_SECTIONS, ROW_CRITERIA, ROW_WHY, ROW_USERS, ROW_QUESTIONS, ROW_RULES)
# The optional section Project rules: each rule of the project instructions that the config of Temper does not
# have, one fixed line each, with its source (the owner, 2026-12-16: the project instructions win).
RULES = "Project rules"
RULE_BRANCH = re.compile(r"^- Branch: `([^`]+)` \(source: ([^():\s]+):(\d+)\)$")
RULE_COMMAND = re.compile(r"^- Command (test|coverage|lint|security): `([^`]+)` \(source: ([^():\s]+):(\d+)\)$")
CRITERION = re.compile(r"^- (AC-\d+)\b")
OPTIONAL = ("Other repositories", "Business Outcome", "Source Traceability", "Decision records")
NEW_RECORD = re.compile(r"^[-*]\s+New decision record:\s*(\S.*)$", re.I)
SUMMARY = ("What:", "Who:", "Why:", "How:", "Done when:")
DEFERRED_LINES = ("Why the work can go on:", "Needed by:")
# Needed by of a deferred question is a closed tag. Nothing before Build is a value: such a question is a blocking
# question (a real run, 2026-12-14: "Needed by: before the intent is accepted" passed the row of the questions).
NEEDED = ("build", "review", "merge", "after merge")
NEEDED_TAG = re.compile(r"^Needed by:\s*\[(%s)\](?:\s|$)" % "|".join(NEEDED))
# A line of the section Decision records: a record by its path with a closed tag, a new record, or None apply. The
# tag says what the change does to the record; Temper never reads it from the words of the line (a real run,
# 2026-12-15: "is kept ... with no schema change" counted as a change because of the word "change").
RECORD_TAGS = ("obeys", "changes", "supersedes")
RECORD_LINE = re.compile(r"^`([^`]+\.md)`\s+\[(%s)\]:\s*\S" % "|".join(RECORD_TAGS))
NONE_APPLY = re.compile(r"^None apply:\s*\S")
RECORD_FORM = ("- `<path>` [obeys|changes|supersedes]: <how>, - New decision record: <title>, or None apply: "
               "<reason>.")
LEVELS = ("unit test", "integration test", "end-to-end test", "by hand")
VALIDATION = re.compile(r"\[(unit test|integration test|end-to-end test|by hand)\]", re.I)
NO_TEST = re.compile(r"No test because:\s*(.*)$", re.I)
# How a criterion is proved (0.2.0 FB): a closed value on the nested line `  - Proved by: <value>`. Only a test of
# "reading the file" may read the text of a source file (a real run: tests read a workflow file with a regex, and a
# correct build failed them). A run that starts with 0.2.0 FB needs the value (state proof_required); an intent of an
# earlier run stays valid without it. An unknown value always fails.
PROOFS = ("running it", "running it with fakes", "reading the file", "by hand")
PROVED_BY = re.compile(r"^Proved by:\s*(.*?)\.?\s*$", re.I)
PROOF_FORM = "`  - Proved by: <%s>`" % " | ".join(PROOFS)
# The form of an example of a criterion: an input, an arrow, the expected value, and its source. Temper checks the
# form only; the intent agent decides which criterion needs one (a real run, 2026-12-15: an acceptance test guessed
# an amount of 100.00 where the rule of the code gives 80.00).
EXAMPLE = "Example:"
EXAMPLE_FORM = re.compile(r"^Example:\s*\S.*\s(->|\u2192)\s+\S.*\(source:\s*[^)]*\S[^)]*\)\s*$")
MAX_QUESTIONS = 4


def terminal_short(text, most=80):
    words = " ".join(text.split())
    return words if len(words) <= most else words[:most].rsplit(" ", 1)[0] + "\u2026"


def _spans(text):
    """{heading: (first line, end line)} for each level 2 heading, as line numbers of text.splitlines()."""
    lines = text.splitlines()
    heads = [(i, line[3:].strip()) for i, line in enumerate(lines) if line.startswith("## ")]
    spans = {}
    for n, (i, name) in enumerate(heads):
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        spans.setdefault(name, (i + 1, end))
    return spans


def section(text, name):
    span = _spans(text).get(name)
    if span is None:
        return None
    return text.splitlines()[span[0]:span[1]]


def missing_sections(text):
    spans = _spans(text)
    return [s for s in SECTIONS if s not in spans and s not in OPTIONAL]


def _items(lines):
    """Top-level list items: (first line, [nested lines])."""
    items = []
    for line in lines or []:
        if line.startswith("- "):
            items.append([line[2:].strip(), []])
        elif line.startswith((" ", "\t")) and line.strip() and items:
            items[-1][1].append(line.strip())
    return items


def in_scope(text):
    """The text of the item `- In scope: ...` of the section Scope, with its nested lines; None with no text."""
    for head, nested in _items(section(text, "Scope")):
        match = re.match(r"^In scope\s*:\s*(.*)$", head, re.I)
        if match:
            words = " ".join([match.group(1)] + nested).strip()
            return words if words and not words.startswith("<") else None
    return None


def _validation(lines):
    """(level, reason): the tag `[unit test]` ... `[by hand]` of the first line, and for `[by hand]` the text of
    the line `No test because: ...`. (None, "") when there is no tag."""
    found = VALIDATION.search(lines[0])
    reason = ""
    for line in lines:
        match = NO_TEST.search(line)
        if match:
            reason = re.split(r"\s+Why:", match.group(1))[0].strip().rstrip(".")
    return (found.group(1).lower() if found else None), reason


def criteria(text):
    """[(id, validation, reason)] for each item of Acceptance criteria; the id or the validation is None when
    it has none; the reason is why a `by hand` criterion has no test."""
    out = []
    for head, nested in _items(section(text, "Acceptance criteria")):
        match = CRITERION.match("- " + head)
        level, reason = _validation([head] + nested)
        out.append((match.group(1) if match else None, level, reason))
    return out


def proofs(text):
    """{id: the value of its line Proved by (lower case), or None}, for each criterion with an id."""
    out = {}
    for head, nested in _items(section(text, "Acceptance criteria")):
        match = CRITERION.match("- " + head)
        if not match:
            continue
        values = [PROVED_BY.match(line[2:].strip() if line.startswith("- ") else line) for line in nested]
        out[match.group(1)] = next((m.group(1).strip().lower() for m in values if m), None)
    return out


def criterion_words(text):
    """[(id, validation, the words, required, reason)]: the words with no id, no [required] or [optional], no
    source mark and no Why or Validation part."""
    out = []
    for (ident, validation, reason), (head, _) in zip(criteria(text),
                                                      _items(section(text, "Acceptance criteria"))):
        optional = "[optional]" in head
        words = re.sub(r"^AC-\d+\s*((\[[^\]]*\])\s*)*[:.]?\s*", "", head)
        words = re.split(r"\s+(?:Why|No test because):", words)[0].strip()
        words = re.sub(r"\s*\((?:source|proposed)[^)]*\)", "", words).strip().rstrip(".")
        out.append((ident, validation, words, not optional, reason))
    return out


def _questions(text):
    """Each item of Open questions: its text, its ready answers (or its lines), and if it is deferred. An item
    `- Q1: ...` of an older intent is a blocking question."""
    out = []
    for head, nested in _items(section(text, "Open questions")):
        deferred = bool(re.match(r"^Deferred\s*:", head, re.I))
        question = re.sub(r"^(?:Q\d+|Blocking|Deferred)\s*[:.]\s*", "", head, flags=re.I)
        answers = [n[2:].strip() for n in nested if n.startswith("- ")]
        out.append({"question": question, "answers": answers, "deferred": deferred})
    return out


def decisions(text):
    """The items of the section Decisions: (the line, its nested lines)."""
    return [(h, n) for h, n in _items(section(text, "Decisions")) if h.rstrip(".").lower() != "none"]


def open_questions(text):
    """The blocking questions: the CLI asks them."""
    return [q for q in _questions(text) if not q["deferred"]]


def deferred(text):
    """The deferred questions: they stay in the intent, and nobody is asked."""
    return [q for q in _questions(text) if q["deferred"]]


ENTRY = re.compile(r"^(.*)\s+in\s+`?([^`\s()]+)`?\s*(?:\((new|existing)\b[^()]*(?:\([^()]*\)[^()]*)*\))?\s*$", re.I)


def entry_points(text):
    """[(name, file, new)] for each item of Entry points `- <name> in <file> (new | existing)`; an item
    with no file gives (the item, None, False)."""
    out = []
    for head, _ in _items(section(text, "Entry points")):
        match = ENTRY.match(head)
        if match:
            out.append((match.group(1).strip().strip("`").strip(), match.group(2), (match.group(3) or "").lower() == "new"))
        else:
            out.append((head, None, False))
    return out


def project_rules(text):
    """(rules, reasons) of the section Project rules: {"branch": {form, source}, "commands": {name: {command,
    source}}}, each source as `<file>:<line>`. A line of another form is a reason; None. is no rule."""
    rules, reasons = {"branch": None, "commands": {}}, []
    for raw in section(text, RULES) or []:
        line = raw.strip()
        if not line or line.rstrip(".").lower() == "none":
            continue
        branch, command = RULE_BRANCH.match(line), RULE_COMMAND.match(line)
        if branch and not rules["branch"]:
            problem = config.form_problem(branch.group(1))
            if problem:
                reasons.append("Project rules: %s" % problem)
            rules["branch"] = {"form": branch.group(1), "source": "%s:%s" % branch.group(2, 3)}
        elif command and command.group(1) not in rules["commands"]:
            rules["commands"][command.group(1)] = {"command": command.group(2),
                                                   "source": "%s:%s" % command.group(3, 4)}
        elif branch or command:
            reasons.append("Project rules has two lines for the %s" % ("branch" if branch else "command %s"
                                                                       % command.group(1)))
        else:
            reasons.append("the line \"%s\" of Project rules is not in a form of Temper: ``- Branch: `<form with "
                           "{user} {key} {slug}>` (source: <file>:<line>)`` or ``- Command <test|coverage|lint|"
                           "security>: `<command>` (source: <file>:<line>)``" % terminal_short(line))
    return rules, reasons


def problems(text, proof_required=False):
    """The failed rows that send the document back to its agent: [(row, reason)]."""
    out = [(ROW_RULES, reason) for reason in project_rules(text)[1]]
    missing = missing_sections(text)
    if missing:
        out.append((ROW_SECTIONS, "intent.md has no section: %s" % ", ".join(missing)))
    summary = [line.strip().lstrip("-* ").strip() for line in section(text, "Summary") or []]
    if "Summary" not in missing:
        for item in SUMMARY:
            if not any(line.startswith(item) and line[len(item):].strip() for line in summary):
                out.append((ROW_SECTIONS, "the section Summary has no item - %s" % item))
    if "Entry points" not in missing:
        points = entry_points(text)
        if not points:
            out.append((ROW_SECTIONS, "the section Entry points has no item: `- <name> in <file> (new | existing)`"))
        for name, path, _ in points:
            if path is None:
                out.append((ROW_SECTIONS, "the entry point \"%s\" has no file: `- <name> in <file> (new | existing)`"
                            % name))
    request = " ".join(section(text, "Request") or [])
    if (repo.URL.search(request) or repo.KEY.search(request)) and "Source Traceability" not in _spans(text):
        out.append((ROW_SECTIONS, "the request names a ticket or a document, so intent.md needs the section "
                                  "Source Traceability"))
    elif None in complexity(text):
        out.append((ROW_SECTIONS, "the section Complexity needs `- Level: simple` or `- Level: not simple`, "
                                  "then `- Why: <the facts>`"))
    found = criteria(text)
    if not found:
        out.append((ROW_CRITERIA, "Acceptance criteria has no criterion"))
    for ident, validation, reason in found:
        if ident is None:
            out.append((ROW_CRITERIA, "a criterion has no id (AC-01, AC-02 ...)"))
        elif validation is None:
            out.append((ROW_CRITERIA, "%s has no validation tag after [required] or [optional]: [unit test], "
                                      "[integration test], [end-to-end test] or [by hand]" % ident))
        elif validation == "by hand" and not reason:
            out.append((ROW_CRITERIA, "%s is [by hand], with no line \"No test because: <the reason>\"" % ident))
    for ident, validation, _ in found:
        value = proofs(text).get(ident) if ident else None
        if ident is None:
            continue
        if value is None:
            if proof_required:
                out.append((ROW_CRITERIA, "%s has no line %s" % (ident, PROOF_FORM)))
        elif value not in PROOFS:
            out.append((ROW_CRITERIA, "%s has the value \"%s\" after Proved by; the values are %s"
                        % (ident, value, ", ".join(PROOFS))))
        elif (validation == "by hand") != (value == "by hand") and validation:
            out.append((ROW_CRITERIA, "%s is [by hand], so its line is `  - Proved by: by hand`" % ident
                        if validation == "by hand" else "%s is [%s], so it is proved by a test, not by hand"
                        % (ident, validation)))
    for (ident, _, _), (head, nested) in zip(found, _items(section(text, "Acceptance criteria"))):
        if ident and "[required]" in head and re.search(r"\((?:source:\s*)?proposed\)", head):
            out.append((ROW_CRITERIA, "%s is (proposed), so it is [optional], not [required]" % ident))
        if ident and not re.search(r"Why:\s*\S", " ".join([head] + nested)):
            out.append((ROW_WHY, "%s has no line `  - Why: <the outcome or the risk>`" % ident))
        for line in nested:
            item = line[2:].strip() if line.startswith("- ") else line
            if ident and item.startswith(EXAMPLE) and not EXAMPLE_FORM.match(item):
                out.append((ROW_CRITERIA, "%s has an example that is not in the form `  - Example: <the input> -> "
                                          "<the expected value> (source: <the file, the rule or the ticket>)`: %s"
                            % (ident, item)))
    for head, _ in _items(section(text, "Users")):
        if "->" not in head and "\u2192" not in head:
            out.append((ROW_USERS, "the user \"%s\" has no chain: <who> -> <what they do> -> <what happens next>"
                        % head))
    if len(open_questions(text)) > MAX_QUESTIONS:
        out.append((ROW_QUESTIONS, "intent.md has %d blocking questions; at most %d are allowed"
                    % (len(open_questions(text)), MAX_QUESTIONS)))
    for q in deferred(text):
        for line in DEFERRED_LINES:
            if not any(a.startswith(line) and a[len(line):].strip() for a in q["answers"]):
                out.append((ROW_QUESTIONS, "the deferred question \"%s\" has no line `%s`" % (q["question"], line)))
        if any(a.startswith("Needed by:") and not NEEDED_TAG.match(a) for a in q["answers"]):
            out.append((ROW_QUESTIONS, "the deferred question \"%s\" needs `Needed by: [%s]`. A question that is "
                        "needed before Build is a blocking question: write it as `- Blocking:` with two or three "
                        "ready answers" % (q["question"], "|".join(NEEDED))))
    for q in open_questions(text):
        if not q["question"].rstrip().endswith("?"):  # notes of the agent go in a line `  Context: ...`
            out.append((ROW_QUESTIONS, "the blocking question \"%s\" does not end with \"?\": write only the "
                        "question on its line, and your notes on a nested line `  Context: <notes>`"
                        % terminal_short(q["question"])))
        if not 2 <= len(q["answers"]) <= 3:
            out.append((ROW_QUESTIONS, "the open question \"%s\" has %d ready answers, not two or three"
                        % (q["question"], len(q["answers"]))))
    return out


def needed_by(question):
    """The tag of the line Needed by of a deferred question, or None."""
    found = [NEEDED_TAG.match(a) for a in question["answers"]]
    return next((m.group(1) for m in found if m), None)


def record_tags(text, name="Decision records"):
    """{path: tag} of the lines ``- `<path>` [obeys|changes|supersedes]: <how>`` of the section, in order."""
    out = {}
    for head, _ in _items(section(text, name)):
        match = RECORD_LINE.match(head)
        if match and match.group(1) not in out:
            out[match.group(1)] = match.group(2)
    return out


def record_form_problems(text, name="Decision records", doc="intent.md"):
    """Each line of the section that is not in the form of RECORD_FORM: a line with no tag or another tag."""
    out = []
    for line in section(text, name) or []:
        plain = line.strip()
        if not plain or line.startswith((" ", "\t")):
            continue
        item = plain[2:].strip() if plain.startswith("- ") else None
        if item is not None and (RECORD_LINE.match(item) or NEW_RECORD.match(plain)) or NONE_APPLY.match(plain):
            continue
        out.append("the line \"%s\" of the section %s of %s is not in the form %s" % (plain, name, doc,
                                                                                     RECORD_FORM))
    return out


def named_records(text):
    """The records that the section Decision records names by their path, in order."""
    return list(record_tags(text))


def records_changed(text):
    """The records that the change changes or supersedes: their tag says so."""
    return [p for p, tag in record_tags(text).items() if tag in ("changes", "supersedes")]


LITE_CRITERIA = 8  # more criteria than this is too much work for one build agent with no plan


def lite_blockers(text):
    """Why Temper does not offer lite for a simple intent: a new decision record is a new rule that needs a design,
    and many criteria are too much for one agent with no plan (a real run, 2026-12-10: 11 criteria and a new
    record in lite gave 6 findings in the first review)."""
    out = []
    if new_records(text):
        out.append("the intent adds a decision record")
    count = len([c for c in criteria(text) if c[0]])
    if count > LITE_CRITERIA:
        out.append("it has %d criteria, more than %d" % (count, LITE_CRITERIA))
    return out


def new_records(text):
    """The titles of the lines `- New decision record: <title>` of the section Decision records."""
    return [m.group(1).strip() for m in (NEW_RECORD.match(line.strip()) for line in section(text, "Decision records")
                                        or []) if m]


def record_problems(text, records):
    """The failed rows about the decision records of the project: the section is there when the project has
    records, and each path that it names is a record of the project."""
    form = [(ROW_SECTIONS, reason) for reason in record_form_problems(text)]
    if not records:
        return form
    if section(text, "Decision records") is None:
        return [(ROW_SECTIONS, "the project has decision records (%s ...), so intent.md needs the section Decision "
                               "records: each record that touches the change, by its path, or `None apply: "
                               "<reason>.`" % records[0])]
    body = " ".join(section(text, "Decision records") or []).strip()
    if not body:
        return [(ROW_SECTIONS, "the section Decision records is empty: name each record that touches the change, "
                               "or write `None apply: <reason>.`")]
    return form + [(ROW_SECTIONS, "the section Decision records names %s, which is not a decision record of the "
                                  "project" % p) for p in named_records(text) if p not in records]


def rows(text, proof_required=False):
    """The five check rows of Intent: [(result, row)]."""
    failed = {row for row, _ in problems(text, proof_required)}
    if open_questions(text):
        failed.add(ROW_QUESTIONS)
    return [("fail" if row in failed else "pass", row) for row in ROWS]


def decide(text, index, answer, date, who=None):
    """Move the open question number index (from 0), with its answer, from Open questions to Decisions."""
    lines = text.splitlines()
    first, end = _spans(text)["Open questions"]
    starts = [i for i in range(first, end) if lines[i].startswith("- ")
              and not re.match(r"^- Deferred\s*:", lines[i], re.I)]
    begin = starts[index]
    stop = begin + 1
    while stop < end and lines[stop].startswith((" ", "\t")) and lines[stop].strip():
        stop += 1
    question = open_questions(text)[index]["question"]
    del lines[begin:stop]
    first, end = first, end - (stop - begin)
    if not any(lines[i].startswith("- ") for i in range(first, end)):
        body = [i for i in range(first, end) if lines[i].strip()]
        for i in reversed(body):
            del lines[i]
        lines.insert(first, "None.")
    text = "\n".join(lines) + "\n"
    lines = text.splitlines()
    first, end = _spans(text)["Decisions"]
    for i in range(first, end):
        if lines[i].strip().rstrip(".").lower() == "none":
            del lines[i]
            end -= 1
            break
    last = max([i for i in range(first, end) if lines[i].strip()] or [first - 1])
    lines.insert(last + 1, "- %s -> %s (%s, %s)" % (question, " ".join(answer.split()), who or "the person", date))
    return "\n".join(lines) + "\n"


def complexity(text):
    """(simple or not simple, the reason after `Why:`); None for a part that is missing."""
    word, why = None, None
    for line in section(text, "Complexity") or []:
        plain = line.strip().lstrip("-* ").strip()
        if not plain:
            continue
        if plain.lower().startswith("why:"):
            why = plain[4:].strip() or None
            continue
        if plain.lower().startswith("level:"):
            plain = plain[6:].strip()
        plain = plain.strip("*`").strip().lower().rstrip(".")
        if word is None and plain in ("simple", "not simple"):
            word = plain
    return word, why


def without_section(text, name):
    """The text with the section name (its heading and its lines) removed."""
    span = _spans(text).get(name)
    if span is None:
        return text
    lines = text.splitlines()
    del lines[span[0] - 1:span[1]]
    return "\n".join(lines).rstrip("\n") + "\n"


def set_header(text, author, created, request):
    """The header of list items that the CLI writes: Request, Created (kept once it is there), Author, Ticket
    (the first ticket key of the request, or none), Status."""
    lines = text.splitlines()
    first = next((i for i, line in enumerate(lines) if line.startswith("# ")), -1) + 1
    end = next((i for i in range(first, len(lines)) if lines[i].startswith("## ")), len(lines))
    old = {}
    for line in lines[first:end]:
        match = re.match(r"^- ([A-Za-z]+):\s*(.*)$", line)
        if match:
            old[match.group(1).lower()] = match.group(2).strip()
    key = repo.KEY.search(request)  # the one form of a ticket key
    head = ["- Request: %s" % old.get("request", request.splitlines()[0] if request.strip() else ""),
            "- Created: %s" % (old["created"] if re.match(r"^\d{4}-\d\d-\d\d$", old.get("created", "")) else created),
            "- Author: %s" % (author or old.get("author") or "unknown")]
    if key:
        head.append("- Ticket: %s" % key.group(0))
    head.append("- Status: %s" % (old.get("status") or "draft"))
    return "\n".join(lines[:first] + [""] + head + [""] + lines[end:]).rstrip("\n") + "\n"


def set_status(text, status):
    return re.sub(r"^- Status: .*$", "- Status: %s" % status, text, count=1, flags=re.M)
