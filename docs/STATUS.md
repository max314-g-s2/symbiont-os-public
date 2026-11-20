# STATUS: SymbiontOS

Updated 2026-11-20 (the T03 companion thread's closing packet: T03 is merged as `1e12e94`, reviewed 8 of 8 with one fix; O12 is closed by D68; T04 is ready). This file is rewritten at the end of every session, never appended to, and stays under 200 lines; history belongs to `docs/decision_log.md`. Section 6 is the timeline map (D35) and is rewritten with every update. Dates are UTC dates (D48).

## 1. Where things stand

- `main` is at `1e12e94`, the squash merge of PR #10 (T03), plus the docs pull request that carries this file. 451 tests pass (322 subtests).
- Built, and shown on the K9 on 2026-11-20 (`docs/architecture.md`, phases 00 to 03; `docs/runs/2026-11-20_T03/`):
  - Phase 01: packages up to date, the HWE stack, snapd purged, sysctl, the governor `performance`, the account `symbiont-llm`, the root volume grown to 996906369024 bytes (D29).
  - Phase 02: the cable roles by function (D55), the LAN on the first host of its subnet with dnsmasq and Unbound, every netplan stanza optional (D63), the nftables base ruleset, Wi-Fi as the only uplink under the name `symwifi0` (D40).
  - Phase 03: dropbear in the initramfs on the LAN address; the box rebooted and Max unlocked it over SSH from his terminal, without its keyboard (C6 answered).
  - A second run reports every phase in place. The boot no longer waits for the network: 2.094 s of userspace (row `t03_boot_after_02`).
- Not verified by T03, in those words: a boot with Wi-Fi as the only uplink; the box with the LAN port empty; a complete DHCP lease and the forwarding path from a host on the LAN (the dev qube holds a static address without a gateway, D32); the fix of the adapter's rename on a first Wi-Fi configuration (the second attempt on the box does not isolate it).
- Decided in this packet (D63 to D73):
  - D68 closes O12: the engine runs in a network namespace of its own, and `systemd-socket-proxyd` carries only its key-checking ports to sockets on the host's loopback and, later, on the two bridge gateway addresses. Checked as units in the thread's workspace with a stand-in; the box is T04's.
  - D69: three engine processes (the router for the chat models with `--models-max 1`, the embeddings server, the reranker); every preset pins the context of 8192 tokens; the prompt cache in RAM off; no log verbosity above 3.
  - D65: the governor stays `performance`, and T04 measures the lineup's rates again under it. D71: an empty `models` list is the default lineup of six entries. D70: T04's defaults, named in its plan. D72: the row T04 as refined. D73: two lines of the checklist.
  - D63, D64, D66, D67: the optional netplan stanzas, the run folder, the unlock key's types, the history of PR #10 kept as it is.
- The box as T03 left it, for T04 (row `k9_state_before_t04`): Ubuntu Server 24.04.5 on `7.0.0-43-generic`, phases 00 to 03 done, the cabled uplink, 926576893952 bytes available on `/`, nothing of the engine installed, no model file. Reached as `ssh symbiont-box-lan`; the unlock after a boot is block 11 of `docs/dev_link.md`.
- Open questions: O9 and O10 (before T10), O11 (before T07), O13 (the projector files, before T06), O14 (what phase 04 does for `cuda`, before T12). Concerns open: C1, C3, C4, C5, C8, C10, C11 (one engine for Vault and Studio; new).

## 2. Next step (in order)

1. Max: merge the docs pull request of this packet, then `git switch main && git pull` and the test run in the dev qube; 451 passed is the line to expect.
2. Max: open the T04 companion thread with `docs/prompts/T04_companion.md`, create `task/T04` from `main`, and start the code session in plan mode with `docs/prompts/T04_claude_code.md`.
3. The T04 session and its thread: the plan and its review (qc §B), the build, the run on the box with one unlock by Max, the pull request, the review (qc §C).
4. Gate 1 (2026-11-25) is met when T04 is merged: phases 00 to 05 from `bootstrap.sh`, a model that answers through the authenticated engine, and the reboot with the unlock over SSH, which T03 has shown.

## 3. Blockers

- None.

## 4. Inputs owed

Facts and files that only a person can supply, each with its open question in `docs/decision_log.md` where it has one.

- Three answers the T03 thread asked Max for and did not get; none blocks T04: whether the session's reply to the fix request of PR #10 named another value taken from the box; which command he ran before the cable went back; what made his first three passphrase entries fail over SSH (`docs/install.md`, "Findings of T03", item 5).
- Max's word on four decisions that are in force with his merge and that he can overrule: D65 (the governor), D67 (the history of PR #10 stays, and becomes public with the repository), D69 (one chat model loaded at a time, the prompt cache off) and the first line of D73 (steps added after a plan's approval).
- O13: who adds the projector files to the frozen manifest (the T06 handoff thread with Max).
- O14: a CUDA archive pinned unseen, or no CUDA path in v0.1 (the T12 handoff thread with Max).
- O11: whether v0.1 accepts SSH from the router's side (the T07 handoff thread with Max).
- O9 and O10: the Companion's discovery in a Qubes qube, and the TPM enrolment's passphrase (the T10 handoff thread with Max).
- The unredacted originals in the dev qube, T02's (`~/symbiont-archive/bench-2026-11-k9-fetched/`) and T03's (`~/symbiont-archive/t03-fetched/`): Max keeps or deletes them; they never enter the repository.
- Exam and commencement dates when they are known (C1).
- For T06b: the five Library test documents (one Physical Review two-column paper, one scanned textbook chapter, one born-digital textbook chapter, one arXiv `.tex` with custom macros, one EPUB), supplied outside git.
- For T10: a fresh second Fedora AppVM for the Qubes-mode test.
- For T12: the Janus engraving file; what T01b left unrecorded (`docs/install.md`, "Findings of T01b").
- For T15: the signing key for the release checksums.

## 5. Green tests

`cd installer && ../.venv/bin/python -m pytest -q`: 451 passed (322 subtests) at `1e12e94` on 2026-11-20, in the T03 thread's worktree under Python 3.12.3 and in Max's dev qube under Python 3.12.16 (row `tests_at_main`); `ruff check .` and `ruff format --check .` clean; CI on `1e12e94` green in both jobs. The pull request of this packet changes documents and adds records under `docs/`; the shape tests of the documents are among the 451.

## 6. Timeline map (D35; rewritten with every update)

Projection, not measurement, except the rows marked done (rows `session_hours_t01`, `session_hours_t01b`, `session_hours_t02` and `session_hours_t03` of `docs/reference.md`). Every other duration is the Master Plan's working assumption (2 to 4 hours of Claude Code per session) plus about one hour of companion-thread review, tagged [assumed] (row `session_hours_assumed`), raised for T04 by what T02 and T03 showed of tasks that run on the box. Dates are UTC dates and shift as a block when a session slips; the gates are hard (D22) and close at the end of their UTC day (D48). The next step is marked with "<- next".

| step | what | who | projected effort | window (2026) | gate |
|---|---|---|---|---|---|
| T00 | Session 0, repository foundation | Claude Code + review | done | 11-17 | |
| docs PR | method documents, T01 handoff | planning thread + Max merge | done | 11-18 | |
| T01 | reference-build capture, `docs/install.md` draft | Claude Code + review | done (PR #3): 1.8 h measured, 3 h were projected | 11-18 | |
| docs PR | T01 closing packet, T01b handoff | T01 thread + Max merge | done (PR #4) | 11-18 | |
| T01b | drive swap, the installer's Wi-Fi test, fresh Ubuntu install, measurements, access for T02 | Max + thread, by hand | done: 1.5 h measured, 3 h were projected | 11-18 | |
| docs PR | T01b closing packet, T02 handoff | T01b thread + Max merge | done (PR #5) | 11-18 | |
| D39 | the dev venv on Python 3.12 | Max | done | 11-18 | |
| docs PR | T01b quick-add: O6, D39, block 9 | T01b thread + Max merge | done (PR #6) | 11-18 | |
| T02 | engine benchmark on the HWE stack, controls for V2, backend and manifest | Claude Code + Max (passphrase, permission, pushes) + review | done (PR #7): 10.1 h from the session's start to the pull request and 25.7 h to the merge, 11.2 h of them steps on the box | 11-18 to 11-19 | |
| docs PR | T02 closing packet, D49 to D61, T03 handoff | T02 thread + Max merge | done (PR #8) | 11-19 to 11-20 | |
| PR | T02 quick-add: one test freed from the calendar, D62 | T02 thread + Max merge | done (PR #9) | 11-20 | |
| T03 | phases 01 to 03, unlock over SSH, Wi-Fi as the only uplink (D40) | Claude Code + Max (aliases, Wi-Fi file, one discover, one unlock, the cable twice, the push) + review | done (PR #10): 5.0 h from the session's start to the pull request and 5.5 h to the merge; 9 h were projected | 11-20 | |
| docs PR | T03 closing packet, D63 to D73, T04 handoff | T03 thread + Max merge | this pull request | 11-20 | <- next |
| T04 | phases 04 and 05: the engine in its own namespace (D68), the models, the lineup's rates under the shipped governor | Claude Code 5 h + review 1.5 h + Max 0.5 h (one unlock, the push, the merge); about 1.5 h of the session are machine time on the box (41 minutes of download, 40 of cells) | 7 h | 11-20 to 11-25 | G1 11-25 |
| T05 | phase 06 KVM | Claude Code 4 h + review 1 h | 5 h | 11-27 to 11-28 | |
| T06 | phase 07 stacks and login, phase 08 | Claude Code 4 h + review 1 h | 5 h | 11-28 to 11-29 | |
| T06b | symbiont-ingest, Library gates | Claude Code 4 h + batch runs + review 1 h | 5 h plus machine time | 11-29 to 12-01 | |
| T07 | phase 09 security layers | Claude Code 4 h + review 1 h | 5 h | 12-01 | |
| T08 | phase 10 air-gap, verify, phase 12, Console skeleton | Claude Code 4 h + review 1 h + Max 2 h (wiped-drive install) | 7 h | 12-02 | G2 12-02 |
| T09 | Symbiont Console complete | Claude Code 6 h (two sittings) + review 1 h | 7 h | 12-03 to 12-04 | |
| T10 | Symbiont Companion | Claude Code 6 h (two sittings) + review 1 h | 7 h | 12-05 to 12-06 | |
| T11 | Companion packaging, usability pass | Claude Code 3 h + review 1 h | 4 h | 12-07 | |
| T12 | documentation first full draft, icon | Claude Code 4 h + review 1 h | 5 h | 12-08 | G3 12-09 (first-time user, 2 h) |
| T13 | hardening from Gate 3 | Claude Code 4 h + review 1 h | 5 h | 12-10 to 12-11 | |
| T14 | generic-hardware dry run | Claude Code 2 h + review 0.5 h | 2.5 h | 12-11 | |
| T15 | release v0.1.0 | Claude Code 3 h + review 1 h + Max 1 h | 5 h | 12-12 to 12-13 | G4 12-13 |
| buffer | slack for slips (the Plan's S16) | | | 12-14 to 12-17 | hard stop 12-17 |

Remaining projection after T03: 53 hours of Claude Code (T04 to T15), 13 hours of thread review, about 7 hours of Max's hands-on work (the unlock and the push of T04, the merges, the wiped-drive install at G2, the first-time user test at G3, the release), in the 23 days from 2026-11-20 to the release on 2026-12-13. Each code session has one companion thread. T03 closed on the first day of its window of four, so T04 can start on 2026-11-20, and Gate 1 can be met three or four days before its date; the windows from T05 on are kept as they were, and the days gained stay as slack against C1.
