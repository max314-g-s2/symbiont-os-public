# STATUS: SymbiontOS

Updated 2026-11-20 (the T04 code session: phases 04 and 05 built and run on the K9; its pull request "T04: installer phases 04 and 05" is in review). This file is rewritten at the end of every session, never appended to, and stays under 200 lines; history belongs to `docs/decision_log.md`. Section 6 is the timeline map (D35) and is rewritten with every update. Dates are UTC dates (D48).

## 1. Where things stand

- `main` is at `b6a85c3`, the squash merge of PR #11 (the T03 thread's closing packet, D63 to D73). The branch `task/T04` carries T04 in the commits its pull request lists; with it 589 tests pass (364 subtests), the 451 of `main` plus 138.
- T04 built (`docs/architecture.md`, phases 04 and 05):
  - Phase 04: `auto` resolved to a backend after phase 01's packages (D50; `sycl` refused by the loader, `cuda` stops before a download, O14); `libgomp1` after a simulation; the pinned release archive by size and sha256 (D52), unpacked with tarfile's `data` filter and its version read as the engine's account; the key made per install into `/etc/symbiont/secrets/engine-api-key` (root 0600) and masked by the installer's redactor from the moment it is read or made; nine units checked by `systemd-analyze verify --recursive-errors=one` before install.
  - The engine (D68, D69): the router `symbiont-llm.service` with `--models-preset`, `--models-max 1` and no model option, the embeddings server and the reranker, each in a network namespace of its own (`PrivateNetwork=yes`), shared only with its `systemd-socket-proxyd` service, whose socket listens on `127.0.0.1` (8081, 8082, 8083); the key reaches each engine as a systemd credential; the sandbox is one table in `engine.py`; a unit counts as started when its own `/health` answers inside its namespace.
  - Phase 05: the default lineup of D71 (an empty `models` list selects the six default entries; an unknown name is a config error), the place per entry (D50), one thread per physical core on the CPU; resumable downloads with sha256, a record of verified files so no run hashes 119 GB again; the preset INI of D69; the known-answer request per chat entry, the embedding and the rerank checks.
  - `defaults.py`: the 25 names of D70 approved by the T04 thread, each with value and source in the decision log's T04 section and a [traced] row in `docs/reference.md`; `ENGINE_CPU_FLASH_ATTN` is `off` since the eight cells (below). The config schema changed in one thing only: `sycl` left `backend`. `models.json` is untouched.
  - `scripts/dev_install.py`: the task option `--task T03|T04`, T04's committed list of 68 steps, the box side's `engine` commands; the key is masked on the box before any output leaves it.
- What ran on the box on 2026-11-20 from 15:49:53 to 22:12:07 UTC (`docs/runs/2026-11-20_T04/commands.jsonl`, 95 record lines; the wait for the unlock from 16:53:03 to 22:12:03):
  - `bootstrap.sh --phase all`: 00 done, 01 to 03 "already in place, nothing to do", 04 done (vulkan from `auto`, libgomp1 14.2.0-4ubuntu2~24.04.1, the archive fetched and checked, build 12359, the key created, the codes 401, 401, 200, the namespace probe ok), 05 done (six files, 119230212864 bytes fetched, the preset, the two servers, every known answer "Paris", one embedding of 1024 dimensions, the reranker's top score at index 0), 06 "not implemented yet".
  - The second invocation: 04 and 05 "already in place, nothing to do", 0 bytes fetched, the archive not fetched, the key file's stat line unchanged.
  - The namespace probe: three engine namespaces, each equal to its proxy's and none the host's; from the host's namespace every engine port refuses but the three proxy sockets; the router's instance port answers inside its namespace without the key.
  - The eight cells of D65 and D69 under the `performance` governor (`cells.txt`); the CPU presets' flash attention moved to `off` by the handoff's rule (commit `bddf88c`), phase 05 ran again and changed the preset only.
  - The reboot: the initramfs answered with the host key phase 03 reported; Max unlocked from his own terminal; after the boot the six units came back by themselves and `/v1/models` answers 200 with the key and 401 without and with a wrong key, with no step of the installer; fast answers "Paris" and its weights sit on the GPU.
- The box as T04 leaves it, for T05:
  - Ubuntu Server 24.04.5 on `7.0.0-43-generic`; mesa-vulkan-drivers 25.2.8-0ubuntu0.24.04.5, systemd 255.4-1ubuntu8.18, libgomp1 14.2.0-4ubuntu2~24.04.1; 11 systemd packages kept back by Ubuntu's phasing.
  - Phases 00 to 05 done; the engine running with `fast` loaded on the GPU; `symbiont-llm.service`, `symbiont-llm-embed.service`, `symbiont-llm-rerank.service` and their three sockets enabled; the three proxies started by their sockets.
  - `/opt/symbiont-llm` 136201449 bytes, `/srv/symbiont/models` 119230212864 bytes, `/var/cache/symbiont-llm` 2392000 bytes; 807510806528 bytes available on `/` (`probe-final-state.txt`).
  - The dev tree at `/opt/symbiont/tree` (the commit `bddf88c`) and the dev `config.json` under `/opt/symbiont`, root only (D33); no nftables rule and no config value changed by T04; no bridge socket.
  - Reached as `ssh symbiont-box-lan`; the router side `ssh symbiont-box` answered once (O11); the unlock after a boot is block 11 of `docs/dev_link.md`.
- Not verified by T04, in those words: a resumed or restarted download on the box (every file came in one go; the resume and the restart are shown by the unit tests only); the backend `cpu` and the `cuda` stop on a box; `diag/sandbox` (its condition did not arise); the optional entry `qwen3-32b`; the Wi-Fi-only boot and the forwarding path that T03 left unverified.
- Reported by T04 for the thread, not decided: the list in the decision log's T04 section.
- Open questions: O9 and O10 (before T10), O11 (before T07), O13 (the projector files, before T06), O14 (what phase 04 does for `cuda`, before T12). Concerns open: C1, C3, C4, C5, C8, C10, C11.

## 2. Next step (in order)

1. Max: review the branch, then `git push -u origin task/T04`; the code session opens the pull request and stops.
2. The T04 thread: the review of the pull request (qc §C) against the handoff and its expectations, and the findings of the session's section in `docs/decision_log.md`.
3. Max: the squash merge, then `git switch main && git pull` and the test run in the dev qube; 589 passed is the line to expect.
4. Gate 1 (2026-11-25) is met with the merge: phases 00 to 05 from `bootstrap.sh`, a model that answers through the authenticated engine, and the reboot with the unlock over SSH.
5. The T04 thread's closing packet: the measured rows of the run, and the T05 handoff.

## 3. Blockers

- None.
- Hardware (C9): after a power cut the box waits for its passphrase in the initramfs; the unlock works over SSH on the LAN from Max's terminal, and the engine comes back by itself after it.

## 4. Inputs owed

Facts and files that only a person can supply, each with its open question in `docs/decision_log.md` where it has one.

- The T04 thread's review of the pull request and its answers to the findings of the session's section.
- Three answers the T03 thread asked Max for and did not get (`docs/install.md`, "Findings of T03", item 5); none blocks T05.
- Max's word on four decisions that are in force with his merge and that he can overrule: D65 (the governor), D67 (the history of PR #10 stays, and becomes public with the repository), D69 (one chat model loaded at a time, the prompt cache off) and the first line of D73 (steps added after a plan's approval).
- O13: who adds the projector files to the frozen manifest (the T06 handoff thread with Max).
- O14: a CUDA archive pinned unseen, or no CUDA path in v0.1 (the T12 handoff thread with Max).
- O11: whether v0.1 accepts SSH from the router's side (the T07 handoff thread with Max).
- O9 and O10: the Companion's discovery in a Qubes qube, and the TPM enrolment's passphrase (the T10 handoff thread with Max).
- The unredacted originals in the dev qube, T02's (`~/symbiont-archive/bench-2026-11-k9-fetched/`), T03's (`~/symbiont-archive/t03-fetched/`) and T04's (`~/symbiont-archive/t04-fetched/`): Max keeps or deletes them; they hold the login, the host name and the box's addresses and never enter the repository.
- Exam and commencement dates when they are known (C1).
- For T06b: the five Library test documents (one Physical Review two-column paper, one scanned textbook chapter, one born-digital textbook chapter, one arXiv `.tex` with custom macros, one EPUB), supplied outside git.
- For T10: a fresh second Fedora AppVM for the Qubes-mode test.
- For T12: the Janus engraving file; what T01b left unrecorded (`docs/install.md`, "Findings of T01b").
- For T15: the signing key for the release checksums.

## 5. Green tests

`cd installer && ../.venv/bin/python -m pytest -q`: 589 passed (364 subtests) at the head of `task/T04`, in the dev qube under Python 3.12.16 (row `python_dev`) on 2026-11-20; 451 at `main` (row `tests_at_main`) plus 138 new. `ruff check .` and `ruff format --check .` clean; shellcheck and the compose check clean. Six existing test files changed, each named with its reason in the pull request; no test was deleted, skipped or marked as expected to fail; no fixture changed. CI on the pull request is read by Max before the merge.

## 6. Timeline map (D35; rewritten with every update)

Projection, not measurement, except the rows marked done (rows `session_hours_t01`, `session_hours_t01b`, `session_hours_t02` and `session_hours_t03` of `docs/reference.md`) and the times of T04's steps on the box, read from its command record. Every other duration is the Master Plan's working assumption (2 to 4 hours of Claude Code per session) plus about one hour of companion-thread review, tagged [assumed] (row `session_hours_assumed`). Dates are UTC dates and shift as a block when a session slips; the gates are hard (D22) and close at the end of their UTC day (D48). The next step is marked with "<- next".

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
| T04 | phases 04 and 05: the engine in its own namespace (D68), the models, the lineup's rates under the shipped governor | Claude Code + Max (one unlock, the push, the merge) + review | in review (the pull request "T04: installer phases 04 and 05"); steps on the box from 15:49:53 to 16:53:03 UTC and from 22:12:03 to 22:12:07 UTC, the wait for Max's unlock between them; 7 h were projected; the session's hours are the thread's to record | 11-20 to 11-25 | G1 11-25 <- next |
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

Remaining projection after T04's session: 48 hours of Claude Code (T05 to T15), 11.5 hours of thread review plus the review of T04, about 6.5 hours of Max's hands-on work (the merges, the wiped-drive install at G2, the first-time user test at G3, the release), in the 23 days from 2026-11-20 to the release on 2026-12-13. Each code session has one companion thread. T04's session ran on the first day of its window, so Gate 1 can be met with the merge, days before its date; the windows from T05 on are kept as they were, and the days gained stay as slack against C1.
