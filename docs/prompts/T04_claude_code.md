# Kick-off prompt: T04 (Claude Code, plan mode, highest effort)

Written by the T03 companion thread on 2026-11-20. Everything is pasted as it stands. Start Claude Code in `~/symbiont-os` on branch `task/T04` in plan mode. The three SSH aliases of docs/dev_link.md exist in the qube since T03; nothing has to be prepared before the session.

```
Act for one task, locally on branch task/T04, created from main at its current head (the squash
merge of the pull request "docs: T03 closing packet, D63 to D73, T04 handoff").
Read CLAUDE.md, docs/qc_checklist.md (sections B, G, H, I), docs/STATUS.md, the T04 row of
docs/TASKS.md, then docs/handoffs/handoff_2026-11-20_T04.md in full, then docs/spec.md sections 2,
5, 7.1 (feature 4.1, phases 04 and 05), 8, 10 and 12, docs/architecture.md (phases 00 to 05), the
gotchas G3, G4, G5, G28 and G36 of docs/troubleshooting.md, docs/benchmarks/2026-11-k9.md (the
sections the handoff names), docs/dev_link.md, then in docs/decision_log.md: D2, D7, D8, D33,
D36, D45, D49 to D54, D56, D62, D64, D65, D68 to D73, the concerns C10 and C11, the open
questions O13 and O14, status line 1 of the T02 companion thread's closing packet and the closing
packet of the T03 companion thread, then the rows of docs/reference.md that the handoff names.
docs/handoffs/expectations_2026-11-20_T04.md is not for you: it holds the thread's expectations,
which stay independent of this run. Do not open it.
Code to read before planning: installer/symbiont_install/ (cli.py, config.py, defaults.py,
hw.py, apt.py, files.py, templates.py, state.py, proc.py, progress.py, phases/base.py,
phases/p00_preflight.py, phases/p01_base.py to p03_encryption.py as the pattern of a built
phase, the two placeholders p04 and p05, models.json), installer/tests/helpers.py,
installer/tests/test_literals.py, installer/tests/test_t03_templates.py,
installer/tests/test_models_manifest.py, scripts/dev_install.py with its tests (the driver you
extend), and scripts/bench_engine.py for the step list of T02's cells, its server command, its
preset writer, its known-answer prompts and its judge.
Where the handoff names a line of llama.cpp, it is the pinned commit b1b770d. You may read that
source; you may not change the pin.

The box is reachable as: ssh symbiont-box-lan (key login, sudo -n); its router side as
ssh symbiont-box, probed once; its initramfs as ssh symbiont-box-unlock, which only Max uses.
The addresses, the login, the key and its comment are in the qube's SSH configuration and
enter no committed file, raw outputs and fixtures included, in no notation.
Nothing runs on the box before the plan is approved.
Three secrets never pass through you: the disk passphrase (after the reboot you stop and Max
unlocks the box from his own terminal), the engine's API key (it is made on the box and read on
the box; never print it, fetch it, hash it into a record, write it into a progress event or put
it on a command line) and the dev config's admin password (the config is never fetched and
never printed).

Execute T04 exactly as its TASKS.md row specifies; the row is the specification, the handoff
binds it to code, files, tests and the box. Start in plan mode and present the plan before
writing code.

State in the plan everything the handoff lists under "State in the plan", above all: every
default you add to defaults.py under D70 with its value and its source; every sandbox directive
of the engine's units with its reason; whether the three engine units share a namespace; the
start condition of each engine unit; how the engine's account reads the key; every option of
every preset section with its source; the known-answer, embedding and rerank requests and their
limits; how a model file counts as complete without being hashed at every run; the download and
what it does on a range request answered in full; the complete additions to the --list of
scripts/dev_install.py, every step marked read-only or writing, with its expected output; how
the namespace probe finds the engine's ports; how the eight cells are run; how the key is kept
out of every output and the test that proves it; the files you will touch, one line of reason
each; the tests you will add; the split point.

Rules: additions to defaults.py only as D70 allows, each named in the plan; the values of D69
(the context of 8192 tokens, --models-max 1, the prompt cache in RAM off, the excluded options,
no log verbosity above 3) are not yours to change; the config schema changes in one thing, sycl
leaves the values of backend; models.json is not edited; the engine's pin is D52's; no new
dependency pin; no new decision number (a decision you need is a question to the thread before
the plan); code changes limited to installer/ and scripts/; no network in tests and no test
that starts llama-server; test_literals stays green; assert nothing beyond the row's acceptance
column, everything else is reported, not asserted; on the box, every command is a step of the
committed list of scripts/dev_install.py; after the approval a read-only step you add is named
to Max before it runs, and a step or a command inside a phase that changes the box and that the
approved plan does not name waits for the thread's answer (D73); PrivateNetwork=yes is not a
directive you may drop to make something work; a simulation that would remove a package stops;
no test whose verdict depends on the day, the time zone or the machine it runs on (D62); every
number you write into the decision log is a single rounding of a value in a committed file or a
pasted transcript; dates in file names are UTC dates (D48); no test deleted, skipped or marked
as expected to fail; run the tests as cd installer && ../.venv/bin/python -m pytest -q, never
bare pytest.

Commits: small steps, each message says what changed and which test or transcript proves it,
with the trailer Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. The handoff's
"Commits" gives the order. Rewrite docs/STATUS.md; set T04 to review in docs/TASKS.md; write
the session's section of docs/decision_log.md with the defaults added under D70 and the eight
cells; add one CHANGELOG line. When the last commit is ready, say so and wait: Max pushes from
his terminal with git push -u origin task/T04 and tells you. Then open one pull request with
gh pr create titled "T04: installer phases 04 and 05" whose body lists each acceptance item of
the handoff with its result, every on-box command with its mark and exit code, the packages
installed with their versions, the status codes, the known-answer table, the eight cells beside
T02's values, the transcript of the reboot, the changed tests, the touched files and the
untouched list. Never push to main. Open the pull request and stop; do not merge, and do not
ask for Auto-fix.

Stop if: the archive's size or sha256 differs from the pin; a model file's size or sha256
differs after a complete download; a default model does not load or does not answer its
known-answer request; the engine does not start, or a GPU model does not load, inside the
namespace and the sandbox; a port of an engine process is reachable from the host's namespace
other than through the proxy; the key would have to appear on a command line, in an output, in
a progress event or in the record; a template needs a value that neither D69, D70 nor the
config covers; a simulation would remove a package; the free space does not hold the missing
files; the box answers on no path for longer than your plan's limit; a step would change the
box and is not in the approved plan; an input you need is not in the documents. After a loss
of power the box waits for its passphrase: stop, report the step, and go on when Max has
unlocked it. Blocked means stop: write the blocker to docs/STATUS.md section 3, set T04 to
blocked with the reason, tell Max so that he pushes, open a draft pull request, end the
session.
```
