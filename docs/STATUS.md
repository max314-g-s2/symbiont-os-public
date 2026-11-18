# STATUS: SymbiontOS

Updated 2026-11-18 (planning thread "Strategy 1", the transition to the two-thread method, D21). This file is rewritten at the end of every session, never appended to, and stays under 200 lines; history belongs to `docs/decision_log.md`. Section 6 is the timeline map (D35) and is rewritten with every update.

## 1. Where things stand

- `main` is at the squash merge of PR #1 (`7df8688`, Session 0): repository foundation, installer core, phase 00 preflight with hardware detection, placeholders for phases 01 to 12, the 38-gotcha register, CI (shellcheck, ruff, pytest, compose check, gitleaks). 147 tests green.
- The two-thread method is adopted (D21); this docs pull request adds the six documents, the templates, the shape tests, the Claude Code permission file and the T01 handoff. From its merge on, `docs/` in the repository is the source of truth; the Master Plan v0.4 in the claude.ai Project is the design record and is not edited further.
- The schedule is re-baselined (D22): G1 2026-11-25, G2 2026-12-02, G3 2026-12-09, G4 (v0.1.0 public) 2026-12-13, hard stop 2026-12-17. Max has not yet confirmed the dates or named blackout days (O1).
- Hardware: the old box (GandalfAI, the reference build) is cabled to the dev qube `a10_SymbiontOS` over the USB-C Ethernet adapter (`10.10.10.2/24`, no gateway, D32) and to the router; the 970 EVO Plus is not yet installed (T01b).
- Nothing has been run on the box by this project yet.

## 2. Next step (in order)

1. Max: merge this docs pull request with `gh pr merge <n> --squash --delete-branch`; install `gh` in the template and authenticate it in the qube (runbook in the handoff message); try the branch protection call (O3).
2. Max: `git switch main && git pull && git switch -c task/T01`; start Claude Code in `~/symbiont-os` in plan mode at the highest effort; paste `docs/prompts/T01_claude_code.md` with the SSH user filled in; open the companion thread with prompt P-D naming T01.
3. The companion thread: answer the agent's questions from the documents only; approve the plan per qc §B; review the pull request per qc §C; closing packet with the T01b checklist and the T02 handoff.
4. T01b (Max with the thread): drive swap and the fresh install per `docs/install.md`; the measurements of C7 and D29 recorded in `docs/reference.md`.

## 3. Blockers

- None in the repository.
- Calendar: Week 2 of the re-baseline (2026-11-26 to 2026-12-02) holds five sessions (T05, T06, T06b, T07, T08) and Thanksgiving. It fits only if Max is full-time that week; otherwise Gate 2 slips and the drop order of `docs/TASKS.md` applies (C1). Decision with O1.

## 4. Inputs owed

Facts and files that only a person can supply, each with its open question in `docs/decision_log.md`.

- O1: confirmation of the D22 dates and the blackout days (Max, by 2026-11-19).
- O2: the vulnerability reporting address for SECURITY.md (Max, before T15).
- O3: whether the GitHub plan allows branch protection on the private repository (Max, by 2026-11-19; the runbook command answers it).
- O4: the first-time user's availability for Gate 3 on 2026-12-09 (Max, by 2026-12-05).
- O5: whether the USB Wi-Fi adapter stays in the reference setup as WAN failover (Max, before T03).
- For T01: the SSH user of the old box, pasted into the kick-off prompt; passwordless sudo on the old box for the capture, or acceptance that root-only files are listed as "not captured" (runbook step).
- For T06b: the five Library test documents (one Physical Review two-column paper, one scanned textbook chapter, one born-digital textbook chapter, one arXiv `.tex` with custom macros, one EPUB), supplied outside git.
- For T12: the Janus engraving file.

## 5. Green tests

`cd installer && ../.venv/bin/python -m pytest -q`: 153 passed at the head of this pull request (147 of Session 0 plus 6 shape tests), measured in the planning thread's clone on 2026-11-18, and the same 153 under `python -m unittest discover -q tests`. `ruff check .`, `ruff format --check .`, `shellcheck` on `*.sh` and `python scripts/check-compose.py` clean at the same commit.

## 6. Timeline map (D35; rewritten with every update)

Projection, not measurement: Session 0 is the only completed session and its duration was not recorded, so every duration below is the Master Plan's working assumption (2 to 4 hours of Claude Code per session) plus about one hour of companion-thread review, tagged [assumed] in `docs/reference.md` (row `session_hours_assumed`). Dates shift as a block when a session slips; gates are hard (D22). The next step is marked with "<- next".

| step | what | who | projected effort | window (2026) | gate |
|---|---|---|---|---|---|
| T00 | Session 0, repository foundation | Claude Code + review | done | 11-17 | |
| docs PR | this packet: method documents, T01 handoff | planning thread + Max merge | 0.5 h Max | 11-18 | <- next |
| T01 | reference-build capture, `docs/install.md` draft | Claude Code 3 h + review 1 h | 4 h | 11-18 to 11-19 | |
| T01b | drive swap, fresh Ubuntu install, C7 and D29 measurements | Max 2 h + thread 0.5 h | 2.5 h | 11-19 | |
| T02 | engine benchmark, backend and manifest proposal | Claude Code 4 h + box time (downloads, runs) + review 1 h | 5 h plus machine time | 11-19 to 11-21 | |
| T03 | phases 01 to 03, unlock over SSH | Claude Code 4 h + review 1 h | 5 h | 11-21 to 11-23 | |
| T04 | phases 04 and 05, engine and models | Claude Code 3 h + review 1 h | 4 h | 11-23 to 11-25 | G1 11-25 |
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

Sum of the projection: 62 hours of Claude Code, 16 hours of review, about 8 hours of Max's hands-on work (merges, the drive swap and install, the wiped-drive install at G2, the first-time user test at G3, the release), over 26 calendar days. Each code session has one companion thread; the threads are T01 to T15 plus one per gate review.
