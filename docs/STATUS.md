# STATUS: SymbiontOS

Updated 2026-11-22 (the T06 code session at its last commit: phases 07 and 08 built and run on the box, D92 applied, the pull request "T06: installer phases 07 and 08" after Max's check and push). This file is rewritten at the end of every session, never appended to, and stays under 200 lines; history belongs to `docs/decision_log.md`. Section 6 is the timeline map (D35) and is rewritten with every update. Dates are UTC dates (D48).

## 1. Where things stand

- `main` is at `e37d7bf` (PR #17, the T06 thread's second quick-add, D95 and D96), on `bc4b3e4` (PR #16, D93 and D94) and `c99d87b` (PR #15, the T05 closing packet). `task/T06` holds T06 from `803eb66` on, with `origin/main` merged in before its last commit (`8bb6c3a`). Built and merged: phases 00 to 06. Built on the branch: phases 07 and 08. Phases 09 to 12 are placeholders.
- Phase 07 as built (`docs/architecture.md`): per VM one compose project under `/opt/symbiont/stack`; nginx is the only service with a published port, on the VM's address, and admits a request with valid Basic credentials or a session Open WebUI confirms (D88); the trusted header with `<username>@vault.invalid` or `@studio.invalid` is set only on the sign-in from the name Basic established; Open WebUI shares its network with nginx alone (D91) and reaches Docling, SearXNG (Studio) and the engine's three ports through nginx; every image pinned by its amd64 manifest digest (D80), pulled in the Studio and carried into the Vault over the host and the isolated bridge, loaded, tested whole by a container's creation, tagged locally; the Vault pulls nothing; the first admin from the trusted header; every setting written and read back through Open WebUI's API, the retrieval template composed from the pinned default, one profile per chat tier with the system prompt and the legacy function calling (D92); Tether's route refused in the Vault (D89). Phase 08: the Vault's port 3000 and the Studio's 3001 on the LAN address by `systemd-socket-proxyd` units, no DNAT and no MASQUERADE (D83). Local Deep Research is left out (fallback item 4); `features.deep_research` stays in the schema and is reported as requested, not shipped.
- On the box (2026-11-22, 00:35:19 to 06:30:07 UTC, 115 records): `run/all` with phase 07 done in 305.6 s and 08 in 0.5 s, 01 to 06 in place, phase 04 unchanged (D90); every acceptance probe passed (login 401, 401, 200 with the admin and its address in both instances, D88's three probes 401, the known answer through Open WebUI, the test document converted, embedded, found and deleted in both, the Vault's three images with their pinned ids and no pull, 3000 and 3001 with nginx's challenge from the LAN and no answer from the router's side, the Vault reaching nothing beyond its bridge with its stack running); a second invocation in 20.9 s with 01 to 08 in place and no image moved; after the reboot and Max's unlock both stacks ran from the same containers with no step of the installer.
- Max's two looks: block A "RESULT: pass" both times. At the first, the Studio's first question ended in "Context size has been exceeded." (a request of 7447 tokens with Open WebUI's native tool calling, three tasks busy in the shared context of 8192; R16, C1). D92 put every profile into the legacy function calling; phase 07 wrote the four profiles in each VM and nothing else. At the second, in a private window, both instances showed the browser's dialog, then the chat page with no login form, and answered at the first attempt.
- R17 and R18 (reported): since the first look the Vault stored one answer and the Studio two; the engine's journal shows the Vault's answer given the slot in which a stopped request of the Studio's had left the same 124 tokens (cache_n 120), which bears on C11.
- Memory beside both running stacks (C12; `docs/runs/2026-11-22_T06/measurements.txt`): MemAvailable 50479693824 bytes on the host with the stacks idle; `deep-moe` answers in 73.436 s with 13081219072 bytes available while loaded (T05: 68.488 s); cell 4's tg128 11.16 ± 0.02 tok/s (T05: 11.31 ± 0.01); each VM about 9.9 GB available with its stack idle. Disk: 772472348672 bytes available on `/` after the run; each VM's disk about 15 GB allocated.
- Decided since the last update: D86 to D92 by the T06 thread (their entries come with its closing packet; D92 is applied on the branch), D93 to D96 on `main` (the window is the model's own, no chosen limits, the precision of the weights and the cache, a wait reports and ends nothing). The limits T06 sets are listed in `docs/sync_addenda/2026-11-22_T06_quick_add.md` and reopened by D94 for D93's task; this pull request is finished as its plan was approved.
- Not verified, in those words: whether the Vault's Docling conversion ran through the whole of the second cell (the record shows only that it was done when polled after it); the page's renewal of a session in the browser before the token ends (the thread's measurement, not run here); a cut during a carry and the classic image store (tests only); the avatar (the dev config has none); Tether's frontend; everything earlier sessions left unverified (the backend `cpu` and the `cuda` stop on a box, the optional entry `qwen3-32b`, the Wi-Fi-only boot and the forwarding path of T03, a stop and start of the Studio's network with its bridge sockets).
- Open questions: O9 and O10 (before T10), O11 (before T07), O14 (before T12), O15 (before T14), O16 (before T15). Concerns open: C1, C3, C4 (the run accepted the trusted header, the `.invalid` address and the first admin; for the thread to close), C5, C8, C10, C11, C12.

## 2. Next step (in order)

1. Max: the thread's check of `task/T06` before the push (qc §C), then `git push -u origin task/T06`; the session then opens the pull request "T06: installer phases 07 and 08" and stops.
2. The T06 thread: the review (qc §C, with D94's reading of every limit the pull request touches), the closing packet with the entries D86 to D92, the row, handoff and prompts of D93's task (before T06b), and the T06b handoff.
3. Max: merge by squash, then `git switch main && git pull`.
4. D93's task, then T06b, T07 and T08 from the box as T06 leaves it.
5. Gate 2 (2026-12-02) needs T06 to T08 and one install from a wiped drive, run by Max.

## 3. Blockers

- None.
- Hardware (C9, closed): after a power cut or a reboot the box waits for its passphrase in the initramfs; T06's reboot was unlocked over SSH from Max's terminal, and the engine, both VMs and both stacks came back by themselves.

## 4. Inputs owed

Facts and files that only a person can supply, each with its open question in `docs/decision_log.md` where it has one.

- Max's word on five earlier decisions that are in force and his to overrule: D65 (the governor), D67 (the history of PR #10 stays), D69 (amended by D93 and D95; one chat model loaded at a time, the prompt cache off), the first line of D73, and D76.
- For T06b: the five Library test documents (one Physical Review two-column paper, one scanned textbook chapter, one born-digital textbook chapter, one arXiv `.tex` with custom macros, one EPUB), supplied outside git. The T06 thread reads the five model files of D81 and D82 at their sources.
- For D93's task: Max's choices where two real limits compete (D94, point 3), put to him with the numbers of both.
- O16: whether the message of `1e12e94`, which carries the two tokens of T03's finding F1, stays as it is (the thread's input: keep).
- Three answers the T03 thread asked Max for and did not get (`docs/install.md`, "Findings of T03", item 5); none blocks the next task.
- O14: a CUDA archive pinned unseen, or no CUDA path in v0.1 (the T12 handoff thread with Max).
- O11: whether v0.1 accepts SSH from the router's side (the T07 handoff thread with Max).
- O9 and O10: the Companion's discovery in a Qubes qube, and the TPM enrolment's passphrase (the T10 handoff thread with Max).
- The unredacted originals in the dev qube, T02's (`~/symbiont-archive/bench-2026-11-k9-fetched/`), T03's, T04's, T05's and T06's (`~/symbiont-archive/t03-fetched/` to `~/symbiont-archive/t06-fetched/`): Max keeps or deletes them; they hold the login, the host name and the box's addresses and never enter the repository.
- Exam and commencement dates when they are known (C1).
- For T10: a fresh second Fedora AppVM for the Qubes-mode test.
- For T12: the Janus engraving file; what T01b left unrecorded (`docs/install.md`, "Findings of T01b").
- For T15: the signing key for the release checksums.

## 5. Green tests

`cd installer && ../.venv/bin/python -m pytest -q`: 852 passed (568 subtests) at the head of `task/T06` in the dev qube under Python 3.12.16 on 2026-11-22: 714 (425) at `e6c8f73` (row `tests_at_main`; `main` has moved by documents only since) plus 138 new tests (143 subtests); none skipped, deleted or marked as expected to fail. `ruff check .` and `ruff format --check .` clean; `scripts/check-compose.py --render-only` passes both stack templates; `docker compose config` on them is CI's step on the pull request.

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
| docs PR | T05 closing packet, D80 to D85, T06 handoff | T05 thread + Max merge | done (PR #15) | 11-21 | |
| docs PR | T06 quick-adds: D93 (the window is the model's own), D94 (no chosen limits), D95 (precision), D96 (a wait reports) | T06 thread + Max merge | done (PRs #16 and #17) | 11-22 | |
| T06 | phase 07 stacks and login, phase 08 by socket proxies (D82, D83), D92 | Claude Code + Max (the plan's approval in two rounds, two looks in the browser, one unlock, the check and the push) + review 1 h | in review: the session from 2026-11-21 20:58 UTC, its records on the box 2026-11-22 00:35 to 06:30 UTC with Max's two looks and the thread's R16 to R18 between them; 5 h were projected | 11-21 to 11-22 | <- next (Max's check and push, then the pull request) |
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

Remaining projection after T06: 41 hours of Claude Code (T06b to T15), about 9.5 hours of thread review, D93's task, whose row and projection come with the T06 thread's closing packet, and Max's hands-on work (the merges, his steps inside the sessions, the wiped-drive install at G2, the first-time user test at G3, the release), in the 21 days from 2026-11-22 to the release on 2026-12-13. T06's session ran from 2026-11-21 20:58 UTC to its last commit on 2026-11-22; its span holds Max's two looks and the thread's three revisions between them. The windows from T06b on are kept as they were, so the days gained are slack against C1 and D93's task.
