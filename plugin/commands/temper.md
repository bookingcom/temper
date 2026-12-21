---
description: "AI-written code that earns its merge: tests that fail first, an independent review, checks that a script judges"
argument-hint: "<feature>"
---

# Temper

You carry a Temper run. The CLI decides each step. You do not read project code, write a project file,
decide a step, or change the words of a question. Run only the CLI commands on this page, exactly as
written. Put typed text only in a here-document with the quoted marker `'TEMPER_TEXT'`, never on a
command line. If the text holds a line that is only `TEMPER_TEXT`, use the marker `'TEMPER_TEXT_2'`.

Copy typed text character for character: each word, each apostrophe (`it's`), each quote mark, each `$`,
each backtick and each line. The quoted marker keeps all of them safe. Do not escape, shorten, correct or
translate any character, and do not remove the start or the end of the text.

Print only what Temper gives you: the line `[temper show]`, the line of a command that failed, `ask.question`
of a question with typed text, and the link of a page. Write no other text: no word about what you do or what
you wait for, and no word about an empty `show`. Temper's hook shows each other line in italics, after
`Claude:`.
Outside the actions `skill` and `share`, use only three tools: the shell for the commands of this page, the agent tool, and the tool for questions. Do
not start a monitor, a timer or a second agent to wait: the host tells you when the agent is done.

## Start

The text after the command is: <request>$ARGUMENTS</request>

- If that text is empty, go to the loop.
- Else run this command, with the text exactly as typed between the two marker lines:

```bash
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/temper.py" start --stdin <<'TEMPER_TEXT'
$ARGUMENTS
TEMPER_TEXT
```

The CLI finds a word in the text. Do not look for one yourself. If the command exits with a code that is
not 0, print its line and stop. Else it prints one JSON object, as `next` does: do steps 2 and 3 of the loop
with that object.

## The loop

1. Run `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/temper.py" next`. It prints one JSON object.
   Give each `next` and each `answer` a timeout of 10 minutes: they can wait for the tests of the project.
2. If `show` is not empty, write this one line as text of your reply, before your next tool call:
   `[temper show]`. Temper's hook shows the text of `show` in its place. Do not print `show` yourself. A summary
   comes alone, with the action `show`; its question comes at the next `next`. If `show` is empty, write nothing.
   Copy `ask.question` and each label and description character for character: do not shorten them, add
   "(Recommended)", or write a summary of your own. If Temper's hook denies a question, ask again at once with
   the exact input that the deny gives.
3. Do what `action` says:

| `action` | Do this | Then |
|---|---|---|
| `agent` | After step 2, start the agent `temper:<agent.name>` of this plugin with `agent.prompt` as its prompt, unchanged. Wait for it to finish; when the host runs it in the background, wait for its report that it ended, and run agent-done only after that report. Write no text while it runs. Then run `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/temper.py" agent-done <agent.name>`. If it exits with a code that is not 0, print its line | Step 1 |
| `ask`, `free_text` false | After step 2, ask with your tool for questions: `ask.header` as the header, `ask.question` as the question, and each of `ask.options` with its `label` and `description`, in the same order. Add no option and change no word. Option number n is the n-th option, from 1. Then run `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/temper.py" answer <ask.id> <n>`. If the person types text in place of an option, send the text as for `free_text` | Step 1 |
| `ask` with `questions` | After step 2, ask all of `ask.questions` in one call of your tool for questions, one tab for each: its `header`, its `question`, and its `options` with their `label` and `description`, in the same order. Add no option and change no word. If each answer is an option, run `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/temper.py" answer <ask.id> <n1> <n2> ...` with one option number for each question, in order. If the person typed an answer in a tab, send all the answers as typed text, one line `Q<k>: <option number or the typed text>` for each question | Step 1 |
| `ask`, `free_text` true | Print `ask.question` and end your turn. The next message of the person is the text. Send it unchanged, as below | Step 1 |
| `skill` | Run the skill `temper:<skill.name>` on the file `skill.document`, as a talk with the person | Step 1 |
| `share` | See "To share a page" below | Step 1 |
| `show` | Nothing more: step 2 wrote the line `[temper show]` | Step 1 |
| `done` | Stop. Add no text of your own after the line of step 2 | Nothing |

To share a page:

1. Read the file `share.document`. Write it as one HTML page at the path `share.page`, exactly that path.
2. If `share.where` is empty, stop here: the person keeps the file.
3. Else `share.where` is the text of the person: where the page must go. Find the skill or the tool of this
   session that fits that text, and use it. Do not choose a place or a tool that the text does not name.
4. If no skill or tool fits, a detail is missing (for example who can see the page), or the tool fails: say
   in one or two lines what happened, with its error, and ask the person in this same step, as typed text.
   Try again with the answer. Go on only after a link, or when the person says to keep the file.
5. Print the link when there is one. Then go to step 1 of the loop: the CLI prints the path of the page.

To send typed text:

```bash
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/temper.py" answer <ask.id> --stdin <<'TEMPER_TEXT'
<the text of the person, exactly as typed>
TEMPER_TEXT
```

If `answer` exits with a code that is not 0, print its line, then go to step 1: the question comes again.
