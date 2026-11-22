# Kick-off prompt: T06 (Claude Code, plan mode, highest effort)

Written by the T05 companion thread on 2026-11-21. Everything is pasted as it stands. Start Claude Code in `~/symbiont-os` on branch `task/T06` in plan mode. The three SSH aliases of docs/dev_link.md exist in the qube since T03. Max creates the branch from `main` after he has merged the T05 thread's closing packet, and opens the T06 companion thread first (`docs/prompts/T06_companion.md`).

Corrected on 2026-11-22 by part 1 of the T06 thread's closing packet: erratum (k) of the T05 thread, a late input that Max brought to the T06 thread. The session received the block with three other lines in the place of the paragraph that begins "Of T01's capture archive" (116 lines, sha256 `bfdc578fba76223da8b937728e4baa54f83b2f32398a743717f3f05eada7ee31`):

> You may read the reference build's compose files, nginx configuration and SearXNG settings in
> T01's capture archive in the dev qube (~/symbiont-archive/reference-build-2026-11-18-run2/) for
> structure. No literal of it enters the repository, and nothing under ~/symbiont-plan/ does.

Those lines named the root of the capture archive, under which Max's own documents lie unredacted, and no item of it, and left open whether `~/symbiont-plan/` is read. The session got the corrected paragraph before its plan (`docs/prompts/T06_run_answers.md`, section 1). The block below carries it in place, so that no later kick-off is modelled on the first form; with it the block has 122 lines. The two paths in the paragraph are the T05 thread's, which marked them as not verified: by the session's plan (its section 1b) the tree lies on disk at `vm-isolated/compose/` and `vm-nat/compose/`, each with `compose.index.txt` beside it in the group's folder, not under `vm/`.

```
Act for one task, locally on branch task/T06, created from main at its current head (the squash
merge of the pull request "docs: T05 closing packet, D80 to D85, T06 handoff").
Read CLAUDE.md, docs/qc_checklist.md (sections B, C, G, H, I), docs/STATUS.md, the T06 row of
docs/TASKS.md, then docs/handoffs/handoff_2026-11-21_T06.md in full, then docs/spec.md sections 2,
5, 6, 7.1 (feature 4.1, phases 07 and 08), 8, 9 (V7), 10 and 12, docs/architecture.md (the
overview and phases 04, 06, 07 and 08), the gotchas G1, G2, G5, G6, G7, G21 to G26, G29, G31 and
G32 of docs/troubleshooting.md, docs/dev_link.md, then in docs/decision_log.md: D5, D7, D8, D15,
D25, D26, D27, D30, D33, D36, D54, D62, D64, D68, D69, D73 to D85, the concerns C4, C10, C11 and
C12, the open question O11, and the closing packets of the T04 and T05 companion threads, then
the rows of docs/reference.md that the handoff names.
docs/handoffs/expectations_2026-11-21_T06.md is not for you: it holds the thread's expectations,
which stay independent of this run. Do not open it.
Code to read before planning: installer/symbiont_install/ (cli.py, config.py, defaults.py,
apt.py, files.py, templates.py, state.py, proc.py, progress.py, download.py, engine.py, kvm.py,
vmimage.py, phases/base.py, phases/p04_engine.py with templates/engine/, phases/p06_kvm.py with
templates/kvm/ and templates/vm/, the placeholders phases/p07_vm_stacks.py and
phases/p08_portforward.py), installer/tests/helpers.py, installer/tests/test_literals.py,
installer/tests/test_cli.py, installer/tests/test_phase_base.py,
installer/tests/test_t05_templates.py, installer/tests/test_engine_bridges.py,
scripts/check-compose.py, and scripts/dev_install.py with its tests (the driver you extend).
Of T01's capture archive in the dev qube (~/symbiont-archive/reference-build-2026-11-18-run2/)
you may read one item, for structure: vm/compose, the compose directory of each of the reference
build's VMs as a redacted tree, in vm-isolated/vm/compose/ (the Secure VM, forerunner of the
Vault) and vm-nat/vm/compose/ (the Insecure VM, forerunner of the Studio; its nginx
configuration and SearXNG settings should lie in that tree), each listed in the file
vm/compose.index.txt of its group. If a file you expect is not there, ask the thread; do not
search the archive. Read nothing else of it, and do not list or open its documents/ folder,
which holds Max's own documents, unredacted. ~/symbiont-plan/ is not read in this task. No
literal of the archive enters the repository.

The box is reachable as: ssh symbiont-box-lan (key login, sudo -n); its router side as
ssh symbiont-box; its initramfs as ssh symbiont-box-unlock, which only Max uses.
The addresses of the box, the login, the key and its comment are in the qube's SSH configuration
and enter no committed file, raw outputs and fixtures included, in no notation.
Nothing runs on the box before the plan is approved.
Six secrets never pass through you: the disk passphrase (after the reboot you stop and Max
unlocks the box from his own terminal); the engine's API key (this task brings it from its file
on the host into both VMs on standard input; it stands on no command line, in no output and in
no record); the dev config's admin password (the config is never fetched and never printed; the
hash for nginx is made on the box from standard input); the private key with which the host logs
into the VMs; the secret with which Open WebUI signs its sessions (made on the box, never
fetched); and the password hash file (the record shows its stat line, not its content).

Execute T06 exactly as its TASKS.md row specifies; the row is the specification, the handoff
binds it to code, files, tests and the box. Start in plan mode and present the plan before
writing code.

State in the plan everything the handoff lists under "State in the plan", above all: every
default and every pin you add under D80 with its value and its source, for a pin the repository,
the digest that is pulled, the image id on linux/amd64, the release with its date and the
licence, each as you read it at the registry and at the project; both compose files and the
nginx configuration in full; the engine's routes that a proxy passes, each with the feature of
Open WebUI that needs it; how the engine's key and the password's hash travel and the mode of
every file on their way; how the images reach the Vault, how they are compared with the pins and
what a cut leaves; the request that makes the first admin; every setting, by environment or by
API with the route at the pin; the two retrieval templates and the system prompt as text; the
value of D85's option and what phase 04 does at the first invocation; the units of phase 08 and
what the loaded ruleset does with the three ports from each side; how Local Deep Research is
reached and what it asks of the user; the test document; the block for Max at step 4 of the run;
the complete additions to the --list of scripts/dev_install.py, every step marked read-only or
writing, with its expected output; the existing tests you change, each by name; the files you
will touch, one line of reason each; the tests you will add; the split point.
A question you cannot answer from the documents is a question to the thread before the plan,
not a choice in the plan.

Rules: additions to defaults.py and pins only as D80 allows, each named in the plan; the config
schema does not change; models.json is not edited and no preset changes (D81); of the engine's
units only the small servers' template changes, by the one option of D85; no package source
beside the Ubuntu archive on the host, and no package installed inside a VM; no Docker on the
host; no container is privileged, uses the host's network or mounts the Docker socket; no image
is pulled by tag; the Vault never gets a forward element, a second network or a route, not even
for a moment, and its Docker pulls nothing; phase 08 adds no DNAT, no MASQUERADE and no rule
that forwards into a bridge (D83); Open WebUI's branding is not changed, WEBUI_NAME is the only
knob (D5); a compose change is applied with down and up -d, never restart (G1); no new decision
number (a decision you need is a question to the thread before the plan); code changes limited
to installer/ and scripts/; no network, no Docker daemon and no SSH in tests; made-up values in
tests come from the documentation ranges, hardware addresses and stamp-shaped tokens included
(qc H, D84); test_literals stays green; assert nothing beyond the row's acceptance column,
everything else is reported, not asserted; on the box, every command is a step of the committed
list of scripts/dev_install.py; after the approval a read-only step you add is named to Max
before it runs, and a step or a command inside a phase that changes the box and that the
approved plan does not name waits for the thread's answer (D73); a probe prints verdicts and
counts, not identifiers; no output file of the run folder carries a keyword of the scanner in
its name (key, token, secret, password, passwd, auth, api, access, credential, creds), and you
add no entry to .gitleaksignore; no test whose verdict depends on the day, the time zone or the
machine it runs on (D62); every number you write into the decision log is a single rounding of
a value in a committed file or a pasted transcript; dates in file names are UTC dates (D48); no
test deleted, skipped or marked as expected to fail; run the tests as
cd installer && ../.venv/bin/python -m pytest -q, never bare pytest.

Commits: small steps, each message says what changed and which test or transcript proves it,
with the trailer Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. The handoff's
"Commits" gives the order; the first commit is the carried corrections of its scope item 1.
Rewrite docs/STATUS.md; set T06 to review in docs/TASKS.md; write the session's section of
docs/decision_log.md with the defaults and pins added under D80, what the first invocation did
to phase 04 and the measurements of the handoff's scope item 8; add one CHANGELOG line. When the
last commit is ready, say so, name the head's full hash and the path of the drafted body of the
pull request, and wait: Max runs the thread's check of the branch, pushes from his terminal with
git push -u origin task/T06 and tells you. Then open one pull request with gh pr create titled
"T06: installer phases 07 and 08" whose body lists each acceptance item of the handoff with its
result, every on-box command with its mark and exit code, every pin with its digest and image id
as found on the box, the verdicts and status codes, what Max reported at step 4, the
measurements beside T04's and T05's values, the transcript of the reboot, the changed tests, the
touched files and the untouched list. Never push to main. Open the pull request and stop; do not
merge, and do not ask for Auto-fix.

Stop if: Open WebUI at the pin refuses the trusted-header login, the .invalid address or the
first admin (report; no other domain without a decision); any step would give the Vault a
forward element, a second network or a route, or a probe shows the Vault VM reaching beyond its
bridge; an image or a model would be fetched from inside the Vault; the user would be asked for
a second credential; an image's digest or image id differs from its pin, or an image could only
be had by tag; Open WebUI's port answers from outside its Docker network; the engine's key, the
admin password or a private key would have to appear on a command line, in an output or in the
record; a chunk-sized input does not pass on a small server with D85's option; a chat model of
the lineup no longer loads or answers beside the running stacks (report with the memory
figures); a unit of this task makes the boot wait; a template needs a value that neither D80 nor
the config covers; the free space of the host or of a VM's disk does not hold the images; the
box answers on no path for longer than your plan's limit; a step would change the box and is
not in the approved plan; an input you need is not in the documents. After a loss of power the
box waits for its passphrase: stop, report the step, and go on when Max has unlocked it. Blocked
means stop: write the blocker to docs/STATUS.md section 3, set T06 to blocked with the reason,
tell Max so that he pushes, open a draft pull request, end the session.
```
