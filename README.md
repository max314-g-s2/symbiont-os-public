# SymbiontOS

SymbiontOS turns a mini PC (or any UEFI x86_64 box with a supported GPU, two Ethernet ports and
memory of the 96 GB class) running Ubuntu Server into an air-gappable AI research appliance: a
local llama.cpp engine, two virtual machines with Open WebUI (**Vault**, which has no route to
the internet, and **Studio**, which is online), the **Library**, which turns papers into
Markdown with LaTeX equations, security layers, and two applications to install and manage the
box. The target user is a researcher who never has to open a terminal.

That is the goal of version 0.1. The table below says what of it exists today.

SymbiontOS re-implements as an installer what its author built by hand in February 2026: the
reference build, the hand-built first generation of SymbiontOS.

## Status: work in progress

This repository is published while the work goes on (decision D132 in
[`docs/decision_log.md`](docs/decision_log.md)). There is no release and no release date (D130).
Nothing here can be installed by a stranger yet. What is built was installed on one machine, the
reference box (a GMKtec NucBox K9), by a developer's script over SSH. The way without a terminal
is designed and not built.

Each component is in one of three states:

- **built and run on the box**: the code is on `main`, and its run on the reference box is
  recorded under [`docs/runs/`](docs/runs/);
- **designed**: its design is written in [`docs/spec.md`](docs/spec.md); the code is a
  placeholder or absent;
- **not started**: named in the scope of the specification, and no more.

| Component | State | Task and record, or section of the specification |
|---|---|---|
| the local llama.cpp engine (`symbiont-llm`) with an authenticated API | built and run on the box | T04 ([`docs/runs/2026-11-20_T04/`](docs/runs/2026-11-20_T04/)) and T06a ([`docs/runs/2026-11-24_T06a/`](docs/runs/2026-11-24_T06a/)); its benchmark is T02 ([`docs/benchmarks/2026-11-k9.md`](docs/benchmarks/2026-11-k9.md)) |
| two KVM virtual machines running Open WebUI: **Vault** on an isolated network and **Studio** online | built and run on the box | T05 ([`docs/runs/2026-11-21_T05/`](docs/runs/2026-11-21_T05/)) and T06 ([`docs/runs/2026-11-22_T06/`](docs/runs/2026-11-22_T06/)) |
| security that the installed phases bring: the base firewall rules, the unlock of the encrypted disk over SSH, the isolation of the two virtual machines, the engine behind its key | built and run on the box | T03 ([`docs/runs/2026-11-20_T03/`](docs/runs/2026-11-20_T03/)), T04 and T05 |
| the **Library**, which turns papers, LaTeX sources and textbooks into Markdown with LaTeX equations | designed | spec §7.1 row 4 and §9 anchor V4; task T06b |
| the security layers of phase 09: audit chain, sealed logs, USB and NVMe tamper evidence and the others | designed | spec §7.1 row 5 and §10; task T07 |
| the air-gap toggle (`symbiont-airgap`), verified by air-gap tests 1 to 12 | designed | spec §7.1 row 5 and §9 anchor V3; task T08 |
| the **Symbiont Console**, a server-side web app for all management | designed | spec §7.1 row 6 and feature list 4.2; tasks T08 and T09 |
| the **Symbiont Companion**, a Fedora desktop app that installs and manages the box over SSH | designed | spec §7.1 row 7 and feature list 4.3; tasks T10 and T11 |
| the user documentation | not started, apart from a draft of [`docs/install.md`](docs/install.md) | spec §7.1 row 8; task T12 |

Section 1 of [`docs/STATUS.md`](docs/STATUS.md) says what was tried on the box and what is not
verified.

## Where to start reading

1. **What it is**: this page.
2. **Where it stands**: [`docs/STATUS.md`](docs/STATUS.md).
3. **How it is built**: [`CLAUDE.md`](CLAUDE.md) and [`docs/qc_checklist.md`](docs/qc_checklist.md).
4. **One task from handoff to review**, T05 (the phase that builds the virtual machines): its
   specification, [`docs/handoffs/handoff_2026-11-20_T05.md`](docs/handoffs/handoff_2026-11-20_T05.md);
   the review of the coding session's plan,
   [`docs/prompts/T05_plan_revision.md`](docs/prompts/T05_plan_revision.md); the record of its run
   on the box, [`docs/runs/2026-11-21_T05/`](docs/runs/2026-11-21_T05/), where `commands.jsonl`
   lists every command with its exit code and the sha256 of each output and `measurements.txt`
   holds what the task measured; and the review of its pull request, in
   [`docs/decision_log.md`](docs/decision_log.md) under "Companion thread T05 (2026-11-21):
   closing packet".
5. **The reference build's documents**:
   [`docs/reference-build-documents/`](docs/reference-build-documents/), six publication-safe
   documents: four of the hand-built system, its diagram, and how SymbiontOS was planned.

## How it is built

One task per session of Claude Code, from a row of [`docs/TASKS.md`](docs/TASKS.md) and a handoff
file. A companion thread reviews the session's plan before anything runs on the box, and its
pull request before the merge. The maintainer decides, and he alone merges.

- The code is written by Claude Code, Anthropic's coding agent; the commits name the model as
  co-author (D36). The reference build, the design and the decisions are the maintainer's.
- The work is done in a private repository. Its branch `main` is pushed to the public repository
  `max314-g-s2/symbiont-os-public` by the maintainer after a merge, with the same commits and the
  same hashes; no other branch and no pull request reaches it (D131).
- A number in brackets at the end of a commit title, such as `(#21)`, names a pull request of the
  private repository, not anything of the public one.
- A commit hash in the records that this repository does not hold names, in most cases, a commit
  of a task branch or a pull request of the private repository: what was merged is on `main`, and
  the trail of its review is not public.
- In the public repository pull requests are switched off, and issues are open to invited
  collaborators only. Security reports have their own channels: [SECURITY.md](SECURITY.md).

Six words of the method that the records use:

- **companion thread**: a conversation with Claude beside the coding session. It writes a task's
  specification, reviews the session's plan and its pull request, and writes the documents; it
  writes no code of the product.
- **the Project**: the maintainer's private workspace on claude.ai in which the companion threads
  run. It holds the originals of the reference build's documents, which are not published.
- **qube**: a virtual machine of Qubes OS, the system of the maintainer's workstation. The "dev
  qube" holds the clone of the repository and reaches the box.
- **closing packet**: the docs pull request with which a companion thread ends its task: the
  review, the decisions, the rewritten `docs/STATUS.md` and the next task's handoff.
- **quick-add**: a small docs pull request for an input that arrived after a packet.
- **the look**: one comparison per task of the number that the task exists to produce with the
  expectation that was written down before the run. "Max's look" is the maintainer's own
  inspection of a result, of a page in the browser or of a file.

## Repository map

| Path | Contents | State |
|------|----------|-------|
| `bootstrap.sh` | entry point run on the box; checks Python and starts the installer | built and run on the box (T03 to T06a) |
| `installer/` | `symbiont-install`: Python (stdlib only) package with idempotent phases, templates and the model manifest | phases 00 to 08 built and run on the box (T03 to T06a); phases 09 to 12 designed, placeholders in the code |
| `verify/` | air-gap tests 1 to 12 and the full-system verification | designed (task T08); a placeholder |
| `console/` | Symbiont Console (API, static UI, systemd units, sudo allowlist) | designed (tasks T08 and T09); a placeholder |
| `companion/` | Symbiont Companion (Tauri 2) | designed (tasks T10 and T11); a placeholder |
| `docs/` | the method documents, the record of every task, the reference build's documents, and the user documentation | the first three are kept with every task; the user documentation is not started (task T12) |
| `scripts/` | developer helpers: the driver that ran the phases on the box, the engine benchmark, the capture of the reference build, two checks | used in T01 to T06a |

## License

SymbiontOS code is licensed under the [Apache License 2.0](LICENSE). Third-party components and
their licenses are listed in [THIRD_PARTY.md](THIRD_PARTY.md).
