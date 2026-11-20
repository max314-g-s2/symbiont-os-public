# STATUS: SymbiontOS

Updated 2026-11-20 (the T02 companion thread's quick-add after its closing packet: one test of T02 no longer depends on the date, D62; T03 is next). This file is rewritten at the end of every session, never appended to, and stays under 200 lines; history belongs to `docs/decision_log.md`. Section 6 is the timeline map (D35) and is rewritten with every update. Dates are UTC dates (D48).

## 1. Where things stand

- `main` is at `9891f10`, the squash merge of PR #8 (the T02 thread's closing packet) on `4b78cc5` (PR #7, T02: `scripts/bench_engine.py`, the benchmark's raw files and report, `installer/symbiont_install/models.json`), plus this pull request, the T02 thread's quick-add. With it 303 tests pass, on 2026-11-20 and with the clock moved to eight other dates; at `9891f10` one of them fails on every day from 2026-11-20 on, because it had tied what it expects to the days of T02 (erratum (t) in the quick-add section of the T02 thread in `docs/decision_log.md`).
- T02 is done: the review 7 of 7 in three rounds, four findings fixed in the first, none after. What it measured on the K9 with the llama.cpp build `b12359` (`docs/benchmarks/2026-11-k9.md`, every number beside its raw file; rows `t02_*` of `docs/reference.md`):
  - Generation at depth 0 in tok/s, the CPU at 14 threads and Vulkan: Fast (Qwen3.6-35B-A3B) 12.16 and 13.52; Deep (Qwen3.8-27B) 2.43 and 2.58; Deep MoE (gpt-oss-120b) 12.06 and 5.85; Gemma 4 31B 2.75 and 2.20; the reference build's models Qwen3 30B-A3B 17.15 and 15.59, Qwen3 32B 2.42 and 2.20. Vulkan processes prompts 3.3 to 5.1 times faster than the CPU on all six.
  - Correctness (D49): the mean KL divergence of Vulkan against the CPU's log-probabilities, bound 0.01 nats per token: 0.005379 on the Fast model and 0.001320 on Qwen3.8-27B pass; 0.013933 on Gemma 4 31B and 0.026350 on gpt-oss-120b miss. Every model answers 10 of 10 known-answer prompts on both backends.
  - SYCL did not run: its runtime does not start on the Level Zero loader of Ubuntu 24.04.
  - Anchor V2 fails: both of the reference build's models generate slower on the new engine than on the reference build (18 to 22 and 3.0 to 3.5 tok/s).
- Decided by the T02 thread with Max on 2026-11-19 (D49 to D61 in `docs/decision_log.md`):
  - D49: correctness of a backend is the KL divergence against the CPU backend, at most 0.01; it replaces the perplexity bound of D47.
  - D50: the backend is chosen per model. One Vulkan build serves the box; a model runs on the GPU only if Vulkan passes D49 on it and generates no slower than the CPU, otherwise on the CPU in the same binary (`--device none`). SYCL is not in v0.1.
  - D51: the manifest is frozen with seven entries: fast, fast-vision, deep (Qwen3.8-27B), deep-moe (gpt-oss-120b), embed, rerank and the optional qwen3-32b. On the K9 fast and deep run on the GPU, the others on the CPU. Gemma 4 31B is not in v0.1.
  - D52: phase 04 installs the release build `b12359` by pinned sha256 and `libgomp1`.
  - D53: the rates are accepted for v0.1 and stated in the documentation as measured.
  - D54: v0.1 requires a box of the 96 GB class; the preflight's RAM floor is 89 GiB and the default of `vm_ram_gb` 12. `defaults.py` still carries 30 GiB and 16; T03 applies both.
  - D55: O8 is closed. Cable roles are found by function and confirmed as text; no port LED blinks in v0.1.
  - D56 to D58: the scratch volume and the benchmark-only packages are removed; two unpushed commits were re-created before the push; Qwen3.8-27B ran as one more control.
  - D59: the config key `features.unlock_pubkey` for phase 03. D60: T03 may add the product defaults its phases need, each named in its plan. D61: two lines join `docs/qc_checklist.md`.
  - D62 (the quick-add, 2026-11-20): the verdict of a test does not depend on the day, the time zone or the machine it runs on; one item joins qc §B and one line qc §C.
- The box as T03 meets it (row `k9_state_before_t03`): Ubuntu Server 24.04.5 on the HWE kernel `7.0.0-43-generic` with the Vulkan packages of D42; the volume group at 996906369024 bytes with 889532186624 free, the root volume not extended; no scratch volume; `libgomp1`, `libze1`, `libze-intel-gpu1` and `libigdgmm12` purged; 29 packages upgradable. It is reached as `ssh symbiont-box`.
- Open from T02 for later tasks: O10 (how the TPM enrolment receives the disk passphrase), O11 (SSH on the WAN side at the release), O12 (the engine's instances answer on loopback without the key), C10 (a GPU run that went wrong without an error), and the list of inputs for T04 in status line 1 of the T02 thread's packet.

## 2. Next step (in order)

1. Max: merge this pull request, then `git switch main && git pull` and the test run in the dev qube; 303 passed is the line to expect.
2. Max: open the T03 companion thread with `docs/prompts/T03_companion.md`. It gives the blocks for the two SSH aliases and for the Wi-Fi file.
3. Max: create `task/T03` from `main` and start the code session with `docs/prompts/T03_claude_code.md` (plan mode).
4. The T03 thread: the plan review, the review of the pull request, O12 with Max, and the T04 handoff.

## 3. Blockers

- None in the repository once this pull request is merged. Until then the pytest step of CI fails on `main` and on every pull request (erratum (t)).
- Hardware (C9): no power cut during T02. A cut leaves the box at the passphrase prompt on its own screen until phase 03 is proven.

## 4. Inputs owed

Facts and files that only a person can supply, each with its open question in `docs/decision_log.md` where it has one.

- Before T03 starts, from Max with the T03 thread: the SSH aliases `symbiont-box-lan` and `symbiont-box-unlock`; the file with the Wi-Fi network's name and password, outside the clone; the security mode of that network.
- During T03, from Max: the unlock after the reboot, from his own terminal; the WAN cable out and the Wi-Fi adapter in, and back; the push.
- O12: how phase 04 keeps the engine's instances behind the key (the T03 thread with Max, for the T04 handoff).
- O11: whether v0.1 accepts SSH from the router's side (the T07 handoff thread with Max).
- O9 and O10: the Companion's discovery in a Qubes qube, and the TPM enrolment's passphrase (the T10 handoff thread with Max).
- The unredacted originals of T02's raw files in the dev qube (`~/symbiont-archive/bench-2026-11-k9-fetched/`): Max keeps or deletes them; they hold the login, the host name and the box's disk identifiers and never enter the repository.
- Exam and commencement dates when they are known (C1).
- For T06b: the five Library test documents (one Physical Review two-column paper, one scanned textbook chapter, one born-digital textbook chapter, one arXiv `.tex` with custom macros, one EPUB), supplied outside git.
- For T10: a fresh second Fedora AppVM for the Qubes-mode test.
- For T12: the Janus engraving file; what T01b left unrecorded (`docs/install.md`, "Findings of T01b").
- For T15: the signing key for the release checksums.

## 5. Green tests

`cd installer && ../.venv/bin/python -m pytest -q`: 303 passed (276 subtests) at `92caf93`, the commit of this pull request that changes one test, measured by the T02 thread in its own clone under Python 3.12 on 2026-11-20, at the real date and with the clock of the test process moved to eight dates from 2026-11-09 to 2028-02-29, and again at the head of this branch. `ruff check .` and `ruff format --check .` clean. At `4b78cc5` and `9891f10` the count held on the UTC dates 2026-11-10 to 2026-11-19 only: from 2026-11-20 on 1 failed and 302 passed there (the dev qube and the thread's clone), and the pytest step of CI failed on `9891f10`, after green runs on `4b78cc5` and on the head of PR #8 on 2026-11-19 (row `tests_at_main`). CI on this pull request is read by Max before the merge. The dev qube runs Python 3.12.16 (row `python_dev`).

## 6. Timeline map (D35; rewritten with every update)

Projection, not measurement, except the rows of T01, T01b and T02 (rows `session_hours_t01`, `session_hours_t01b` and `session_hours_t02` of `docs/reference.md`). Every other duration is the Master Plan's working assumption (2 to 4 hours of Claude Code per session) plus about one hour of companion-thread review, tagged [assumed] (row `session_hours_assumed`); T02 shows that a task with runs on the box takes a calendar day beside it. Dates are UTC dates and shift as a block when a session slips; the gates are hard (D22) and close at the end of their UTC day (D48). The next step is marked with "<- next".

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
| T02 | engine benchmark on the HWE stack, controls for V2, backend and manifest | Claude Code + Max (passphrase, permission, pushes) + review | done (PR #7): 10.1 h from the session's start to the pull request and 25.7 h to the merge, 11.2 h of them steps on the box; the row had projected a session of 2 to 4 h and 1 h of review beside 3 to 6 h of runs | 11-18 to 11-19 | |
| docs PR | T02 closing packet, D49 to D61, T03 handoff | T02 thread + Max merge | done (PR #8) | 11-19 to 11-20 | |
| PR | T02 quick-add: one test freed from the calendar, D62 | T02 thread + Max merge | this pull request | 11-20 | |
| T03 | phases 01 to 03, unlock over SSH, Wi-Fi as the only uplink (D40) | Claude Code 6 h (two sittings possible) + Max 1.5 h (aliases, Wi-Fi file, one unlock, the cable twice, the push) + review 1.5 h | 9 h | 11-20 to 11-23 | <- next |
| T04 | phases 04 and 05, engine and models | Claude Code 3 h + review 1 h; the models download in about 0.7 h | 4.7 h | 11-23 to 11-25 | G1 11-25 |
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

Remaining projection: 57 hours of Claude Code (T03 to T15), 14 hours of thread review, about 8 hours of Max's hands-on work (T03's part, the merges, the wiped-drive install at G2, the first-time user test at G3, the release), in the 23 days from 2026-11-20 to the release on 2026-12-13. Each code session has one companion thread. T02 closed two days inside its window, so T03 can start a day early; no gate moves. The projection for T03 rose from 5 to 9 hours: the Wi-Fi run, the reboot with the unlock and the dev driver were not in the earlier figure.
