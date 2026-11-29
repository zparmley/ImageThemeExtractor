# Build Log Guidelines

This document defines the rules and format for `BuildLog.md`, the build log for
the project Minear.

## Purpose and Scope

`BuildLog.md` contains an entry for every session spent planning and building
Minear. Each entry is titled by its date and session index, and records the
details of that session using the standard format below.

The metric to optimize when deciding what to include is `future utility`. Include
information only if it will be useful in future build sessions.

Sessions primarily consist of one human working with one coding agent to
accomplish specific goals related to Minear. Coding agents will largely author
and read `BuildLog.md`, with occasional human review. Structure and write every
entry for that audience.

`BuildLog.md` is **episodic memory** (the historical record of how Minear
evolved), not the sole source of truth for current documentation. Durable
architectural decisions, specifications, and recurring constraints should
graduate into living documentation (`README.md`, design docs, ADRs) or code
comments.

## File Structure and Mutability

- **Chronological order**: Always append new entries to the bottom of
  `BuildLog.md`.
- **Append-only entries**: Session entries are immutable once recorded. Do not
  edit past entries to revise decisions, close questions, or fix earlier
  assumptions. Record corrections, superseding decisions, and resolutions in the
  current session's entry.
- **Optional `## Current State` block**: A concise, mutable `## Current State`
  section may live at the top of `BuildLog.md` (above the first session entry)
  to track active `Open Questions`, current `Next Steps`, and links to living
  docs. Only `## Current State` may be edited in place.
- **Archiving**: When `BuildLog.md` becomes too large to scan efficiently (for
  example, after 30–50 sessions or a major milestone), move older entries to an
  archive file such as `docs/archive/BuildLog-YYYY-QN.md` after graduating any
  durable decisions and findings to living docs.

## Language

Write every entry in plain English. Avoid ambiguity and use terminology
consistently with previous entries.

Use `ASD-STE100 Simplified Technical English (STE)` as a practical guide (strict
dictionary conformance is not required):

- Write short, direct sentences in active voice.
- Use one consistent term per concept across all entries.
- Prefer concrete nouns over vague pronouns (write "the CLI" or "the API", not
  "it" or "this").
- Wrap file paths, symbols, commands, and identifiers in backticks so entries
  are easy to search and grep.

## Entry Format

- **Heading hierarchy**: Session entries use `##` (H2). Standard sections use
  `###` (H3). Any subheadings inside `Additional Details` must start at `####`
  (H4).
- **Session identifier**: `{YYYY-MM-DD}.{session}` where `{session}` is
  0-indexed and resets to `0` each calendar day (`2026-11-25.0`,
  `2026-11-25.1`, then `2026-11-26.0`). Check the last entry in `BuildLog.md` to
  determine the next index.
- **Author**: Use the human handle (for example, `zparmley`) when authored by a
  human, or `{agent}/{model}` (for example, `antigravity/gemini-4`,
  `claude-code/claude-opus-4`) when authored by an agent.
- **Areas** *(optional)*: A comma-separated list of short domain tags (for
  example, `cli, api, storage, docs`) to aid searching.
- **Empty sections**: Omit any section that has no content. Do not include empty
  headings.

Each entry must follow this template (in this section order, omitting any empty
sections):

```markdown
## {YYYY-MM-DD}.{session} {Title}

Author: {author}
Areas: {area1, area2}

### Summary

{summary}

### Outcomes

{outcomes}

### Decisions

{decisions}

### Findings

{findings}

### Open Questions

{open questions}

### Next Steps

{next steps}

### Changelog

{changelog}

### Additional Details

{additional details}
```

## Section Guidelines

### Summary

Freeform prose, placed first so readers can scan entries quickly. Summarize the
work completed in this session in 1 short paragraph (2–4 sentences; never more
than 3 short paragraphs). Keep evergreen project vision and architecture in
living docs rather than repeating them in session summaries.

### Outcomes

A (possibly nested) list of project-scope deliverables and state transitions—what
is now true or working (for example, "Implemented task creation API endpoint"),
rather than raw filenames. Include current verification status (such as test
suite results or whether the repo is currently WIP/broken) so the next session
knows the baseline state.

### Decisions

A (possibly nested) list of resolutions made during the session: collapsing
ambiguity, choosing among viable alternatives, or setting project direction.
Assign a sequential project-wide ID (`D-001`, `D-002`, ...) and include the
**rationale** and any **rejected alternatives**. Explicitly note any open
questions resolved or earlier decisions superseded:

```markdown
- **D-001**: {Decision} — {Rationale}. (Rejected: {Alternative}; Resolves Q-001; Supersedes D-000)
```

Omit parenthetical clauses that do not apply.

### Findings

A (possibly nested) list of discoveries that informed decisions or outcomes,
**dead ends / failed approaches**, and pitfalls or traps discovered during the
session. Include concrete pointers (file paths, symbols, library versions, or
error messages) so future sessions can verify findings without repeating the
investigation.

### Open Questions

A (possibly nested) list of unresolved questions that must be answered in future
sessions. Assign a sequential project-wide ID (`Q-001`, `Q-002`, ...) so later
entries can resolve them explicitly via `Decisions` without editing past
entries.

### Next Steps

A (possibly nested) list of concrete handoff items for the next session:
immediate next tasks, half-finished work, or active blockers.

### Changelog

A shallow list of key files or modules added, modified, or removed and *why*,
using backticked paths and symbols. Focus on high-signal pointers for future
searches rather than duplicating `git diff`. Git history is the source of truth
for individual commits, so commit hashes are omitted to avoid rebase drift and
chicken-and-egg commit issues.

### Additional Details

Unstructured escape hatch for session-specific context, schemas, or supporting
data that carries future utility. Keep it concise. If content is lengthy or
long-lived (such as user stories, architecture specs, or ADRs), place it in a
dedicated document and link to it here. Any subheadings must start at `####`.

## Example Entry (Gold Standard)

The fictional entry below demonstrates expected tone, conciseness, formatting,
and level of detail:

````markdown
## 2026-11-26.0 Add SQLite task store and initial task API

Author: antigravity/gemini-4
Areas: api, storage

### Summary

Implemented the SQLite-backed task repository and wired up `POST /tasks` and
`GET /tasks` in the local FastAPI server. Resolved the storage engine question
from the previous session and verified end-to-end persistence with pytest.

### Outcomes

- Implemented SQLite task persistence (`TaskStore`) with automatic schema
  initialization on startup.
- Added `POST /tasks` and `GET /tasks` endpoints to the local HTTP API.
- Verification: `uv run pytest` passes (12 passed, 0 failed); repo is green.

### Decisions

- **D-002**: Use SQLite via stdlib `sqlite3` for local task state — Zero extra
  services to run locally and sufficient for single-developer concurrency.
  (Rejected: PostgreSQL, plain JSON files; Resolves Q-001)
- **D-003**: Expose `POST /tasks` as idempotent on external ticket ID — Prevents
  duplicate tasks if the CLI or an agent retries a submission. (Rejected:
  returning `409 Conflict` on duplicate submission)

### Findings

- `sqlite3` in Python 3.13 raises `sqlite3.ProgrammingError` when sharing a
  connection across FastAPI async route threads unless `check_same_thread=False`
  is set or connections are opened per request (`src/minear/storage/sqlite.py`).
- Dead end: Tried `aiosqlite` with an in-memory `:memory:` test database; each
  connection created an isolated empty DB. Switched tests to `tmp_path`-backed
  SQLite files instead.

### Open Questions

- **Q-002**: Should the orchestration agent or the worker agent call
  `PATCH /tasks/{id}/assign` when claiming a task?

### Next Steps

- Implement `GET /tasks/{id}` and `PATCH /tasks/{id}` endpoints for status and
  assignee updates.
- Scaffold the `minear` CLI package to call `POST /tasks` and `GET /tasks` over
  HTTP rather than importing `TaskStore` directly.

### Changelog

- `src/minear/storage/sqlite.py` — Added `TaskStore` and initial `tasks` table
  schema.
- `src/minear/api/app.py` — Created FastAPI app with `POST /tasks` and
  `GET /tasks` routes.
- `tests/test_tasks_api.py` — Added integration tests covering task creation,
  idempotency, and listing.

### Additional Details

#### Initial `tasks` Table Columns

`id` (TEXT PK), `external_id` (TEXT UNIQUE), `title` (TEXT), `status` (TEXT),
`assignee` (TEXT NULL), `created_at` (TEXT ISO-8601). Full schema notes live in
`docs/schema.md` once created.
````
