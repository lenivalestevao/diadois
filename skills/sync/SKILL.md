---
name: sync
description: Find where README.md, ARCHITECTURE.md, TASKS.md and CLAUDE.md no longer match the code and propose minimal fixes. Use after changes, before a release, when docs feel stale, or when the user runs /diadois:sync. Sincroniza a documentação com o código.
argument-hint: "[--since REF] [--check] [--strict]"
disable-model-invocation: true
---

# Dia Dois: sync

Documentation rots. Find where, and fix only that.

Arguments given with the command, if any: $ARGUMENTS

## Options

| Flag | Effect |
|---|---|
| `--since REF` | Look only at changes after this commit, tag or date. Accept it only if it is a plain ref or date; refuse anything with spaces followed by options or shell characters. |
| `--check` | Report drift, change nothing. |
| `--strict` | With the report, end with PASS or FAIL: FAIL when any command or path in the docs is wrong. |

Use the language of the existing documents.

## Steps

1. Read the four documents that exist. If none exist, suggest `/diadois:docs`.
2. Find the changes: `git log` and `git diff --stat` since REF, or since the last commit that touched the documents. Without git, compare the documents with the current files.
3. Check, with evidence:
   - paths mentioned that no longer exist;
   - commands that changed or disappeared from the manifests;
   - dependencies, services or environment variables added or removed;
   - new modules, routes or screens nobody documented;
   - tasks marked done without code, and open tasks that look finished.
4. Show a table: document, stale statement, evidence, proposed new text.
5. Unless `--check`, ask for approval, then edit only the approved lines. Keep the author's wording and structure everywhere else.
6. Say what you could not verify.
