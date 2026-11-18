# Handoff: <id> (<module>), written by the <previous id> companion thread on <date>

Branch `task/<id>`, created by Max from `main` at the squash merge of the docs pull request "<title>" (PR #<n>). One pull request, <k> commits. Read CLAUDE.md, docs/qc_checklist.md, docs/STATUS.md (sections 1 and 2), this file, the <id> row of docs/TASKS.md, and in docs/decision_log.md: <D-numbers, O-numbers, section titles>. Starting point: <the files, fixtures or box state this task builds on, and where their provenance is recorded>.

This file binds the row to code, files, tests and the box. The row is the specification. The expectations of the thread are in a file of their own, which the code session does not open.

## Scope

1. **<first item>.** <what, in which file, read from which inputs, written where; every number named with its source>
2. **<second item>.** <...>

## Not this task's

<what the session must leave alone even if it looks related; where each of those items belongs>

## Files touched

<the list>. Untouched, empty diff, named in the pull request body: <the modules and folders that must not change>.

## On the box

<which commands run on the box, marked read-only or writing, in which order, with the expected output of each; what is recorded in the pull request body as a transcript; what stays outside the clone>

## Tests

<new tests, one per function; fixtures replaced only by captured real outputs named here; existing tests that change deliberately, each to be listed in the pull request body as file, test, old, new, what moved it; no test deleted, skipped or marked as expected to fail>

## Docs (CLAUDE.md, "Method")

STATUS rewritten (<the lines it must carry>, §6 timeline unchanged except the task's own row); TASKS: <id> to review; decision log: a section for the session, every number a single rounding of a value in a committed file; CHANGELOG: one line under Unreleased.

## State in the plan

<the points the thread wants answered before any code is written: the approach per item, the on-box command list, the cost of the runs, the split point>

## Rules

No value in `defaults.py` added, changed or removed <or: exactly the named ones>; no change to the config schema; no new dependency pin; no new decision number; code changes limited to <modules>; assert nothing beyond the row's acceptance column; no network in tests.

## Commits

1. <the code and the tests>
2. <the captured or generated outputs with their sidecars, the docs>. Green; the head of the pull request. Title "<id>: <title>". Open the pull request with `gh pr create` and stop; do not merge.

## Acceptance

<the list the review will go through item by item; every item checkable from the pull request, the committed files and the transcripts>

## Stop if

<the row's stop conditions, made concrete: a missing input, a change needed in an untouched module, a command that would write on the box, a secret that survives redaction>

## Fallback or split

<what the session delivers if the task does not fit one session, and where the cut is>
