# STATUS: SymbiontOS

Updated 2026-11-20 (the T04 companion thread's closing packet: T04 is merged as `66da33d`, Gate 1 is met by the record, and T05 is handed over). This file is rewritten at the end of every session, never appended to, and stays under 200 lines; history belongs to `docs/decision_log.md`. Section 6 is the timeline map (D35) and is rewritten with every update. Dates are UTC dates (D48).

## 1. Where things stand

- `main` is at `66da33d`, the squash merge of PR #12 (T04: installer phases 04 and 05), plus this docs pull request (the T04 closing packet, D74 to D79). 589 tests pass on it (364 subtests; row `tests_at_main`); CI on `66da33d` is green.
- Built and merged so far: phases 00 to 05 of the installer (`docs/architecture.md`), the dev driver with the lists of T03 and T04, the engine benchmark of T02 with the frozen manifest. Phases 06 to 12 are placeholders.
- The engine as it runs on the box (D68, D69): the router `symbiont-llm.service` for the chat models, one at a time, the embeddings server and the reranker, each in a network namespace of its own; `systemd-socket-proxyd` carries the three key-checking ports to sockets on the host's loopback (8081, 8082, 8083); the key is made per install and reaches each unit as a systemd credential. The six default models are on the box (119230212864 bytes), each answered its known-answer request, and after a reboot and the unlock the engine comes back by itself with `fast` loaded on the GPU.
- The review of T04: 11 of 11 acceptance items with 2 fixes (a test whose verdict depended on the machine; two false positives of CI's scanner, ignored under D74). The look held except in two places: the download took 18.2 minutes where 30 to 50 were expected, and flash attention on the CPU at 14 threads does not repeat the order of T02's cells at 4 threads. The record is the T04 thread's closing packet in `docs/decision_log.md`.
- The lineup's rates under the shipped governor (row `t04_lineup_rates`): Fast 13.57 tok/s, Deep 2.58, Deep MoE 11.34 with flash attention off, the state it ships with (12.11 with it on).
- Gate 1 (2026-11-25) is met by the record on 2026-11-20: phases 00 to 05 from `bootstrap.sh` (01 to 03 in T03's run, 04 and 05 in T04's), a model answering through the authenticated engine, the reboot with the unlock over SSH and the engine back by itself. Not shown, and Gate 2's: phases 00 to 05 in one run from a wiped drive.
- The box as T04 left it, for T05: row `k9_state_before_t05`. Phases 00 to 05 done; 807510806528 bytes available on `/`; no bridge socket, the ruleset as phase 02 wrote it; reached as `ssh symbiont-box-lan`; the unlock after a boot is block 11 of `docs/dev_link.md`.
- Decided by this packet: D74 (a proven false positive of the scanner is ignored by an entry of `.gitleaksignore` in the form `file:rule:line`; Max's), D75 (the defaults T05 may add, and three things outside phase 06 it may touch), D76 (the D30 models go with T06, not into T05's base image), D77 (the VM base image starts from the pinned Ubuntu cloud image of the build `release-20261017`), D78 (the row T05 refined), D79 (three lines of the checklist).
- Not verified, in those words: a resumed or restarted download on the box; the backend `cpu` and the `cuda` stop on a box; the optional entry `qwen3-32b`; the Wi-Fi-only boot and the forwarding path that T03 left unverified; whether `deep-moe` loads and answers at its rate beside two running VMs (C12, T05 measures it); everything of T05's inputs that the thread read and did not run (`docs/reference.md`, "Inputs of T05": no VM was booted).
- Open questions: O9 and O10 (before T10), O11 (before T07), O13 (before T06), O14 (before T12), O15 (whether `auto` falls back to `cpu`, before T14), O16 (the message of the squash commit `1e12e94`, before T15). Concerns open: C1, C3, C4, C5, C8, C10, C11, C12.

## 2. Next step (in order)

1. Max: merge this docs pull request by squash, then `git switch main && git pull` and the test run in the dev qube; 589 passed (364 subtests) is the line to expect.
2. Max: say whether D76 stands (it changes a clause of a locked section of the spec; in force with the merge unless he says otherwise).
3. Max: open the T05 companion thread with `docs/prompts/T05_companion.md`, then create `task/T05` from `main` and start the code session with `docs/prompts/T05_claude_code.md`.
4. The T05 thread: the plan review (qc §B), the check before the push, the probe from the dev link, the review (qc §C), the closing packet with the T06 handoff.
5. Gate 2 (2026-12-02) needs T05 to T08 and one install from a wiped drive, run by Max.

## 3. Blockers

- None.
- Hardware (C9, closed): after a power cut the box waits for its passphrase in the initramfs; the unlock works over SSH on the LAN from Max's terminal, and the engine comes back by itself after it.

## 4. Inputs owed

Facts and files that only a person can supply, each with its open question in `docs/decision_log.md` where it has one.

- Max's word on D76, and on four earlier decisions that are in force and his to overrule: D65 (the governor), D67 (the history of PR #10 stays), D69 (one chat model loaded at a time, the prompt cache off) and the first line of D73.
- O16: whether the message of `1e12e94`, which carries the two tokens of T03's finding F1, stays as it is (the thread's input: keep).
- The test run in the dev qube at the head of `main` after this merge, and `xmllint --version` there (the T05 thread's prompt has a field for each).
- Three answers the T03 thread asked Max for and did not get (`docs/install.md`, "Findings of T03", item 5); none blocks T05.
- O13: who adds the projector files to the frozen manifest; and the D30 model list with sha256, which is T06's input since D76 (both for the T06 handoff thread with Max).
- O14: a CUDA archive pinned unseen, or no CUDA path in v0.1 (the T12 handoff thread with Max).
- O11: whether v0.1 accepts SSH from the router's side (the T07 handoff thread with Max).
- O9 and O10: the Companion's discovery in a Qubes qube, and the TPM enrolment's passphrase (the T10 handoff thread with Max).
- The unredacted originals in the dev qube, T02's (`~/symbiont-archive/bench-2026-11-k9-fetched/`), T03's (`~/symbiont-archive/t03-fetched/`) and T04's (`~/symbiont-archive/t04-fetched/`, 92 files): Max keeps or deletes them; they hold the login, the host name and the box's addresses and never enter the repository.
- Exam and commencement dates when they are known (C1).
- For T06b: the five Library test documents (one Physical Review two-column paper, one scanned textbook chapter, one born-digital textbook chapter, one arXiv `.tex` with custom macros, one EPUB), supplied outside git.
- For T10: a fresh second Fedora AppVM for the Qubes-mode test.
- For T12: the Janus engraving file; what T01b left unrecorded (`docs/install.md`, "Findings of T01b").
- For T15: the signing key for the release checksums.

## 5. Green tests

`cd installer && ../.venv/bin/python -m pytest -q`: 589 passed (364 subtests) on `main` at `66da33d` in CI under Python 3.12 and in the T04 thread's worktree at `ff398f9`, whose tree is the tree of `66da33d`, on 2026-11-20 (row `tests_at_main`); the dev qube's run at that commit is owed (§4). `ruff check .` and `ruff format --check .` clean; shellcheck and the compose check clean; gitleaks green with two findings ignored by `.gitleaksignore` (D74). This packet changes documents only, and the shape tests of the documents pass with it.

## 6. Timeline map (D35; rewritten with every update)

Projection, not measurement, except the rows marked done (rows `session_hours_t01`, `session_hours_t01b`, `session_hours_t02`, `session_hours_t03` and `session_hours_t04` of `docs/reference.md`). Every other duration is the Master Plan's working assumption (2 to 4 hours of Claude Code per session) plus about one hour of companion-thread review, tagged [assumed] (row `session_hours_assumed`); T05 is projected by its handoff's scope. A session's span holds Max's waits, which in T04 were the larger part. Dates are UTC dates and shift as a block when a session slips; the gates are hard (D22) and close at the end of their UTC day (D48). The next step is marked with "<- next".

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
| docs PR | T03 closing packet, D63 to D73, T04 handoff | T03 thread + Max merge | done (PR #11) | 11-20 | |
| T04 | phases 04 and 05: the engine in its own namespace (D68), the models, the lineup's rates under the shipped governor | Claude Code + Max (one unlock, the check and two pushes, the merge) + review | done (PR #12): 13.2 h from the session's start to the pull request and 13.8 h to the merge, 10.1 h of them two waits for Max; 7 h were projected | 11-20 | G1 11-25: met by the record on 11-20 |
| docs PR | T04 closing packet, D74 to D79, T05 handoff | T04 thread + Max merge | this pull request | 11-20 to 11-21 | |
| T05 | phase 06 KVM: the two networks and VMs, the bridges' part of the ruleset, the engine's ports on the bridges (D78) | Claude Code 6 h + Max (the plan's approval, one unlock, one block in the qube, the check and the push, the merge) + review 1.5 h | 7.5 h plus Max's waits | ready from 11-21; at the latest 11-27 to 11-28 | <- next |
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

Remaining projection after T04: 50 hours of Claude Code (T05 to T15), 12 hours of thread review, about 7 hours of Max's hands-on work (the approvals, unlocks and merges, the block in the qube for T05, the wiped-drive install at G2, the first-time user test at G3, the release), in the 23 days from 2026-11-20 to the release on 2026-12-13. Each code session has one companion thread. T04 closed on the first day of its window, five days before Gate 1's date; T05 can start at once, the windows from T06 on are kept as they were, and the days gained are slack against C1.
