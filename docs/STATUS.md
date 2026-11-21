# STATUS: SymbiontOS

Updated 2026-11-21 (the T05 companion thread's closing packet: PR #14 reviewed with no fix and merged, D80 to D85, O13 closed, the T06 handoff). This file is rewritten at the end of every session, never appended to, and stays under 200 lines; history belongs to `docs/decision_log.md`. Section 6 is the timeline map (D35) and is rewritten with every update. Dates are UTC dates (D48).

## 1. Where things stand

- `main` is at `e6c8f73`, the squash merge of PR #14 (T05: installer phase 06), on `883c0cb`; this packet's docs pull request follows it. Built and merged: phases 00 to 06 (`docs/architecture.md`). Phases 07 to 12 are placeholders.
- Phase 06 as built: the eight host packages without recommends; libvirt's default network removed; the Vault on an isolated network without a forward element, refused in code before and after the network is defined, and the Studio on a NAT network, each with one static reservation; the bridges' part of the ruleset with the guard first in the input chain; the base image from the pinned cloud image of D77; per VM a 40 GiB overlay, its own host key known before the first connection, the host's login key; two hardened domains, autostarted; the engine's three ports on each bridge's gateway address through socket proxies (D68).
- On the box (2026-11-21, 02:51:53 to 04:06:20 UTC, 91 records): phase 06 done in 167.1 s; a second invocation in 16.1 s with nothing fetched and no VM restarted; both VMs answered SSH by key and reached the engine's three ports with 200 and 401; the Vault reached nothing beyond its bridge, also with a default route added for the probe; the Studio reached the internet; from the dev link no engine port answered on a gateway address; after the reboot and Max's unlock both VMs ran with no step of the installer.
- The review of PR #14 (the T05 thread's section of the decision log): acceptance 10 of 10, no fix; CI green on the branch and on `main`. Four findings that asked for no fix: a sentence of the session's record on what the Studio gets from the Vault's port 22 (the answer is "no answer" or "refused" by the order the tables were made in, and neither comes from the Vault VM); the sum of phase 06's limits (19800 s, not 12000 s; row `vm_limits_s` corrected); seven made-up test values outside the documentation ranges (D84, T06's first commit); one sentence of the body.
- Memory beside the two idle VMs (C12, open until T06): they cost 24.91 GiB; `deep-moe` answers in 68.488 s against 62.528 s without them, with 12.13 GiB of MemAvailable while loaded; cell 4's tg128 is 11.31 ± 0.01 tok/s against 11.34 ± 0.05. MemAvailable counts the model's cached pages, and the record has no swap figure; T06's memory probe gains both (rows `t05_vm_memory`, `t05_deep_moe_beside_vms`).
- Disk: at their full size the two disks, the base and the cloud image take 95.11 GB, with the models 214.34 GB, above the preflight's provisional floor of 200 GB; the floor is set by a decision after T07 (row `min_free_disk_bytes`).
- The box as T05 left it, for T06: phases 00 to 06 done; both domains running and autostarted; 802242871296 bytes available on `/`; the engine with `fast` loaded; reached as `ssh symbiont-box-lan`; the unlock after a boot is block 11 of `docs/dev_link.md`.
- Decided by this packet: D80 (T06's defaults and pins by name in the plan review), D81 (the projector files enter the manifest in T06b; closes O13), D82 (the rows T06 and T06b refined: the layout service and the formula model move to T06b, Docling's models come inside its image), D83 (phase 08 by socket proxies, no DNAT and no MASQUERADE; changes a clause of spec §7.1), D84 (made-up test values from the documentation ranges), D85 (a batch option for the two small servers, so that a retrieval chunk passes).
- Not verified, in those words: D83's proxies against a VM (read, not run; the T06 plan review runs them); libvirt's rules as loaded on the box; the swap in use while `deep-moe` was loaded; a cut during the base's build; a resumed download of the cloud image; a stop and start of the Studio's network with its bridge sockets (T08's toggle); everything earlier sessions left unverified (the backend `cpu` and the `cuda` stop on a box, the optional entry `qwen3-32b`, the Wi-Fi-only boot and the forwarding path of T03).
- Open questions: O9 and O10 (before T10), O11 (before T07), O14 (before T12), O15 (before T14), O16 (before T15). Concerns open: C1, C3, C4, C5, C8, C10, C11, C12.

## 2. Next step (in order)

1. Max: merge this docs pull request by squash, then `git switch main && git pull`.
2. Max: open the T06 companion thread with `docs/prompts/T06_companion.md`, which has a field for his word on D81, D82 and D83; then create `task/T06` from `main` and start the code session with `docs/prompts/T06_claude_code.md`.
3. The T06 thread: the plan review with every pin read at its registry (D80), its two blocks for Max, the review (qc §C), the closing packet with the T06b handoff.
4. T06b, T07 and T08 from the box as T06 leaves it.
5. Gate 2 (2026-12-02) needs T06 to T08 and one install from a wiped drive, run by Max.

## 3. Blockers

- None.
- Hardware (C9, closed): after a power cut or a reboot the box waits for its passphrase in the initramfs; T05's reboot was unlocked over SSH from Max's terminal, and the engine and both VMs came back by themselves.

## 4. Inputs owed

Facts and files that only a person can supply, each with its open question in `docs/decision_log.md` where it has one.

- Max's word on D81, D82 and D83, which are in force with his merge of this packet, and on five earlier decisions that are in force and his to overrule: D65 (the governor), D67 (the history of PR #10 stays), D69 (one chat model loaded at a time, the prompt cache off), the first line of D73, and D76.
- For T06: his look in the dev qube's browser at both instances (step 4 of the handoff's run), and one unlock after the reboot.
- For T06b: the five Library test documents (one Physical Review two-column paper, one scanned textbook chapter, one born-digital textbook chapter, one arXiv `.tex` with custom macros, one EPUB), supplied outside git. The T06 thread reads the five model files of D81 and D82 at their sources.
- O16: whether the message of `1e12e94`, which carries the two tokens of T03's finding F1, stays as it is (the thread's input: keep).
- Three answers the T03 thread asked Max for and did not get (`docs/install.md`, "Findings of T03", item 5); none blocks T06.
- O14: a CUDA archive pinned unseen, or no CUDA path in v0.1 (the T12 handoff thread with Max).
- O11: whether v0.1 accepts SSH from the router's side (the T07 handoff thread with Max).
- O9 and O10: the Companion's discovery in a Qubes qube, and the TPM enrolment's passphrase (the T10 handoff thread with Max).
- The unredacted originals in the dev qube, T02's (`~/symbiont-archive/bench-2026-11-k9-fetched/`), T03's (`~/symbiont-archive/t03-fetched/`), T04's (`~/symbiont-archive/t04-fetched/`) and T05's (`~/symbiont-archive/t05-fetched/`): Max keeps or deletes them; they hold the login, the host name and the box's addresses and never enter the repository.
- Exam and commencement dates when they are known (C1).
- For T10: a fresh second Fedora AppVM for the Qubes-mode test.
- For T12: the Janus engraving file; what T01b left unrecorded (`docs/install.md`, "Findings of T01b").
- For T15: the signing key for the release checksums.

## 5. Green tests

`cd installer && ../.venv/bin/python -m pytest -q`: 714 passed (425 subtests) at `e6c8f73`: CI on `main` under CPython 3.12.16 and the T05 thread's worktree under Python 3.12.3 at `3f1b1b6`, whose tree is the tree of `e6c8f73`, both on 2026-11-21; none skipped, deleted or marked as expected to fail. `ruff check .` and `ruff format --check .` clean; shellcheck clean; CI's two jobs green on `e6c8f73`. This packet changes documents only, and the suite with the documents' shape tests passes on its branch.

## 6. Timeline map (D35; rewritten with every update)

Projection, not measurement, except the rows marked done (rows `session_hours_t01`, `session_hours_t01b`, `session_hours_t02`, `session_hours_t03`, `session_hours_t04` and `session_hours_t05` of `docs/reference.md`). Every other duration is the Master Plan's working assumption (2 to 4 hours of Claude Code per session) plus about one hour of companion-thread review, tagged [assumed] (row `session_hours_assumed`). A session's span holds Max's waits. Dates are UTC dates and shift as a block when a session slips; the gates are hard (D22) and close at the end of their UTC day (D48). The next step is marked with "<- next".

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
| T05 | phase 06 KVM: the two networks and VMs, the bridges' part of the ruleset, the engine's ports on the bridges (D78) | Claude Code + Max (the plan's approval, one answer, one block in the qube, one unlock, three runs of the check and the push, the merge) + review | done (PR #14): 9.5 h from the session's start to the pull request and 13.6 h to the merge, 5.3 h of them the thread's check before the push and Max's runs of it; 5 h were projected | 11-21 | |
| docs PR | T05 closing packet, D80 to D85, T06 handoff | T05 thread + Max merge | | 11-21 | <- next (Max's merge) |
| T06 | phase 07 stacks and login, phase 08 by socket proxies (D82, D83) | Claude Code 4 h + Max (the plan's approval, one block with a look in the browser, one unlock, the check and the push) + review 1 h | 5 h | 11-28 to 11-29; ready, and can start once this packet is merged | |
| T06b | symbiont-ingest, the layout service and the models of D82, the projector files of D81, Library gates | Claude Code 5 h + batch runs + review 1 h | 6 h plus machine time | 11-29 to 12-01 | |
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

Remaining projection after T05: 45 hours of Claude Code (T06 to T15; T06b carries one hour more since D82), about 10.5 hours of thread review, and Max's hands-on work (the merges, his steps inside the sessions, the wiped-drive install at G2, the first-time user test at G3, the release), in the 22 days from 2026-11-21 to the release on 2026-12-13. T05 was merged on the day its session ran; T06 is ready, and the windows from T06 on are kept as they were, so the days gained are slack against C1. The spans of the done sessions hold their waits: T05's largest was the thread's check before the push.
