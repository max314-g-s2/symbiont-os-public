# Expectations: <id>, written by the <previous id> companion thread on <date>

For the next companion thread only. The code session does not open this file (CLAUDE.md "Method"; `.claude/settings.json` denies it; the kick-off prompt says so). Everything here was written before the run, to check against, never to assert.

## State

`main` at <hash> (PR #<n> code, <previous id>; PR #<m> docs) plus the docs pull request that adds this file. Normative documents, in order: docs/STATUS.md, docs/decision_log.md (<the sections that matter>), docs/spec.md, docs/TASKS.md, docs/qc_checklist.md. Numbers in force, each with its tag and locator in docs/reference.md or the decision log: <the short list the next thread needs in its head>. Standing concerns: <C-numbers and their state>. Open inputs: <O-numbers>.

## First job of the next thread

1. Read this file, the handoff, docs/qc_checklist.md and docs/STATUS.md; state the next step in two lines and whether it fits spec §7.1; think the task through before Max reports the session's setup.
2. Answer the agent's questions only from the documents; approve or reject the plan per qc §B; the plan must state the items of the handoff's "State in the plan".
3. Review the pull request per qc §C, with the look below.

## The look: what the task exists to produce

| quantity | expected | derivation (inputs with locators) | what a deviation would mean |
|---|---|---|---|
| <the number or inventory> | <value and its band> | <how it was derived, from which committed or recorded values> | <which error on which side it would point to> |

Expected shape of the other outputs, not asserted: <one line each>.

A result that matches an estimate to more digits than the estimate deserves is a warning: it may mean the code reads the estimate's input and not the real one.

## Mechanics the next thread needs

<anything that is not in the documents: the box's state and address, what Max must do by hand before the session, what the mirror lacks>

## After the run (filled by the reviewing thread, copied into the closing packet)

- The look: <measured against expected, with the file and line of the measured value>.
- Errata on these expectations: <each wrong expectation, what it rested on, and what is right>.
