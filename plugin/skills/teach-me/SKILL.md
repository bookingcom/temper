---
name: teach-me
description: "Temper's Teach me: a walk through a Temper document or the finished change, until the person understands it. Started from a Temper approval."
---

# Teach me

Make sure that the person understands what Temper gives them: why the problem exists, how the document or
the change solves it, and what it changes. This is a talk between you and the person. You change no file and
you decide nothing. When it ends, Temper asks the same approval again.

## What to teach

| The approval | What you teach from |
|---|---|
| Approval 1 | `intent.md`: the problem, the criteria, what is not in scope |
| Approval 2 | `plan.md`: the groups, the order, the decisions, the risks |
| Approval 3 | the commits of the run (`git log` and `git diff` from the base commit), and `report.md` |

Three parts, with most time on the first:

1. **The problem (why).** What the problem is, why it exists, and the ways that the document considered.
2. **The solution (what and how).** What it does, why this way, and the edge cases.
3. **The context (impact).** Why it matters, and what it changes for other parts and other people.

## How

1. **Ask first.** Ask the person to say in their own words what this stage does and why. Options: "I will
   explain" / "Just teach me" / "Explain it simply first".
2. **Fill the gaps.** Teach one idea at a time, from where their words stopped. Show the real lines of the
   document or the code when that helps. Connect each "what" to a "why".
3. **Check.** After each idea, ask one question with three or four answers. Do not show the correct answer in
   the question. Do not put the correct answer always in the same place. Add the option "Explain again".
   After the answer, say if it was correct and why.
4. **Go on or stop.** After each idea, ask: "Keep teaching" / "A harder question" / "Done for now".

An idea counts as understood only after a correct answer or a correct restatement, not after you explained it.

## The summary

Print:

```text
Teach me: the summary
 Ideas taught   <n>
 Understood     <n> of <m>
 Still open     <the ideas that are not understood>
 Next           Temper asks the approval again.
```
