# Kick-off prompt: T06a (Claude Code, plan mode, highest effort)

Written by the T06 companion thread on 2026-11-22. Everything is pasted as it stands. Start Claude Code in `~/symbiont-os` on branch `task/T06a` in plan mode. The three SSH aliases of docs/dev_link.md exist in the qube since T03. Max creates the branch from `main` after he has merged part 2 of the T06 thread's closing packet, and opens the T06a companion thread first (`docs/prompts/T06a_companion.md`).

```
Act for one task, locally on branch task/T06a, created from main at its current head (the squash
merge of the pull request "docs: T06 closing packet, part 2").
Read CLAUDE.md, docs/qc_checklist.md (sections B, C, G, H, I), docs/STATUS.md, the T06a row of
docs/TASKS.md, then docs/handoffs/handoff_2026-11-22_T06a.md in full, then docs/spec.md sections 2,
3, 8, 10 and 12, docs/architecture.md (the overview and phases 04 to 07), the gotchas G1, G2, G4,
G5, G22, G25, G28, G29, G32, G36 and G37 of docs/troubleshooting.md, docs/dev_link.md, then in
docs/decision_log.md: D49 to D51, D54, D62, D64, D68, D69, D73, D74, D79, D80 and D86 to D104, the
concerns C10 to C16, and the two closing sections of the T06 companion thread, then
docs/sync_addenda/2026-11-22_T06_quick_add.md and 2026-11-22_T06_quick_add_2.md in full, then the
rows of docs/reference.md under "Inputs of T06a" and the rows the handoff names, then the thread's
workspace records under docs/runs/2026-11-22_T06/thread/look/engine/ and look/tokens/, each script
beside its transcript. They ran on a stand-in outside the box and are leads, never values.
docs/handoffs/expectations_2026-11-22_T06a.md is not for you: it holds the thread's expectations,
which stay independent of this run. Do not open it.
Code to read before planning: installer/symbiont_install/ (cli.py, config.py, defaults.py,
files.py, templates.py, state.py, proc.py, progress.py, download.py, manifest.py, models.json,
engine.py, kvm.py, vmimage.py, stacks.py, stack_vm.py, stack_webui.py, phases/base.py,
phases/p00_preflight.py, phases/p04_engine.py with templates/engine/, phases/p05_models.py,
phases/p06_kvm.py with templates/libvirt/, phases/p07_vm_stacks.py with templates/stack/),
installer/tests/helpers.py, installer/tests/test_literals.py, installer/tests/test_engine.py,
installer/tests/test_t04_templates.py, installer/tests/test_p05_models.py,
installer/tests/test_stacks.py, installer/tests/test_t06_templates.py,
installer/tests/test_defaults.py, and scripts/dev_install.py with its tests (the driver you
extend).
T01's capture archive in the dev qube and ~/symbiont-plan/ are not read in this task, and nothing
of either is listed or opened.

The box is reachable as: ssh symbiont-box-lan (key login, sudo -n); its router side as
ssh symbiont-box; its initramfs as ssh symbiont-box-unlock, which only Max uses.
The addresses of the box, the login, the key and its comment are in the qube's SSH configuration
and enter no committed file, raw outputs and fixtures included, in no notation.
Nothing runs on the box before the plan is approved.
Six secrets never pass through you: the disk passphrase (after the reboot you stop and Max
unlocks the box from his own terminal); the engine's API key (the driver's box side reads it as
root; it stands on no command line, in no output and in no record); the dev config's admin
password (the config is never fetched and never printed); the private key with which the host
logs into the VMs; the secret with which each Open WebUI signs its sessions; and the password
hash file (the record shows its stat line, not its content).

Execute T06a exactly as its TASKS.md row specifies; the row is the specification, the handoff
binds it to code, files, tests and the box. Start in plan mode and present the plan before
writing code.

The task has two stages on the box with a stop between them. Stage 1 measures and changes no
file of the product. You report it and stop. The thread answers with a revision of your plan
that carries the values (D104) and the runs of the trial that are made. Stage 2 builds with
exactly those values and runs. You set none of these values yourself, and you propose each with
the measurement behind it.

State in the plan everything the handoff lists under "State in the plan", above all: the option
by which a model's window is named, with its text from the help of build 12359, and what you do
with the fit of unset arguments; the reader of the model file's header; the preset and the units
in full; the memory sum as a formula with the source of every term, and the manifest's fields;
how the slot count follows from the count of stage 1 and from the sum; the two waits that become
reports, with the measured duration each compares with and the progress event; phase 06's path
for a changed memory, step by step; nginx's directives, Docling's wait, the session's lifetime
and the derivation of the whole-text number, each value with its real-world source; every
setting of the pinned components on the way of a request or of a document that reads like a
limit; the ledger's columns; both stages' additions to the --list of scripts/dev_install.py,
every step marked read-only or writing, with its expected output, and for every wait of the
driver the measured duration it compares with and what is reported when a step runs longer; how
a measuring serve is started and bounded and what it stops and starts of the installed engine;
the text and the question of the trial with their answers; the block for Max at each of his
steps; the existing tests you change, each by name; the files you will touch, one line of reason
each; the tests you will add; the split point.
A question you cannot answer from the documents is a question to the thread before the plan,
not a choice in the plan.

Rules: no limit is chosen: every size, count, time, window and floor that your plan sets or
keeps names the real-world constraint it comes from, with its locator, the thing itself first
(the model, the file, the protocol), then the hardware; a number whose source is an assumption,
a round value or a figure carried over is not a source, and a judgement on what a user will
accept is never made (D94); time is no criterion for a window (D93); where two real limits
compete you report both with the box's figures and the choice is Max's; values change only as
D104 allows; the config schema changes in nothing but the default of vm_ram_gb; no pin changes,
no image changes, no package is installed on the host or inside a VM; the prompt cache in RAM
stays off and the router holds one chat model at a time (D102); the Vault never gets a forward
element, a second network or a route, not even for a moment, and its Docker pulls nothing; no
Docker on the host; a compose change is applied with down and up -d, never restart (G1); Open
WebUI's branding is not changed; no new decision number; code changes limited to installer/ and
scripts/; you do not edit docs/spec.md, you list the sentences the task makes wrong; no network,
no model file, no server, no Docker daemon and no SSH in tests; made-up values in tests come
from the documentation ranges (qc H, D84); test_literals stays green; assert nothing beyond the
row's acceptance column, everything else is reported, not asserted; on the box, every command
is a step of the committed list of scripts/dev_install.py; after the approval a read-only step
you add is named to Max before it runs, and a step or a command inside a phase that changes the
box and that the approved plan or its revision does not name waits for the thread's answer
(D73); a measuring serve runs only where nothing but itself can be ended by it; a wait of yours
that runs out, or a step that hangs, is reported and not handled: stop at that step, tell Max
what you waited for, for how long and what you saw instead, and do not raise the value, repeat
the step until it passes, skip it, go around it or go on (D96); a request of the trial can run
for hours: follow the engine's own progress lines, report the projected end, and end nothing; a
probe prints verdicts and counts, not identifiers; no output file of the run folder carries a
keyword of the scanner in its name (key, token, secret, password, passwd, auth, api, access,
credential, creds), no record prints a container's name beside a digest, and you add no entry
to .gitleaksignore; no test whose verdict depends on the day, the time zone or the machine it
runs on (D62); every number you write into the decision log is a single rounding of a value in
a committed file or a pasted transcript; dates in file names are UTC dates (D48); no test
deleted, skipped or marked as expected to fail; run the tests as
cd installer && ../.venv/bin/python -m pytest -q, never bare pytest.

Commits: small steps, each message says what changed and which test or transcript proves it,
with the trailer Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. The handoff's
"Commits" gives the order; after commit 5, the record of stage 1, you report and stop until the
revision arrives.
Rewrite docs/STATUS.md; set T06a to review in docs/TASKS.md; write the session's section of
docs/decision_log.md with the stage report's tables, every value set under D104 with its source,
what each phase did at the first invocation, the trial's results and the sentences of
docs/spec.md the task makes wrong; add one CHANGELOG line. When the last commit is ready, say
so, name the head's full hash and the path of the drafted body of the pull request, and wait:
Max runs the thread's check of the branch, pushes from his terminal with
git push -u origin task/T06a and tells you. Then open one pull request with gh pr create titled
"T06a: the models at their own windows" whose body lists each acceptance item of the handoff
with its result, every on-box command with its mark and exit code, the stage report, the values
set under D104 with their sources, the trial's runs with their results, what Max reported, the
changed tests, the touched files and the untouched list. Never push to main. Open the pull
request and stop; do not merge, and do not ask for Auto-fix.

Stop if: a model does not load, does not answer or goes wrong with the 8-bit cache or with
flash attention on (report to Max before anything else is set); the box's memory does not hold
one window of a selected model beside the VMs at their measured use (report with the figures of
both limits); a model comes up with another window or slot count than the named one; a request
that fills a model's window does not end with an answer; a measuring serve would have to run
where the VMs or the installed engine could be ended by it; any step would give the Vault a
forward element, a second network or a route, or a probe shows the Vault VM reaching beyond its
bridge; an image or a model would be fetched from inside the Vault; the engine's key, the admin
password or a private key would have to appear on a command line, in an output or in the
record; a value is needed that neither the documents nor a measurement of this task give; a
wait of yours runs out or a step hangs; a step would change the box and is not in the approved
plan or its revision; an input you need is not in the documents. After a loss of power the box
waits for its passphrase: stop, report the step, and go on when Max has unlocked it. Blocked
means stop: write the blocker to docs/STATUS.md section 3, set T06a to blocked with the reason,
tell Max so that he pushes, open a draft pull request, end the session.
```
