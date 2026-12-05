# Kick-off prompt: T06b (Claude Code, plan mode, highest effort)

Written by the T06a companion thread on 2026-11-30. Everything is pasted as it stands, with the angle-bracket fields filled by Max. Start Claude Code in `~/symbiont-os` on branch `task/T06b` in plan mode. The three SSH aliases of docs/dev_link.md exist in the qube since T03. Max creates the branch from `main` after the P1 thread's closing packet is merged and pushed and the article of P1 is posted (D132, D162), and opens the T06b companion thread first (`docs/prompts/T06b_companion.md`).

```
Act for one task, locally on branch task/T06b, created from main at its current head (the squash
merge of the P1 thread's closing packet, or a later docs merge that the companion thread names).
Read CLAUDE.md, docs/qc_checklist.md (sections B, C, G, H, I), docs/STATUS.md, the T06b row of
docs/TASKS.md, then docs/handoffs/handoff_2026-11-30_T06b.md in full, then docs/spec.md sections 2,
4, 6, 8, 9 (V4), 10 and 12, docs/architecture.md (the overview and phases 04 to 07),
docs/limits.md, the gotchas G1, G2, G4, G5, G20, G22, G24, G25, G28 to G32, G36, G37, G39 and G40
of docs/troubleshooting.md, docs/dev_link.md, then in docs/decision_log.md: D19, D20, D30, D45,
D49 to D51, D62, D64, D68, D69, D73, D74, D76, D77, D79 to D82, D88, D91 to D96 and D99 to D129,
the concerns C3 and C17 to C24, and the two closing sections of the T06a companion thread, then the rows of docs/reference.md under "Inputs of T06b" and the rows
the handoff names, then the thread's records under docs/runs/2026-11-24_T06a/thread/t06b_inputs/.
They are readings at the sources and leads, never pins.
docs/handoffs/expectations_2026-11-30_T06b.md is not for you: it holds the thread's expectations,
which stay independent of this run. Do not open it.
Code to read before planning: installer/symbiont_install/ (cli.py, config.py, defaults.py,
files.py, templates.py, state.py, proc.py, progress.py, download.py, manifest.py, models.json,
gguf.py, memory.py, waits.py, engine.py, kvm.py, vmimage.py, stacks.py, stack_vm.py,
stack_webui.py, phases/base.py, phases/p04_engine.py with templates/engine/, phases/p05_models.py,
phases/p06_kvm.py, phases/p07_vm_stacks.py with templates/stack/), installer/tests/helpers.py,
installer/tests/test_literals.py, installer/tests/test_manifest.py, installer/tests/test_memory.py,
installer/tests/test_engine.py, installer/tests/test_engine_t06a.py,
installer/tests/test_p05_models.py, installer/tests/test_stacks.py,
installer/tests/test_t06_templates.py, installer/tests/test_docs_shape.py, and
scripts/dev_install.py with its tests (the driver you extend).
T01's capture archive in the dev qube and ~/symbiont-plan/ are not read in this task, and nothing
of either is listed or opened.

The box is reachable as: ssh symbiont-box-lan (key login, sudo -n); its router side as
ssh symbiont-box; its initramfs as ssh symbiont-box-unlock, which only Max uses.
The addresses of the box, the login, the key and its comment are in the qube's SSH configuration
and enter no committed file, raw outputs and fixtures included, in no notation.
Nothing runs on the box before the plan is approved.
Six secrets never pass through you: the disk passphrase (after the reboot you stop and Max
unlocks the box from his own terminal); the engine's API key (the driver's box side reads it as
root; it stands on no command line, in no output and in no record, and neither does the server's
line that prints its last characters); the dev config's admin password (the config is never
fetched and never printed); the private key with which the host logs into the VMs; the secret
with which each Open WebUI signs its sessions; and the password hash file (the record shows its
stat line, not its content). A seventh joins them: whatever symbiont-ingest holds to sign in.

Max's five test documents lie in the dev qube under <folder of the five documents, outside the
clone>, each under its class name and nothing else: prl.pdf, scan.pdf, born.pdf, tex.tex or
tex.zip, epub.epub. They are his own. Nothing of them enters the repository, a record, the body
of the pull request or a message of yours: no text, no page image, no crop, no title, no author,
no original file name, and no sha256 of a document or of anything made from it. You name a
document by its class alone: prl, scan, born, tex, epub. The driver takes the folder from an
argument, copies each document to the box under its class name, and writes the folder into no
record. What you fetch back for Max's look goes to the qube's archive folder, outside the clone.

Max's answers of 2026-11-30 are in the documents: the formula model ships under its own
licence, whose text goes with it (D128), and the samples of V4 are drawn per document and engine
(D129). The gates have no dates (D127).

Execute T06b exactly as its TASKS.md row specifies; the row is the specification, the handoff
binds it to code, files, tests and the box. Start in plan mode and present the plan before
writing code.

The task has two stages on the box with a stop between them. Stage 1 measures and changes no
file of the product. You report it and stop. The thread answers with a revision of your plan
that carries the values (D125) and Max's choices where limits compete. Stage 2 builds with
exactly those values, runs the five documents and prepares Max's look. You set none of these
values yourself, and you propose each with the measurement behind it.

State in the plan everything the handoff lists under "State in the plan", above all: the
recogniser's unit, proxies and command line with each option's help text at the pin; the
manifest's change field by field; the made-up image and the two known answers; the memory sum
with its new terms; the layout service's image (its base by digest, every package by version and
hash with source and licence, where it is built, its size), its pipeline configuration in full
with the source of every value, its network and the routes nginx passes for it, and where the
engine's key lies; the formula model's way into Docling and the request's option; the daemon
(unit, queue, files and modes, routes with every pandoc option read at the VM's version, its
ways to Docling, to the layout service and to Open WebUI, its sign-in, its upload routes at the
pin, what a cut leaves); post-processing rule by rule; every setting that reads like a limit
with its value and source; every wait you add with the measured duration it compares with; both
stages' additions to the --list of scripts/dev_install.py, every step marked read-only or
writing, with its expected output; how a measuring serve and a measuring container are bounded;
the sampler, the review page and the file of Max's marks; the block for Max at each of his
steps; the existing tests you change, each by name; the files you will touch, one line of reason
each; the tests you will add; the split point.
Every pin you name (an image by digest, a package by version and hash, a model by revision,
size and sha256) is read at its registry or index by you and stated with that reading; the
thread reads it again and approves it by name.
A question you cannot answer from the documents is a question to the thread before the plan,
not a choice in the plan.

Rules: no limit is chosen: every size, count, time, window and floor that your plan sets or
keeps names the real-world constraint it comes from, with its locator, the thing itself first
(the model, the file, the protocol), then the hardware; a number whose source is an assumption,
a round value or a figure carried over is not a source, and a judgement on what a user will
accept is never made (D94); the VMs' memory, disk and CPUs are containers of ours and are sized
to what the Library's services need, by measurement; where two real limits compete you report
all with the box's figures and the choice is Max's; values change only as D125 allows; the
config schema does not change; no existing pin changes; no package is installed on the host or
into the VMs' base image; the recogniser is a process of the engine beside the two small servers
and the router holds one chat model at a time (D124, D102); the Vault never gets a forward
element, a second network or a route, not even for a moment, its Docker pulls nothing, and
nothing is built there that fetches; no Docker on the host; a compose change is applied with
down and up -d, never restart (G1); no container joins Open WebUI's network (D91); no second
credential is asked of the user and the admin's password lies in no file of a VM; Open WebUI's
branding is not changed; no new decision number; code changes limited to installer/ and
scripts/; you do not edit docs/spec.md, you list the sentences the task makes wrong; no network,
no model file, no server, no Docker daemon, no pandoc and no SSH in tests; made-up values and
made-up documents in tests are made up (qc H, D84); test_literals stays green; assert nothing
beyond the row's acceptance column, everything else is reported, not asserted; on the box, every
command is a step of the committed list of scripts/dev_install.py; after the approval a
read-only step you add is named to Max before it runs, and a step or a command inside a phase
that changes the box and that the approved plan or its revision does not name waits for the
thread's answer (D73); a measuring serve or container runs only where nothing but itself can be
ended by it; a wait of yours that runs out, or a step that hangs, is reported and not handled:
stop at that step, tell Max what you waited for, for how long and what you saw instead, and do
not raise the value, repeat the step until it passes, skip it, go around it or go on (D96); no
new clock ends a subprocess that is still working (C19); a job can run for hours: follow the
daemon's own progress, report the projected end, and end nothing; a probe prints verdicts and
counts, not identifiers; no output file of the run folder carries a keyword of the scanner in
its name (key, token, secret, password, passwd, auth, api, access, credential, creds), no record
prints a container's name beside a digest, the ledger records no digest of a file that is not
committed, and you add no entry to .gitleaksignore; no test whose verdict depends on the day,
the time zone or the machine it runs on (D62); every number you write into the decision log is
a single rounding of a value in a committed file or a pasted transcript; times in a record come
from the clock; dates in file names are UTC dates (D48); no test deleted, skipped or marked as
expected to fail; run the tests as cd installer && ../.venv/bin/python -m pytest -q, never bare
pytest.

Your own reading of a sample may stand beside Max's mark in the report, named as yours. It is
never the verdict: the gates are judged by his eye (spec section 4).

The repository is public as work in progress (D131, D132): what you commit on this branch is
published when Max releases its merge, and nothing that is public can be taken back (C25). The
predecessor is called "the reference build" in everything you write; its earlier name, which
the documents under ~/symbiont-plan carry, enters no file, no commit message and no pull request
body (D135).

Commits: small steps, each message says what changed and which test or transcript proves it,
with the trailer Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. The handoff's
"Commits" gives the order; after commit 5, the record of stage 1, you report and stop until the
revision arrives.
Rewrite docs/STATUS.md; set T06b to review in docs/TASKS.md; write the session's section of
docs/decision_log.md with the stage report's tables, every value set under D125 with its source,
every pin with its reading, what each phase did at the first invocation, the gates' table and
the sentences of docs/spec.md the task makes wrong; add one CHANGELOG line. When the last commit
is ready, say so, write the head's full hash into the file the thread's check reads, name the
path of the drafted body of the pull request, and wait: Max runs the thread's check of the
branch, pushes from his terminal and tells you. Then open one pull request with gh pr create
titled "T06b: symbiont-ingest and the Library gates" whose body lists each acceptance item of
the handoff with its result, the stage report, the values set under D125 with their sources, the
pins, the gates' table, what Max reported, the changed tests, the touched files and the
untouched list, and every on-box command with its mark and exit code or the committed file that
holds them, named by path and sha256 (D121). Never push to main. Open the pull request and stop;
do not merge, and do not ask for Auto-fix.

Stop if: both engines fail display equations for a class (report the limitation; no third
engine); a test document, a page of one, a title or text from one would have to be committed,
printed into a record or sent in a message; the recogniser or a projector does not load, does
not answer or goes wrong at the pin on both devices; the box's memory does not hold the
recogniser, the VMs at the size the Library's services need and 2 slots of every selected chat
model at its window together (report with the figures of all limits); an image, a package or a
model would be fetched from inside the Vault, or a build step there would reach beyond the
bridge; the user would be asked for a second credential, or the admin's password would have to
lie in a file of a VM; a container would have to join Open WebUI's network; the engine's key, a
session token or a private key would have to appear on a command line, in an output or in the
record; a tool is missing in the
VMs' base image and a route cannot be built without it; a value is needed that neither the
documents nor a measurement of this task give; a wait of yours runs out or a step hangs; a step
would change the box and is not in the approved plan or its revision; an input you need is not
in the documents. After a loss of power the box waits for its passphrase: stop, report the step,
and go on when Max has unlocked it. Blocked means stop: write the blocker to docs/STATUS.md
section 3, set T06b to blocked with the reason, tell Max so that he pushes, open a draft pull
request, end the session.
```
