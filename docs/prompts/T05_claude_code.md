# Kick-off prompt: T05 (Claude Code, plan mode, highest effort)

Written by the T04 companion thread on 2026-11-20. Everything is pasted as it stands. Start Claude Code in `~/symbiont-os` on branch `task/T05` in plan mode. The three SSH aliases of docs/dev_link.md exist in the qube since T03; the dev qube needs `xmllint` on its path for the new tests (Fedora ships it with `libxml2`; Max checks it with `xmllint --version` before he opens the companion thread, whose prompt has a field for the answer).

```
Act for one task, locally on branch task/T05, created from main at its current head (the squash
merge of the pull request "docs: T04 closing packet, D74 to D79, T05 handoff").
Read CLAUDE.md, docs/qc_checklist.md (sections B, C, G, H, I), docs/STATUS.md, the T05 row of
docs/TASKS.md, then docs/handoffs/handoff_2026-11-20_T05.md in full, then docs/spec.md sections 2,
5, 6, 7.1 (feature 4.1, phase 06), 8 (the floors), 10 and 12, docs/architecture.md (the overview
and phases 02, 04, 05 and 06), the gotchas G6, G7, G9, G25, G26, G28 and G36 of
docs/troubleshooting.md, docs/dev_link.md, then in docs/decision_log.md: D7, D8, D17, D30, D33,
D36, D54, D62, D64, D68, D69, D73 to D79, the concerns C10, C11 and C12, the open question O11,
status line 6 of the T03 companion thread's closing packet and the closing packet of the T04
companion thread, then the rows of docs/reference.md that the handoff names.
docs/handoffs/expectations_2026-11-20_T05.md is not for you: it holds the thread's expectations,
which stay independent of this run. Do not open it.
Code to read before planning: installer/symbiont_install/ (cli.py, config.py, defaults.py,
hw.py, apt.py, files.py, templates.py, state.py, proc.py, progress.py, download.py, engine.py,
network.py, sshkey.py, phases/base.py, phases/p02_network.py with templates/nftables/, phases/
p04_engine.py with templates/engine/, phases/p05_models.py, the placeholder phases/p06_kvm.py),
installer/tests/helpers.py, installer/tests/test_literals.py, installer/tests/test_cli.py,
installer/tests/test_phase_base.py, installer/tests/test_t03_templates.py,
installer/tests/test_t04_templates.py, and scripts/dev_install.py with its tests (the driver you
extend), and docs/runs/2026-11-20_T04/thread/ (the thread's readings for this task).
You may read the reference build's domain and network XML in T01's capture archive in the dev
qube (~/symbiont-archive/reference-build-2026-11-18-run2/, the items host/virsh-dumpxml and
host/virsh-net-dumpxml) for structure. No literal of it enters the repository.

The box is reachable as: ssh symbiont-box-lan (key login, sudo -n); its router side as
ssh symbiont-box; its initramfs as ssh symbiont-box-unlock, which only Max uses.
The addresses of the box, the login, the key and its comment are in the qube's SSH configuration
and enter no committed file, raw outputs and fixtures included, in no notation.
Nothing runs on the box before the plan is approved.
Four secrets never pass through you: the disk passphrase (after the reboot you stop and Max
unlocks the box from his own terminal); the engine's API key (this task brings it into no VM,
prints it nowhere and puts it on no command line; every request you send to the engine from
inside a VM goes without the key); the dev config's admin password (the config is never fetched
and never printed); and the private key with which the host logs into the VMs (made on the box,
never fetched, printed or hashed into a record; the record shows the file's stat line).

Execute T05 exactly as its TASKS.md row specifies; the row is the specification, the handoff
binds it to code, files, tests and the box. Start in plan mode and present the plan before
writing code.

State in the plan everything the handoff lists under "State in the plan", above all: every
default you add to defaults.py under D75 with its value and its source; the package list of the
host with its simulation and the package list of the image; how the ruleset's part joins the
table of phase 02, every rule of it with the traffic it admits or refuses, and what check() of
phase 02 does afterwards; how the Vault's network is kept from ever carrying a forward element,
in code and in the verify; every operation of the customisation; how each VM gets its own
machine id and SSH host keys and how the host knows a VM's host key before it connects; every
element of the domain XML with its reason; how the bridge sockets are built, what starts them at
boot and why the boot does not wait for them; what the namespace probe of phase 04 reports once
listeners stand on the bridge addresses; how the probe from the dev link sends its packets and
what Max runs; how the tests reach xmllint; the complete additions to the --list of
scripts/dev_install.py, every step marked read-only or writing, with its expected output; the
existing tests you change, each by name; the files you will touch, one line of reason each; the
tests you will add; the split point.

Rules: additions to defaults.py only as D75 allows, each named in the plan; VM_RAM_GB, the
subnets, INSTANCE_NAMES and the engine's ports stay; the config schema does not change; the pin
of the cloud image is D77's; no package source beside the Ubuntu archive, on the host or in the
image; no engine unit, no preset and no value of D69 changes; models.json is not edited; no new
dependency pin; no new decision number (a decision you need is a question to the thread before
the plan); code changes limited to installer/, scripts/ and the one step of CI that D75 names;
no network in tests and no test that calls ssh, virsh or QEMU; test_literals stays green (a
bridge's name is an interface name and stands only in defaults.py); assert nothing beyond the
row's acceptance column, everything else is reported, not asserted; on the box, every command
is a step of the committed list of scripts/dev_install.py; after the approval a read-only step
you add is named to Max before it runs, and a step or a command inside a phase that changes the
box and that the approved plan does not name waits for the thread's answer (D73); the Vault
never gets a forward element or a second network, not even for a moment; a simulation that
would remove a package stops; a probe prints verdicts and counts, not identifiers; no output
file of the run folder carries a keyword of the scanner in its name (key, token, secret,
password, passwd, auth, api, access, credential, creds), and you add no entry to
.gitleaksignore; no test whose verdict depends on the day, the time zone or the machine it runs
on (D62), so no test runs a dry run of a real phase; every number you write into the decision
log is a single rounding of a value in a committed file or a pasted transcript; dates in file
names are UTC dates (D48); no test deleted, skipped or marked as expected to fail; run the
tests as cd installer && ../.venv/bin/python -m pytest -q, never bare pytest.

Commits: small steps, each message says what changed and which test or transcript proves it,
with the trailer Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. The handoff's
"Commits" gives the order. Rewrite docs/STATUS.md; set T05 to review in docs/TASKS.md; write
the session's section of docs/decision_log.md with the defaults added under D75, the package
lists and the measurements of the handoff's scope item 8; add one CHANGELOG line. When the last
commit is ready, say so, name the head's full hash and the path of the drafted body of the pull
request, and wait: Max runs the thread's check of the branch, pushes from his terminal with
git push -u origin task/T05 and tells you. Then open one pull request with gh pr create titled
"T05: installer phase 06" whose body lists each acceptance item of the handoff with its result,
every on-box command with its mark and exit code, the packages installed on the host and in
the image with their versions, the verdicts and status codes, the measurements beside T04's
values, what Max reported of the probe from the dev link, the transcript of the reboot, the
changed tests, the touched files and the untouched list. Never push to main. Open the pull
request and stop; do not merge, and do not ask for Auto-fix.

Stop if: the cloud image's size or sha256 differs from the pin; any step would give the
Vault's network a forward element or the Vault VM a second network, or a probe shows the Vault
VM reaching beyond its bridge; a simulation would remove a package; KVM is not usable or
libvirt does not start; a hardening element of the row keeps a VM from booting (report which;
none is dropped without a decision); a chat model of the lineup no longer loads or answers
beside the two running VMs (report with the memory figures); a port of an engine process is
reachable from the host's namespace other than through a proxy socket; a unit of this task
makes the boot wait; the engine's key would have to enter a VM, or a private key would have to
appear on a command line, in an output or in the record; a template needs a value that neither
D75, D77 nor the config covers; the free space does not hold the images; the box answers on no
path for longer than your plan's limit; a step would change the box and is not in the approved
plan; an input you need is not in the documents. After a loss of power the box waits for its
passphrase: stop, report the step, and go on when Max has unlocked it. Blocked means stop:
write the blocker to docs/STATUS.md section 3, set T05 to blocked with the reason, tell Max so
that he pushes, open a draft pull request, end the session.
```
