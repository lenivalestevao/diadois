---
name: next
description: Do the next task from TASKS.md in an existing project safely - understand the affected code, protect current behavior with a test, change as little as possible, run checks and mark it done. Use when the user runs /diadois:next. Executa a próxima tarefa com segurança.
argument-hint: "[task id] [--dry-run] [--commit]"
disable-model-invocation: true
---

# Dia Dois: next

One task, in code that already works for someone. Do not break it.

Task requested with the command, if any: $ARGUMENTS

## Options

| Flag | Effect |
|---|---|
| `--dry-run` | Do steps 1 to 3, change nothing. |
| `--commit` | After the checks pass, make one commit with the task ID in the message. |

Use the language of TASKS.md.

## Steps

1. **Load** CLAUDE.md, TASKS.md and ARCHITECTURE.md. Without TASKS.md, suggest `/diadois:tasks`.
2. **Pick** the named task, or the first open one whose dependencies are done.
3. **Map the impact:** which files change, who calls them, which tests cover them. State this in a few lines. If the "done when" is vague or the task is too large, stop and propose a split.
4. **Baseline:** run the tests before touching anything and record what already fails.
5. **Protect:** if the behavior you will touch has no test, write one that passes on the current code first. For a bug, write one that fails.
6. **Change** as little as possible, following the project's own style. No unrelated refactors, no new dependencies without asking.
7. **Check:** tests, lint and build. Compare with the baseline. Never weaken or delete a test to get a pass.
8. **Record:** mark `[x]` with a one-line note; add discovered work as new tasks.
9. **Report** what changed, what you verified and what you did not. Do not commit without `--commit` or a request. Never push.

Stop and ask before deleting data, running migrations against a real database, or touching production settings.
