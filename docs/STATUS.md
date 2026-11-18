# STATUS: SymbiontOS

Updated 2026-11-18 (Claude Code session T01 on `task/T01`, PR #3; T01 in review). This file is rewritten at the end of every session, never appended to, and stays under 200 lines; history belongs to `docs/decision_log.md`. Section 6 is the timeline map (D35) and is rewritten with every update.

## 1. Where things stand

- `main` is at `6aba034`, the squash merge of the docs pull request #2 (the method documents, the re-baseline of D22, the T01 handoff). 153 tests green there.
- T01 is in review as PR #3 on `task/T01` (not merged): `scripts/capture_reference_build.py` (the read-only capture with redactor, manifest writer, read-only guard, `--list`, `--only`, `--vm-user` and `--compare-fixtures`), its 62 tests in `installer/tests/test_capture_reference_build.py` with synthetic inputs in `installer/tests/fixtures/capture/`, the `docs/install.md` draft, and `docs/reference-build.md` (the redacted inventory and the fixture comparison). The companion thread's revisions R1 to R9 are in the code and the tests.
- The capture ran on 2026-11-18 against the host and both VMs, read-only, after Max restored the dev link: 106 commands, 102 captured, 4 not present, none refused. The archive lies outside the clone under `~/symbiont-archive/reference-build-<date>-run2/` in the dev qube; its manifest (252 files, 46 of them documents) verifies with `sha256sum -c`, and its hash is in `docs/reference-build.md` and the decision log.
- Two earlier archive directories are superseded and stay for Max to remove (R8): `reference-build-2026-11-17/` (the aborted attempt, no capture) and `reference-build-2026-11-18/` (the first run, whose redactor broke the JSON of two `docker inspect` outputs on an empty value; fixed in `3937421`, nothing leaked).
- Fixture findings (reported, not applied; `docs/reference-build.md`): the formats of `lspci -nn`, `free -b`, `ls -l /sys/class/net`, the attribute loop, `/etc/os-release`, `/proc/cpuinfo`, `/proc/net/route` and `ubuntu.sources` match the Session 0 fixtures; `lsblk` and `vgs` differ only because the reference build has no LUKS and no LVM; `vulkaninfo` is absent on the reference build. One value matters beyond format: the box's Ethernet ports are Realtek RTL8125 with the `r8169` driver, not the Intel I226-V with `igc` that the fixtures and `docs/reference.md` row `k9_nics` assume (a question to the thread in the decision log).
- Hardware: unchanged. The old drive is still in the box, the 970 EVO Plus is not installed (T01b). The dev link came up only after Max set the adapter up by hand: the qube's `/rw/config/rc.local` waits 30 seconds after start for the adapter and leaves it unconfigured when the adapter is attached later.

## 2. Next step (in order)

1. The companion thread: review PR #3 per qc §C, including the look at the inventory against the expectations recorded before the run, and the answers to the session's questions in the decision log (row `k9_nics`, the engine's `ollama list`).
2. Max: merge PR #3 with `gh pr merge 3 --squash --delete-branch`, then `git switch main && git pull`; remove the superseded archive directories named in §1 if wanted.
3. T01b (Max with the thread): drive swap and the fresh install per `docs/install.md`; the measurements of C7 and D29 recorded in `docs/reference.md`.

## 3. Blockers

- None in the repository.
- Calendar (unchanged): Week 2 of the re-baseline (2026-11-26 to 2026-12-02) holds five sessions (T05, T06, T06b, T07, T08) and Thanksgiving. It fits only if Max is full-time that week; otherwise Gate 2 slips and the drop order of `docs/TASKS.md` applies (C1). Decision with O1.

## 4. Inputs owed

Facts and files that only a person can supply, each with its open question in `docs/decision_log.md`.

- O1: confirmation of the D22 dates and the blackout days (Max, by 2026-11-19).
- O2: the vulnerability reporting address for SECURITY.md (Max, before T15).
- O3: whether the GitHub plan allows branch protection on the private repository (Max, by 2026-11-19; the runbook command answers it).
- O4: the first-time user's availability for Gate 3 on 2026-12-09 (Max, by 2026-12-05).
- O5: whether the USB Wi-Fi adapter stays in the reference setup as WAN failover (Max, before T03). The reference build's netplan carries a Wi-Fi section, and no wireless interface was present at the capture.
- For T06b: the five Library test documents (one Physical Review two-column paper, one scanned textbook chapter, one born-digital textbook chapter, one arXiv `.tex` with custom macros, one EPUB), supplied outside git.
- For T12: the Janus engraving file.

## 5. Green tests

`cd installer && ../.venv/bin/python -m pytest -q`: 215 passed at the head of PR #3 (153 of `main` plus 62 in `installer/tests/test_capture_reference_build.py`), measured in the dev qube on 2026-11-18; the same 215 under `python -m unittest discover tests`. `ruff check .`, `ruff format --check .`, `shellcheck` on `*.sh` and `python scripts/check-compose.py --render-only` clean at the same commit.

## 6. Timeline map (D35; rewritten with every update)

Projection, not measurement: Session 0 and T01 are the only completed sessions and their durations were not recorded, so every duration below is the Master Plan's working assumption (2 to 4 hours of Claude Code per session) plus about one hour of companion-thread review, tagged [assumed] in `docs/reference.md` (row `session_hours_assumed`). Dates shift as a block when a session slips; gates are hard (D22). The next step is marked with "<- next".

| step | what | who | projected effort | window (2026) | gate |
|---|---|---|---|---|---|
| T00 | Session 0, repository foundation | Claude Code + review | done | 11-17 | |
| docs PR | method documents, T01 handoff | planning thread + Max merge | done | 11-18 | |
| T01 | reference-build capture, `docs/install.md` draft | Claude Code 3 h + review 1 h | done (PR #3 in review) | 11-18 to 11-19 | |
| T01b | drive swap, fresh Ubuntu install, C7 and D29 measurements | Max 2 h + thread 0.5 h | 2.5 h | 11-19 | <- next |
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
