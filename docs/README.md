# Documentation

## The method documents (two-thread method, D21)

Read in this order at the start of every session or thread:

| File | What it is |
|------|------------|
| [`STATUS.md`](STATUS.md) | where things stand, next step, blockers, inputs owed, green tests, the timeline map (§6); rewritten, never appended |
| [`decision_log.md`](decision_log.md) | decisions D1 to Dn, open questions O, standing concerns C, session sections, closing packets; append-only |
| [`spec.md`](spec.md) | purpose, loops, scope with [LOCK] sections, conventions, validation anchors, milestones, backlog |
| [`reference.md`](reference.md) | every load-bearing number with its status tag and locator |
| [`TASKS.md`](TASKS.md) | the task board; a row is a task's specification |
| [`qc_checklist.md`](qc_checklist.md) | how work is checked: plan approval, pull-request review, docs pull requests, the box, secrets |
| `templates/` | handoff, expectations, closing packet, docs pull request checklist, sync addendum |
| `handoffs/`, `prompts/`, `sync_addenda/`, `patches/` | per-task handoff and expectations files, kick-off prompts, late inputs, guarded patch scripts |

## User and developer documentation

Planned for v0.1 (spec §7.1, item 4.4). Files appear as they are written; the task that owns
each one is listed (T-numbers follow the Master Plan's sessions: T01 is S1).

| File | Audience | Contents | Session |
|------|----------|----------|---------|
| [`install.md`](install.md) | user | Ubuntu Server installer screens, LUKS, cabling, both NICs enabled | T01 draft, T12 |
| `host-fedora.md` | user | Fedora Workstation as the host | T12 |
| `host-qubes.md` | user | Fedora in a Qubes AppVM as the host | T12 |
| [`architecture.md`](architecture.md) | developer | components and the installer phases | stub in T00, filled per phase |
| `security-model.md` | user, auditor | guarantees and non-guarantees | T12 |
| `library.md` | user | what the Library does with each input type, measured limits | T06b, T12 |
| `operations.md` | user | daily use, air-gap toggle, models, updates | T12 |
| [`troubleshooting.md`](troubleshooting.md) | developer now, user from T12 | the 38 gotchas of the reference build, G39 and G40 of the reference box, and their dispositions | register in T00, user part in T12 |
| [`limits.md`](limits.md) | developer, user | every limit on the way of a request or a document: its value, where it is set, its real-world source, what a user meets at it, the trial that met it (D94) | T06a, T06c |
| `hardware.md` | user | tested and coded hardware | T12 |
| `roadmap.md` | everyone | v0.2 and later | T12 |
| [`reference-build.md`](reference-build.md) | developer | redacted inventory of the reference build captured in T01 | T01 |
| [`reference-build-documents/`](reference-build-documents/) | everyone | six publication-safe documents: four of the reference build, its diagram, and how SymbiontOS was planned; each says in its header what it is and at its end what was redacted and reduced (D133, D146) | P1 |
| [`dev_link.md`](dev_link.md) | developer | the link between the dev qube and the box: the keeper and the commands to check and restore it (D32, D41) | T01 closing packet |
| [`benchmarks/`](benchmarks/) | developer | the engine benchmark of T02: the report [`2026-11-k9.md`](benchmarks/2026-11-k9.md) and the raw outputs with a sidecar each under `2026-11-k9/` | T02 |
| [`runs/`](runs/) | developer | the record of a dev driver's run on the box, one folder per run named by the UTC date of its first step: `commands.jsonl` (every command with its mark, exit code and the sha256 of each output) and the redacted outputs; [`2026-11-20_T03/`](runs/2026-11-20_T03/) holds T03's, [`2026-11-20_T04/`](runs/2026-11-20_T04/) T04's (the eight `llama-bench` cells among its outputs), [`2026-11-21_T05/`](runs/2026-11-21_T05/) T05's (phase 06, the VMs' probes, `measurements.txt`); what the companion thread of the same task measured outside the box lies in its subfolder `thread/` (D64) | T03 |
