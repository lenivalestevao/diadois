# Templates

Keep the headings. Delete a section that does not apply, never fill it with guesses. Translate headings to the chosen language.

## README.md

```markdown
# <Name>
<One sentence: what it does and for whom.>

## Features
- <feature that exists in the code>

## Stack
<languages, frameworks, database, services>

## Getting started
Requirements: <tools and versions found in the project>
<install, configure and run commands>

## Configuration
| Variable | Purpose | Required |
|---|---|---|

## Tests
<command, or "No automated tests yet.">

## Project structure
<short tree of the folders that matter>

## License
<from the LICENSE file, or "Not specified.">
```

## ARCHITECTURE.md

```markdown
# Architecture

## Overview
<one paragraph>

## Main flow
<mermaid flowchart of the most important path, with real component names>

## Modules
| Module | Responsibility | Key files |
|---|---|---|

## Data
<entities, storage, relationships, with the defining files>

## External services
| Service | Used for | Where |
|---|---|---|

## Decisions visible in the code
- <decision> (evidence: <file>)

## Risks and fragile areas
| Risk | Evidence | Suggested action |
|---|---|---|

## Open questions
- <question>
```

## TASKS.md

Compatible with diazero (`/diazero:next` can run it).

```markdown
# Tasks

## Phase 1: Safety net
- [ ] T1.1 (S) <title>
  - Depends on: none
  - Why: <finding and file>
  - Done when: <something a person can check>

## Phase 2: <name>
```

Order of phases: security problems first, then a safety net (tests for the main flow, CI), then fixes, then improvements. Sizes are S, M or L and are relative guesses, not time promises. Split anything larger than L.

## CLAUDE.md

```markdown
# <Name>
<two lines: what it is>

## Commands
- Install: <command>
- Run: <command>
- Test: <command>
- Lint/build: <command>

## Layout
- <folder>: <what lives there>

## Conventions
- <convention actually followed in the code>

## Careful
- <fragile area, generated file not to edit, migration rule>

## Working rules
- Read ARCHITECTURE.md before structural changes.
- Run the tests before marking a task done.
```

## PROJECT.md (only with --project)

```markdown
# <Name>
## Problem and users
## Features today (Must)
## Not in scope (Won't)
## Constraints
## Assumptions
## Open questions
```
