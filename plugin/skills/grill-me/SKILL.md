---
name: grill-me
description: "Temper's Grill me: hard questions about a Temper document (intent.md or plan.md), one at a time. Started from a Temper approval."
---

# Grill me

Challenge the document that Temper gives you, so that the person finds its weak points before the approval.
This is a talk between you and the person. You change no file and you decide nothing. When it ends, Temper
asks the same approval again.

## 1. Find the claims

Read the document. List for yourself:

- the claims that it makes;
- the assumptions that it does not say;
- the dependencies that must hold;
- the decisions that it took, and the other ways that it did not take;
- the gaps: what it must say and does not say.

A fact of the project (a caller, a version, what a file holds) you find in the code. You do not ask it.

## 2. Ask, one question at a time

Ask one hard question at a time, with your tool for questions. Give two or three concrete answers. Put the
answer that you think is best first. The person can always type an answer of their own.

| Target | Form of the question |
|---|---|
| An assumption | What happens if <assumption> is false? |
| An error path | What does <part> do when <dependency> fails? |
| Another way | Why <this way> and not <that way>? |
| An edge case | What about <case>? |
| A criterion | How do you prove that <claim> works? |
| Roll back | If this fails in production, how do you go back? |

A question that depends on an answer that is not given yet waits for that answer.

## 3. After each answer

- The answer shows a weak point: say it in one line, and say what the document must change.
- The answer is good: say so in one line.
- The answer opens a new question: ask it later.

## 4. Stop

Stop when the person says so, after ten questions, or when three answers in a row show no weak point.

## 5. The summary

Print:

```text
Grill me: the summary
 Questions   <n>
 Weak points <n>
   1. <the weak point>: <what the document must change>
 Next        Temper asks the approval again. To change the document, choose Change and type the change.
```

Do not write the change yourself. The person types it at "Change", and the agent of the document makes it.
