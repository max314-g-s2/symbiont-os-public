# docs/handoffs

One pair of files per task, added by the closing packet of the previous companion thread:

- `handoff_<date>_<id>.md`, from `docs/templates/handoff.md`: for the code session and the next companion thread.
- `expectations_<date>_<id>.md`, from `docs/templates/expectations.md`: for the next companion thread only. A code session never opens a file whose name starts with `expectations_` (CLAUDE.md "Method"; `.claude/settings.json` denies the read).

The files are kept after the task is done. They are the record of what was asked and what was expected before the run.
