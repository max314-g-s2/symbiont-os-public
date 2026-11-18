# Kick-off prompt: T02 (Claude Code, plan mode, highest effort)

Written by the T01b companion thread on 2026-11-18. Everything is pasted as it stands. Start Claude Code in `~/symbiont-os` on branch `task/T02` in plan mode. The dev venv runs Python 3.12 since D39 was applied on 2026-11-18.

```
Act for one task, locally on branch task/T02, created from main at its current head (the squash
merge of the docs pull request "docs: T01b quick-add, O6 closed, D39 applied, block 9
corrected", which follows the T01b closing packet).
Read CLAUDE.md, docs/qc_checklist.md (sections B, G, H, I), docs/STATUS.md, the T02 row of
docs/TASKS.md, then docs/handoffs/handoff_2026-11-18_T02.md in full, then docs/spec.md sections 8
and 9 (anchor V2), then in docs/decision_log.md: D2, D3, D4, D7, D29, D32, D36, D42 to D48,
the concerns C2 and C9 and the closing packet of the T01b companion thread with its quick-add.
docs/handoffs/expectations_2026-11-18_T02.md is not for you: it holds the thread's expectations,
which stay independent of this run. Do not open it.
Code to read before planning: scripts/capture_reference_build.py and
installer/tests/test_capture_reference_build.py (the pattern of a script under scripts/ that
drives the box over ssh from a committed list, with an injected runner in its tests),
installer/tests/helpers.py, installer/tests/test_literals.py (what may not appear in scripts/).

The box is reachable as: ssh symbiont-box (key login, sudo -n). Its address and login are in
the qube's SSH configuration and enter no committed file, raw outputs included.
Nothing runs on the box before the plan is approved.

Execute T02 exactly as its TASKS.md row specifies; the row is the specification, the handoff
binds it to code, files, tests and the box. Start in plan mode and present the plan before
writing code.

State in the plan: the complete --list output of scripts/bench_engine.py, every step marked
read-only or writing, with its expected output; how a run is detached from the ssh session,
under which user and with which groups it runs (the render node, handoff item 2); every
download resolved to repository and file with size and licence, before anything is downloaded;
the total download size and the projected machine time; the ten known-answer prompts with
their expected answers, the rule that judges an answer and how a model's reasoning output is
handled; how a cold page cache is produced; what else runs on the box during a measured
window and how the report shows it; how the SYCL runtime is installed and how it is removed;
the fixture files and where they come from; the files you will touch, one line of reason
each; the tests you will add; the split point.

Rules: no value in defaults.py added, changed or removed; no change to the config schema; no
new dependency pin; no new decision number (a decision you need is a question to the thread
before the plan); code changes limited to scripts/ and installer/tests/; no network in tests;
the script carries no address, interface name or home path (test_literals scans scripts/);
assert nothing beyond the row's acceptance column, everything else is reported, not asserted;
on the box, change nothing outside /srv/symbiont-bench except through the package manager, by
creating and mounting the scratch volume, and by steps the approved plan names; no upgrade of
other packages; no build of llama.cpp from source; no model file, binary or data set in the
repository; no key or token in any committed file; no models.json before the thread has
decided on your proposal; every number you write into the decision log is a single rounding
of a value in a committed file under docs/benchmarks/; dates in file names and sidecars are
UTC dates (D48); no test deleted, skipped or marked as expected to fail; run the tests as
cd installer && ../.venv/bin/python -m pytest -q, never bare pytest.

Commits: small steps, each message says what changed and which test or raw file proves it,
with the trailer Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. Commit 1 the script
and its tests. Commit 2 the preparation of the box and the downloads (sidecars). Commit 3 the
runs: raw outputs with sidecars, the parser fixtures from captured outputs, the report.
Commit 4 the document updates. Rewrite docs/STATUS.md; set T02 to review in docs/TASKS.md;
write the session's section of docs/decision_log.md with the proposal for the backend and the
manifest; add one CHANGELOG line; push with git push -u origin task/T02; open one pull request
with gh pr create titled "T02: engine benchmark on the K9" whose body lists each acceptance
item of the handoff with its result, every on-box command with its mark and exit code, the
system packages installed with their removal commands, the touched files and the untouched
list. Never push to main. Open the pull request and stop; do not merge.

Stop if: a backend produces wrong output on every model; a download fails its checksum, an
archive fails its attestation or the attestation cannot be checked, or a model's licence is
neither Apache-2.0 nor MIT; the box does not answer on ssh; the scratch volume cannot be
created; a step would change the box outside /srv/symbiont-bench and is not in the approved
plan; an input you need is not in the documents. After a loss of power the box waits for its
passphrase: stop, report the step, and go on with --resume when Max has unlocked it. Blocked
means stop: write the blocker to docs/STATUS.md section 3, set T02 to blocked with the reason,
push and open a draft pull request, end the session.
```
