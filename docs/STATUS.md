# STATUS: SymbiontOS

Updated 2026-11-21 (the T05 code session: phase 06 is built and run on the box, the pull request "T05: installer phase 06" is opened after Max's check and push, T05 is in review). This file is rewritten at the end of every session, never appended to, and stays under 200 lines; history belongs to `docs/decision_log.md`. Section 6 is the timeline map (D35) and is rewritten with every update. Dates are UTC dates (D48).

## 1. Where things stand

- `main` is at `883c0cb`, the squash merge of PR #13 (the T04 closing packet, D74 to D79, the T05 handoff), on `66da33d` (T04). `task/T05` holds T05 on top of it: phase 06 of the installer, its tests, the dev driver's T05 list and the run folder `docs/runs/2026-11-21_T05/`. The record of the session is its section of `docs/decision_log.md` (2026-11-21).
- Built and merged so far: phases 00 to 05 (`docs/architecture.md`). Built in review: phase 06. Phases 07 to 12 are placeholders.
- Phase 06 as built (`docs/architecture.md`, "06 kvm"): the eight host packages without recommends; libvirt's default network removed; the Vault on an isolated network without a forward element, refused in four places before and after it is defined, and the Studio on a NAT network, each with one static reservation and no range; the bridges' part `/etc/symbiont/nftables.d/06-bridges.nft` with the guard first in the input chain; the base image from the pinned cloud image of D77 (Docker with compose v2, pandoc, python3-venv); per VM a 40 GiB overlay, its own host key known before the first connection, the host's login key; two hardened domains (Q35, virtio only, no USB controller, no balloon, memory locked and not shared, BIOS, no display), autostarted; the engine's three ports on each bridge's gateway address through sockets of their own and proxies joined to the engine's namespaces (D68).
- On the box (2026-11-21, 02:51:53 to 04:06:20 UTC, 91 records): `run/all` gave 00 done, 01 in place, 02 done (`/etc/nftables.conf` only, the include line), 03 to 05 in place, 06 done in 167.1 s, 07 "not implemented yet"; the second invocation 01 to 06 in place in 16.1 s with nothing fetched and no VM restarted; both VMs answered SSH by key, 200 on `/health` and 401 on `/v1/models` from inside on the three ports; the Vault reached nothing beyond its bridge, also with a default route added for the probe; the Studio reached the internet; from the dev link no engine port answered on a gateway address (the thread's block, run by Max: RESULT: pass); after the reboot and Max's unlock both VMs ran and answered with no step of the installer.
- The lineup beside the two running VMs: deep-moe answered its known answer in 68.488 s with MemAvailable 13023416320 bytes while it was loaded; cell 4's tg128 11.31 ± 0.01 tok/s against T04's 11.34 ± 0.05 (`measurements.txt`).
- The install of the eight packages upgraded systemd's 11 phased packages from 255.4-1ubuntu8.18 to 255.4-1ubuntu8.19 under the running engine, accepted by the thread before `run/all`; the engine's units kept running through it (`probe-engine-through-upgrade.txt`).
- The box as T05 left it, for T06: phases 00 to 06 done; both domains running and autostarted; 802242871296 bytes available on `/` (`probe-final-state.txt`); the engine with `fast` loaded; reached as `ssh symbiont-box-lan`; the unlock after a boot is block 11 of `docs/dev_link.md`.
- Findings of T05 for the thread (decision log, 2026-11-21, "Reported for the thread"): the two disks, the base, the cloud image and the models come to 214340777728 bytes, above the preflight's provisional floor of 200 GB (D54's to change); no `<memtune>` limit beside `<locked/>` (T07); BIOS, no Secure Boot; the order of `nft list tables` differs across a reboot with the same table; the record step's fix `d090989`.
- Decided by this session: nothing (no decision number; the 21 defaults are D75's, approved by name in the plan review, answer A1).
- Not verified, in those words: a cut during the base's build (the `.part` path); a resumed download of the cloud image; a stop and start of the Studio's network with its bridge sockets (T08's toggle); the removal of an unselected role's bridge units on the box (tests only); everything earlier sessions left unverified (the backend `cpu` and the `cuda` stop on a box, the optional entry `qwen3-32b`, the Wi-Fi-only boot and the forwarding path of T03).
- Open questions: O9 and O10 (before T10), O11 (before T07), O13 (before T06), O14 (before T12), O15 (before T14), O16 (before T15). Concerns open: C1, C3, C4, C5, C8, C10, C11, C12 (T05 measured what C12 asks; the thread's to close).

## 2. Next step (in order)

1. Max: the thread's check of the head of `task/T05`, then `git push -u origin task/T05`; the session then opens the pull request "T05: installer phase 06" and stops.
2. The T05 thread: the review (qc §C) of the pull request and of the findings in the decision log; the closing packet with the T06 handoff.
3. Max: merge by squash, then `git switch main && git pull` and the test run in the dev qube.
4. T06 (phase 07 stacks and login, phase 08) from the box as T05 left it.
5. Gate 2 (2026-12-02) needs T05 to T08 and one install from a wiped drive, run by Max.

## 3. Blockers

- None.
- Hardware (C9, closed): after a power cut or a reboot the box waits for its passphrase in the initramfs; T05's reboot was unlocked over SSH from Max's terminal, and the engine and both VMs came back by themselves.

## 4. Inputs owed

Facts and files that only a person can supply, each with its open question in `docs/decision_log.md` where it has one.

- The test run in the dev qube at the head of `task/T05` and `xmllint --version` there (the thread's check before the push); CI's first run on the branch.
- Max's word on D76, and on four earlier decisions that are in force and his to overrule: D65 (the governor), D67 (the history of PR #10 stays), D69 (one chat model loaded at a time, the prompt cache off) and the first line of D73.
- O16: whether the message of `1e12e94`, which carries the two tokens of T03's finding F1, stays as it is (the thread's input: keep).
- Three answers the T03 thread asked Max for and did not get (`docs/install.md`, "Findings of T03", item 5); none blocks T06.
- O13: who adds the projector files to the frozen manifest; and the D30 model list with sha256, which is T06's input since D76 (both for the T06 handoff thread with Max).
- O14: a CUDA archive pinned unseen, or no CUDA path in v0.1 (the T12 handoff thread with Max).
- O11: whether v0.1 accepts SSH from the router's side (the T07 handoff thread with Max); T05's `probe/router-side` answered.
- O9 and O10: the Companion's discovery in a Qubes qube, and the TPM enrolment's passphrase (the T10 handoff thread with Max).
- The unredacted originals in the dev qube, T02's (`~/symbiont-archive/bench-2026-11-k9-fetched/`), T03's (`~/symbiont-archive/t03-fetched/`), T04's (`~/symbiont-archive/t04-fetched/`) and T05's (`~/symbiont-archive/t05-fetched/`): Max keeps or deletes them; they hold the login, the host name and the box's addresses and never enter the repository.
- Exam and commencement dates when they are known (C1).
- For T06b: the five Library test documents (one Physical Review two-column paper, one scanned textbook chapter, one born-digital textbook chapter, one arXiv `.tex` with custom macros, one EPUB), supplied outside git.
- For T10: a fresh second Fedora AppVM for the Qubes-mode test.
- For T12: the Janus engraving file; what T01b left unrecorded (`docs/install.md`, "Findings of T01b").
- For T15: the signing key for the release checksums.

## 5. Green tests

`cd installer && ../.venv/bin/python -m pytest -q`: 714 passed (425 subtests) in the dev qube on `task/T05` on 2026-11-21, 589 (364) at `main` plus 125 (61); none skipped, deleted or marked as expected to fail. `ruff check .` and `ruff format --check .` clean; shellcheck clean. The XML tests run `xmllint` (libxml 2.12.10 in the qube; CI installs `libxml2-utils` where it is missing, D75 item 2). CI has not run on the branch yet.

## 6. Timeline map (D35; rewritten with every update)

Projection, not measurement, except the rows marked done (rows `session_hours_t01`, `session_hours_t01b`, `session_hours_t02`, `session_hours_t03` and `session_hours_t04` of `docs/reference.md`). Every other duration is the Master Plan's working assumption (2 to 4 hours of Claude Code per session) plus about one hour of companion-thread review, tagged [assumed] (row `session_hours_assumed`). A session's span holds Max's waits. Dates are UTC dates and shift as a block when a session slips; the gates are hard (D22) and close at the end of their UTC day (D48). The next step is marked with "<- next".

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
| docs PR | T04 closing packet, D74 to D79, T05 handoff | T04 thread + Max merge | done (PR #13) | 11-20 to 11-21 | |
| T05 | phase 06 KVM: the two networks and VMs, the bridges' part of the ruleset, the engine's ports on the bridges (D78) | Claude Code + Max (the plan's approval, one answer, one block in the qube, one unlock, the check and the push) + review 1.5 h | the session from 00:05 UTC, the run on the box 02:51:53 to 04:06:20 UTC; in review | 11-21 | <- next (the review) |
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

Remaining projection after T05's session: 44 hours of Claude Code (T06 to T15), about 12 hours of thread review (T05's included), and Max's hands-on work (the merges, the wiped-drive install at G2, the first-time user test at G3, the release), in the 22 days from 2026-11-21 to the release on 2026-12-13. T05's session ran on the first day of its window; T06 can start as soon as T05 is merged, and the windows from T06 on are kept as they were, so the days gained are slack against C1. The span of T05 from the session's start to the pull request and to the merge is the thread's row `session_hours_t05`.
